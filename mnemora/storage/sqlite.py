"""SQLite connection, migrations, backup and restore; stdlib only."""

import json
import os
import sqlite3
import threading
from contextlib import closing, contextmanager
from pathlib import Path
from typing import Any

from mnemora.core.errors import DatabaseError, SchemaError, ValidationError
from mnemora.core.models import SCHEMA_VERSION, new_id, utc_now
from mnemora.core.validation import safe_path

from .schema import FTS_MAPPING_SCHEMA, FTS_SCHEMA, SCHEMA


def encode(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def decode(value: Any, default: Any = None) -> Any:
    if value is None:
        return default
    return json.loads(value)


class Database:
    def __init__(self, path: str | Path = ":memory:", *, enable_fts: bool = True):
        self.path = Path(path).expanduser().resolve() if str(path) != ":memory:" else None
        self.enable_fts = enable_fts
        self.fts_available = False
        self._anchor: sqlite3.Connection | None = None
        self._lock = threading.RLock()
        self._uri = (
            f"file:mnemora-{new_id()}?mode=memory&cache=shared" if self.path is None else None
        )
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
        else:
            self._anchor = self._connect()
        self.initialize()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(
            self._uri if self._uri else str(self.path),
            uri=bool(self._uri),
            timeout=10,
            isolation_level=None,
            check_same_thread=False,
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout=10000")
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA synchronous=FULL")
        return conn

    @contextmanager
    def connect(self):
        conn = self._connect()
        try:
            yield conn
        finally:
            conn.close()

    @contextmanager
    def transaction(self):
        with self._lock, self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
                conn.commit()
            except BaseException:
                conn.rollback()
                raise

    def initialize(self) -> None:
        with self.connect() as check:
            existing_version = check.execute("PRAGMA user_version").fetchone()[0]
            if existing_version > SCHEMA_VERSION:
                raise SchemaError(
                    f"database schema {existing_version} is newer than supported {SCHEMA_VERSION}; upgrade Mnemora"
                )
            if (
                existing_version == 0
                and check.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
                ).fetchone()
            ):
                raise SchemaError("database has unversioned tables; refusing unsafe migration")
        if self.path:
            with self.connect() as conn:
                self.journal_mode = conn.execute("PRAGMA journal_mode=WAL").fetchone()[0].lower()
        else:
            self.journal_mode = "memory"
        with self.transaction() as conn:
            version = conn.execute("PRAGMA user_version").fetchone()[0]
            if version < SCHEMA_VERSION:
                statement = ""
                for line in SCHEMA.splitlines(keepends=True):
                    statement += line
                    if sqlite3.complete_statement(statement):
                        conn.execute(statement)
                        statement = ""
                if statement.strip():
                    conn.execute(statement)
                conn.execute(
                    "INSERT OR IGNORE INTO schema_migrations(version,applied_at) VALUES (?,?)",
                    (SCHEMA_VERSION, utc_now()),
                )
                conn.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
            conn.execute(FTS_MAPPING_SCHEMA)
            if self.enable_fts:
                try:
                    conn.execute(
                        "CREATE VIRTUAL TABLE IF NOT EXISTS temp.mnemora_fts_probe USING fts5(value)"
                    )
                    conn.execute("DROP TABLE temp.mnemora_fts_probe")
                    existed = conn.execute(
                        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='memory_fts'"
                    ).fetchone()
                    conn.execute(FTS_SCHEMA)
                    if not existed:
                        self._backfill_fts(conn)
                    self.fts_available = True
                except sqlite3.OperationalError as exc:
                    if "fts5" not in str(exc).lower() and "no such module" not in str(exc).lower():
                        raise
                    self.fts_available = False
            else:
                self.fts_available = False
            conn.execute(
                "INSERT OR IGNORE INTO namespaces(namespace_id,description,created_at) VALUES (?,?,?)",
                ("default", "Default local namespace", utc_now()),
            )
            conn.execute(
                "INSERT OR IGNORE INTO principals(agent_id,name,role,created_at) VALUES (?,?,?,?)",
                ("owner", "owner", "owner", utc_now()),
            )
            conn.execute(
                "INSERT OR IGNORE INTO grants(agent_id,namespace_id,role,permissions,created_at) VALUES (?,?,?,?,?)",
                ("owner", "default", "reader", encode([]), utc_now()),
            )

    @staticmethod
    def _backfill_fts(conn):
        for memory in conn.execute(
            "SELECT memory_id,namespace_id,content,normalized_content FROM memories"
        ):
            memory_id = memory["memory_id"]
            existing = conn.execute(
                "SELECT row_id FROM memory_fts_ids WHERE memory_id=?", (memory_id,)
            ).fetchone()
            row_id = (
                existing[0]
                if existing
                else conn.execute(
                    "INSERT INTO memory_fts_ids(memory_id) VALUES (?)", (memory_id,)
                ).lastrowid
            )
            aliases = []
            for entity in conn.execute(
                "SELECT label,aliases FROM entities WHERE memory_id=?", (memory_id,)
            ):
                aliases.extend([entity["label"], *decode(entity["aliases"], [])])
            conn.execute(
                "INSERT INTO memory_fts(rowid,memory_id,namespace_id,content,normalized_content,aliases) VALUES (?,?,?,?,?,?)",
                (
                    row_id,
                    memory_id,
                    memory["namespace_id"],
                    memory["content"],
                    memory["normalized_content"],
                    " ".join(aliases),
                ),
            )

    def integrity(self) -> dict:
        with self.connect() as conn:
            results = [row[0] for row in conn.execute("PRAGMA integrity_check")]
            foreign = conn.execute("PRAGMA foreign_key_check").fetchall()
            return {
                "ok": results == ["ok"] and not foreign,
                "integrity": results,
                "foreign_key_violations": len(foreign),
            }

    def backup(self, destination: str | Path, *, base_dir: str | Path | None = None) -> str:
        target = safe_path(destination, base_dir)
        if target == self.path:
            raise ValidationError("backup destination cannot be the active database")
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            raise ValidationError("backup destination already exists")
        temp = target.with_name(f".{target.name}.{new_id()}.tmp")
        try:
            with self.connect() as source, closing(sqlite3.connect(str(temp))) as dest:
                source.backup(dest)
            os.chmod(temp, 0o600)
            os.replace(temp, target)
        except (sqlite3.Error, OSError) as exc:
            temp.unlink(missing_ok=True)
            raise DatabaseError("database backup failed") from exc
        return str(target)

    def restore(
        self,
        source: str | Path,
        *,
        base_dir: str | Path | None = None,
        backup: str | Path | None = None,
    ) -> dict:
        source = safe_path(source, base_dir)
        if source == self.path:
            raise ValidationError("restore source cannot be the active database")
        if not source.is_file():
            raise ValidationError("restore source does not exist")
        try:
            with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as check:
                version = check.execute("PRAGMA user_version").fetchone()[0]
                if version != SCHEMA_VERSION:
                    raise SchemaError(
                        f"backup schema {version} is incompatible with {SCHEMA_VERSION}"
                    )
                if check.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise DatabaseError("backup failed integrity check")
                if not check.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='memories'"
                ).fetchone():
                    raise SchemaError("backup is not a Mnemora database")
            if backup and self.path:
                self.backup(backup, base_dir=base_dir)
            with (
                closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as src,
                self.connect() as dest,
            ):
                src.backup(dest)
        except (sqlite3.Error, OSError) as exc:
            if isinstance(exc, (SchemaError, DatabaseError)):
                raise
            raise DatabaseError("database restore failed") from exc
        self.initialize()
        return {"restored": str(source), "integrity": self.integrity()}

    def close(self) -> None:
        if self._anchor:
            self._anchor.close()
            self._anchor = None

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        self.close()
