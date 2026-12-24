"""Application service shared by Python, CLI, MCP and the management UI."""

import importlib.util
import json
import math
import struct
from contextlib import contextmanager
from functools import wraps
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from .core.errors import (
    AuthenticationError,
    AuthorizationError,
    ConflictError,
    NotFoundError,
    ValidationError,
)
from .core.models import PERMISSIONS, ROLE_PERMISSIONS, SCHEMA_VERSION, Actor, new_id, utc_now
from .core.validation import (
    confidence,
    identifier,
    kind,
    limit,
    metadata,
    normalize,
    permissions,
    role,
    safe_path,
    status,
    text,
    timestamp,
)
from .ingest.parser import BuiltinParser
from .retrieval.lexical import aliases_for, cosine, fuse, language_limitation
from .retrieval.lexical import search as lexical_search
from .security.auth import expired, new_token, principal, require, token_hash
from .storage.sqlite import Database, decode, encode


def aliases(mapping):
    def decorator(function):
        @wraps(function)
        def wrapped(*args, **kwargs):
            for alias, target in mapping.items():
                if alias in kwargs:
                    if target in kwargs:
                        raise ValidationError(f"provide either {alias} or {target}, not both")
                    kwargs[target] = kwargs.pop(alias)
            return function(*args, **kwargs)

        return wrapped

    return decorator


class MemoryService:
    def __init__(
        self,
        db: Database | str | Path,
        *,
        actor: Actor | None = None,
        parser=None,
        extractor=None,
        embedding=None,
    ):
        self.db = db if isinstance(db, Database) else Database(db)
        self.actor = actor or Actor("owner")
        self.parser = parser or BuiltinParser()
        self.extractor = extractor
        self.embedding = embedding

    def for_actor(self, actor: Actor):
        return MemoryService(
            self.db,
            actor=actor,
            parser=self.parser,
            extractor=self.extractor,
            embedding=self.embedding,
        )

    def _audit(
        self,
        conn,
        operation,
        target=None,
        namespace=None,
        correlation=None,
        result="success",
        summary=None,
        actor=None,
    ):
        actor = actor or self.actor
        if (
            namespace
            and not conn.execute(
                "SELECT 1 FROM namespaces WHERE namespace_id=?", (namespace,)
            ).fetchone()
        ):
            namespace = None
        actor_id = (
            actor.principal_id
            if isinstance(actor, Actor)
            and conn.execute(
                "SELECT 1 FROM principals WHERE agent_id=?", (actor.principal_id,)
            ).fetchone()
            else None
        )
        credential_id = actor.credential_id if actor_id and isinstance(actor, Actor) else None
        if (
            credential_id
            and not conn.execute(
                "SELECT 1 FROM credentials WHERE credential_id=?", (credential_id,)
            ).fetchone()
        ):
            credential_id = None
        correlation = str(correlation) if correlation else new_id()
        text(correlation, "correlation ID", maximum=128)
        conn.execute(
            "INSERT INTO audit(audit_id,actor_id,credential_id,namespace_id,operation,target_id,timestamp,correlation_id,request_id,result,summary) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (
                new_id(),
                actor_id,
                credential_id,
                namespace,
                operation,
                str(target)[:200] if target is not None else None,
                utc_now(),
                correlation,
                correlation,
                result,
                (summary or operation.replace("_", " "))[:256],
            ),
        )
        return correlation

    @contextmanager
    def _operation(
        self,
        operation,
        *,
        target=None,
        namespace=None,
        permission=None,
        correlation=None,
        audit_denial=True,
    ):
        error = None
        with self.db.transaction() as conn:
            try:
                principal(conn, self.actor)
                if permission:
                    require(conn, self.actor, permission, namespace)
                yield conn
            except (AuthenticationError, AuthorizationError, NotFoundError) as exc:
                if isinstance(exc, NotFoundError) and not getattr(exc, "audit_denial", False):
                    raise
                if audit_denial:
                    self._audit(
                        conn,
                        operation,
                        target,
                        getattr(exc, "namespace_id", namespace),
                        correlation,
                        "denied",
                        "authorization denied",
                    )
                error = exc
        if error:
            raise error

    def _require(self, conn, permission, namespace=None):
        try:
            require(conn, self.actor, permission, namespace)
        except AuthorizationError as exc:
            exc.namespace_id = namespace
            raise

    def _owner_check(self, operation, target=None):
        error = None
        with self.db.transaction() as conn:
            try:
                require(conn, self.actor, "manage")
            except (AuthenticationError, AuthorizationError) as exc:
                self._audit(conn, operation, target, None, None, "denied", "authorization denied")
                error = exc
        if error:
            raise error

    def _namespace(self, conn, namespace_id):
        namespace_id = identifier(namespace_id, "namespace ID")
        row = conn.execute(
            "SELECT * FROM namespaces WHERE namespace_id=?", (namespace_id,)
        ).fetchone()
        if not row:
            raise NotFoundError("namespace not found")
        return row

    def _memory_row(self, conn, memory_id, namespace_id=None):
        row = conn.execute("SELECT * FROM memories WHERE memory_id=?", (memory_id,)).fetchone()
        if not row or (namespace_id and row["namespace_id"] != namespace_id):
            raise NotFoundError("memory not found")
        try:
            self._require(conn, "read", row["namespace_id"])
        except AuthorizationError as exc:
            hidden = NotFoundError("memory not found")
            hidden.audit_denial = True
            hidden.namespace_id = row["namespace_id"]
            raise hidden from exc
        return row

    def _memory(self, row) -> dict:
        value = dict(row)
        value["metadata"] = decode(value["metadata"], {})
        value["provenance"] = decode(value["provenance"], {})
        return value

    def _entity(self, row) -> dict:
        value = dict(row)
        value["aliases"] = decode(value["aliases"], [])
        value["provenance"] = decode(value["provenance"], {})
        return value

    def _relation(self, row) -> dict:
        value = dict(row)
        value["provenance"] = decode(value["provenance"], {})
        return value

    def _proposal(self, row) -> dict:
        value = dict(row)
        value["evidence"] = decode(value["evidence"], {})
        return value

    def _index_embedding(self, conn, memory_id, content):
        if not self.embedding:
            return {"available": False, "reason": "disabled"}
        health = self.embedding.health()
        if not health.get("available"):
            return health
        limitation = language_limitation(content, health.get("languages") or [])
        if limitation:
            return {**health, "available": False, "reason": limitation}
        try:
            vector = self.embedding.embed([content])[0]
            if len(vector) != health["dimension"] or not all(
                isinstance(x, (int, float)) and math.isfinite(x) for x in vector
            ):
                raise ValidationError("embedding dimension or values are invalid")
            conn.execute(
                "INSERT INTO vectors(memory_id,model_id,revision,dimension,checksum,vector,created_at) VALUES (?,?,?,?,?,?,?) ON CONFLICT(memory_id,model_id,revision,checksum) DO UPDATE SET vector=excluded.vector,created_at=excluded.created_at",
                (
                    memory_id,
                    health["model_id"],
                    health["revision"],
                    health["dimension"],
                    health["checksum"],
                    struct.pack(f"<{len(vector)}f", *vector),
                    utc_now(),
                ),
            )
            return {**health, "indexed": True}
        except Exception:
            return {
                **health,
                "available": False,
                "reason": "embedding inference failed; lexical search remains available",
            }

    def _sync_fts(self, conn, memory_id, namespace_id, content, normalized, aliases):
        if not conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='memory_fts'"
        ).fetchone():
            return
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
        conn.execute("DELETE FROM memory_fts WHERE rowid=?", (row_id,))
        conn.execute(
            "INSERT INTO memory_fts(rowid,memory_id,namespace_id,content,normalized_content,aliases) VALUES (?,?,?,?,?,?)",
            (row_id, memory_id, namespace_id, content, normalized, " ".join(aliases)),
        )

    def authenticate(self, token: str) -> Actor:
        if not isinstance(token, str) or not token or len(token) > 512:
            raise AuthenticationError("authentication required")
        error = None
        actor = None
        with self.db.transaction() as conn:
            row = conn.execute(
                "SELECT c.*,p.revoked_at AS principal_revoked FROM credentials c JOIN principals p ON p.agent_id=c.agent_id WHERE c.token_hash=?",
                (token_hash(token),),
            ).fetchone()
            if (
                not row
                or row["revoked_at"]
                or row["principal_revoked"]
                or expired(row["expires_at"])
            ):
                self._audit(
                    conn,
                    "authenticate",
                    row["credential_id"] if row else None,
                    None,
                    None,
                    "denied",
                    "invalid credential",
                    Actor(row["agent_id"], row["credential_id"]) if row else Actor("anonymous"),
                )
                error = AuthenticationError("authentication required")
            else:
                actor = Actor(row["agent_id"], row["credential_id"])
        if error:
            raise error
        if actor is None:
            raise AuthenticationError("authentication required")
        return actor

    def namespace_create(
        self,
        namespace_id: str,
        description: str = "",
        *,
        trusted_ingestion=False,
        curator_archive=False,
        correlation_id=None,
    ) -> dict:
        namespace_id = identifier(namespace_id, "namespace ID")
        description = text(description, "description", maximum=2048, empty=True)
        if not isinstance(trusted_ingestion, bool) or not isinstance(curator_archive, bool):
            raise ValidationError("namespace policies must be booleans")
        with self._operation(
            "namespace_create", target=namespace_id, permission="manage", correlation=correlation_id
        ) as conn:
            if conn.execute(
                "SELECT 1 FROM namespaces WHERE namespace_id=?", (namespace_id,)
            ).fetchone():
                raise ConflictError("namespace already exists")
            conn.execute(
                "INSERT INTO namespaces(namespace_id,description,trusted_ingestion,curator_archive,created_at) VALUES (?,?,?,?,?)",
                (
                    namespace_id,
                    description,
                    int(trusted_ingestion),
                    int(curator_archive),
                    utc_now(),
                ),
            )
            conn.execute(
                "INSERT INTO grants(agent_id,namespace_id,role,permissions,created_at) VALUES (?,?,?,?,?)",
                (self.actor.principal_id, namespace_id, "reader", encode([]), utc_now()),
            )
            self._audit(conn, "namespace_create", namespace_id, namespace_id, correlation_id)
            row = conn.execute(
                "SELECT * FROM namespaces WHERE namespace_id=?", (namespace_id,)
            ).fetchone()
            return {
                **dict(row),
                "trusted_ingestion": bool(row["trusted_ingestion"]),
                "curator_archive": bool(row["curator_archive"]),
            }

    def namespace_list(self) -> list[dict]:
        with self._operation("namespace_list", audit_denial=False) as conn:
            p = principal(conn, self.actor)
            if p["role"] == "owner":
                rows = conn.execute("SELECT * FROM namespaces ORDER BY namespace_id").fetchall()
            else:
                rows = conn.execute(
                    "SELECT n.* FROM namespaces n JOIN grants g ON g.namespace_id=n.namespace_id WHERE g.agent_id=? ORDER BY n.namespace_id",
                    (self.actor.principal_id,),
                ).fetchall()
            return [
                {
                    **dict(row),
                    "trusted_ingestion": bool(row["trusted_ingestion"]),
                    "curator_archive": bool(row["curator_archive"]),
                }
                for row in rows
            ]

    @aliases({"role": "role_name", "permissions": "permissions_list"})
    def agent_create(
        self,
        name: str,
        *,
        role_name="reader",
        namespace_id=None,
        permissions_list=None,
        expires_at=None,
        correlation_id=None,
    ) -> dict:
        name = text(name, "agent name", maximum=128)
        role_name = role(role_name)
        if permissions_list is not None:
            permissions_list = permissions(permissions_list)
        if namespace_id:
            namespace_id = identifier(namespace_id, "namespace ID")
        expires_at = timestamp(expires_at, "expiry")
        with self._operation(
            "agent_create", target=name, permission="manage", correlation=correlation_id
        ) as conn:
            if conn.execute("SELECT 1 FROM principals WHERE name=?", (name,)).fetchone():
                raise ConflictError("agent already exists")
            if namespace_id:
                self._namespace(conn, namespace_id)
            agent_id = new_id()
            conn.execute(
                "INSERT INTO principals(agent_id,name,role,created_at) VALUES (?,?,?,?)",
                (agent_id, name, role_name, utc_now()),
            )
            if namespace_id:
                self._grant(
                    conn,
                    agent_id,
                    namespace_id,
                    "reader" if role_name == "owner" else role_name,
                    permissions_list or [],
                )
            token = new_token()
            cred = self._credential(conn, agent_id, token, "initial", expires_at)
            self._audit(conn, "agent_create", agent_id, namespace_id, correlation_id)
            return {
                "agent_id": agent_id,
                "name": name,
                "role": role_name,
                "credential_id": cred["credential_id"],
                "token": token,
                "expires_at": expires_at,
            }

    def agent_list(self) -> list[dict]:
        with self._operation("agent_list", permission="manage") as conn:
            rows = conn.execute(
                "SELECT agent_id,name,role,created_at,revoked_at FROM principals ORDER BY name"
            ).fetchall()
            return [dict(row) for row in rows]

    def agent_revoke(self, agent_id: str, *, correlation_id=None) -> dict:
        agent_id = identifier(agent_id, "agent ID")
        with self._operation(
            "agent_revoke", target=agent_id, permission="manage", correlation=correlation_id
        ) as conn:
            row = conn.execute("SELECT * FROM principals WHERE agent_id=?", (agent_id,)).fetchone()
            if not row:
                raise NotFoundError("agent not found")
            if row["role"] == "owner" and agent_id == "owner":
                raise ValidationError("bootstrap owner cannot be revoked")
            now = utc_now()
            conn.execute(
                "UPDATE principals SET revoked_at=COALESCE(revoked_at,?) WHERE agent_id=?",
                (now, agent_id),
            )
            conn.execute(
                "UPDATE credentials SET revoked_at=COALESCE(revoked_at,?) WHERE agent_id=?",
                (now, agent_id),
            )
            self._audit(conn, "agent_revoke", agent_id, None, correlation_id)
            return {"agent_id": agent_id, "revoked_at": now}

    def _grant(self, conn, agent_id, namespace_id, role_name, permission_list):
        if not conn.execute("SELECT 1 FROM principals WHERE agent_id=?", (agent_id,)).fetchone():
            raise NotFoundError("agent not found")
        self._namespace(conn, namespace_id)
        if role_name == "owner":
            raise ValidationError("owner role cannot be assigned through a namespace grant")
        if not set(permission_list) <= PERMISSIONS:
            raise ValidationError("invalid permission")
        if (
            "manage" in permission_list
            or "delete" in permission_list
            or "update" in permission_list
            or "export" in permission_list
        ):
            raise ValidationError("destructive and administration permissions are owner-only")
        conn.execute(
            "INSERT INTO grants(agent_id,namespace_id,role,permissions,created_at) VALUES (?,?,?,?,?) ON CONFLICT(agent_id,namespace_id) DO UPDATE SET role=excluded.role,permissions=excluded.permissions",
            (agent_id, namespace_id, role_name, encode(permission_list), utc_now()),
        )

    @aliases({"role": "role_name", "permissions": "permissions_list"})
    def grant_set(
        self,
        agent_id: str,
        namespace_id: str,
        *,
        role_name="reader",
        permissions_list=None,
        correlation_id=None,
    ) -> dict:
        agent_id = identifier(agent_id, "agent ID")
        namespace_id = identifier(namespace_id, "namespace ID")
        role_name = role(role_name)
        permission_list = permissions(permissions_list or [])
        with self._operation(
            "grant_set",
            target=agent_id,
            namespace=namespace_id,
            permission="manage",
            correlation=correlation_id,
        ) as conn:
            self._grant(conn, agent_id, namespace_id, role_name, permission_list)
            self._audit(conn, "grant_set", agent_id, namespace_id, correlation_id)
            return {
                "agent_id": agent_id,
                "namespace_id": namespace_id,
                "role": role_name,
                "permissions": permission_list,
            }

    def _credential(self, conn, agent_id, token, label, expires_at):
        credential_id = new_id()
        conn.execute(
            "INSERT INTO credentials(credential_id,agent_id,token_hash,label,created_at,expires_at) VALUES (?,?,?,?,?,?)",
            (credential_id, agent_id, token_hash(token), label, utc_now(), expires_at),
        )
        return {"credential_id": credential_id}

    def credential_create(
        self, agent_id: str, *, label="", expires_at=None, correlation_id=None
    ) -> dict:
        agent_id = identifier(agent_id, "agent ID")
        label = text(label, "credential label", maximum=128, empty=True)
        expires_at = timestamp(expires_at, "expiry")
        with self._operation(
            "credential_create", target=agent_id, permission="manage", correlation=correlation_id
        ) as conn:
            row = conn.execute("SELECT * FROM principals WHERE agent_id=?", (agent_id,)).fetchone()
            if not row or row["revoked_at"]:
                raise NotFoundError("agent not found")
            token = new_token()
            cred = self._credential(conn, agent_id, token, label, expires_at)
            self._audit(conn, "credential_create", cred["credential_id"], None, correlation_id)
            return {**cred, "agent_id": agent_id, "token": token, "expires_at": expires_at}

    def credential_revoke(self, credential_id: str, *, correlation_id=None) -> dict:
        credential_id = identifier(credential_id, "credential ID")
        with self._operation(
            "credential_revoke",
            target=credential_id,
            permission="manage",
            correlation=correlation_id,
        ) as conn:
            row = conn.execute(
                "SELECT * FROM credentials WHERE credential_id=?", (credential_id,)
            ).fetchone()
            if not row:
                raise NotFoundError("credential not found")
            now = utc_now()
            conn.execute(
                "UPDATE credentials SET revoked_at=COALESCE(revoked_at,?) WHERE credential_id=?",
                (now, credential_id),
            )
            self._audit(conn, "credential_revoke", credential_id, None, correlation_id)
            return {"credential_id": credential_id, "revoked_at": now}

    def credential_rotate(
        self, credential_id: str, *, expires_at=None, correlation_id=None
    ) -> dict:
        credential_id = identifier(credential_id, "credential ID")
        expires_at = timestamp(expires_at, "expiry")
        with self._operation(
            "credential_rotate",
            target=credential_id,
            permission="manage",
            correlation=correlation_id,
        ) as conn:
            row = conn.execute(
                "SELECT * FROM credentials WHERE credential_id=?", (credential_id,)
            ).fetchone()
            if not row:
                raise NotFoundError("credential not found")
            token = new_token()
            cred = self._credential(conn, row["agent_id"], token, row["label"], expires_at)
            conn.execute(
                "UPDATE credentials SET revoked_at=COALESCE(revoked_at,?) WHERE credential_id=?",
                (utc_now(), credential_id),
            )
            self._audit(conn, "credential_rotate", credential_id, None, correlation_id)
            return {**cred, "agent_id": row["agent_id"], "token": token, "expires_at": expires_at}

    @aliases({"kind": "kind_value", "metadata": "metadata_value", "confidence": "confidence_value"})
    def append(
        self,
        content: str,
        *,
        namespace_id="default",
        kind_value="observation",
        source_type="agent",
        source_ref=None,
        metadata_value=None,
        dedupe_key=None,
        valid_time=None,
        confidence_value=None,
        locale=None,
        correlation_id=None,
    ) -> dict:
        content = text(content, "content", maximum=65536)
        namespace_id = identifier(namespace_id, "namespace ID")
        kind_value = kind(kind_value)
        source_type = identifier(source_type, "source type")
        source_ref = (
            text(source_ref, "source reference", maximum=512) if source_ref is not None else None
        )
        metadata_value = metadata(metadata_value)
        dedupe_key = text(dedupe_key, "dedupe key", maximum=256) if dedupe_key is not None else None
        valid_time = timestamp(valid_time, "valid time")
        confidence_value = confidence(confidence_value)
        if locale is not None:
            locale = text(locale, "locale", maximum=32)
        with self._operation(
            "memory_append",
            namespace=namespace_id,
            permission="append",
            correlation=correlation_id,
            audit_denial=False,
        ) as conn:
            ns = self._namespace(conn, namespace_id)
            if dedupe_key:
                existing = conn.execute(
                    "SELECT * FROM memories WHERE namespace_id=? AND dedupe_key=?",
                    (namespace_id, dedupe_key),
                ).fetchone()
                if existing:
                    return {**self._memory(existing), "idempotent": True}
            memory_id = new_id()
            now = utc_now()
            try:
                parsed = (
                    self.parser.parse(content, locale)
                    if self.parser
                    else BuiltinParser().parse(content, locale)
                )
            except Exception:
                parsed = BuiltinParser().parse(content, locale)
            if (
                not parsed.extractions
                and self.parser is not None
                and not isinstance(self.parser, BuiltinParser)
            ):
                parsed = BuiltinParser().parse(content, locale)
            provenance = {
                "source_type": source_type,
                "source_ref": source_ref,
                "adapter": parsed.method,
                "parser_version": getattr(self.parser, "version", "builtin-1.0"),
                "ingested_at": now,
                "rule_ids": [e.rule_id for e in parsed.extractions],
                "source_created_at": None,
                "source_updated_at": None,
                "original_actor": self.actor.principal_id,
            }
            memory_status = "accepted" if ns["trusted_ingestion"] else "pending"
            conn.execute(
                "INSERT INTO memories(memory_id,namespace_id,kind,content,normalized_content,status,confidence,source_type,source_ref,actor_id,created_at,updated_at,valid_time,metadata,dedupe_key,provenance) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    memory_id,
                    namespace_id,
                    kind_value,
                    content,
                    normalize(content),
                    memory_status,
                    confidence_value,
                    source_type,
                    source_ref,
                    self.actor.principal_id,
                    now,
                    now,
                    valid_time,
                    encode(metadata_value),
                    dedupe_key,
                    encode(provenance),
                ),
            )
            entities, relations, duplicates, conflicts = [], [], [], []
            if kind_value == "entity":
                entity = self._entity_create(
                    conn,
                    namespace_id,
                    memory_id,
                    metadata_value.get("label", content),
                    metadata_value.get("entity_type", "unknown"),
                    metadata_value.get("aliases", []),
                    provenance,
                    memory_status,
                )
                entities.append(entity)
            for item in parsed.extractions:
                if item.kind == "entity":
                    entities.append(
                        self._entity_create(
                            conn,
                            namespace_id,
                            memory_id,
                            item.value["label"],
                            item.value.get("entity_type", "unknown"),
                            [],
                            {**provenance, "rule": item.to_dict()},
                            memory_status,
                        )
                    )
                elif item.kind == "relation":
                    source = self._entity_create(
                        conn,
                        namespace_id,
                        memory_id,
                        item.value["source"],
                        "unknown",
                        [],
                        {**provenance, "rule": item.to_dict()},
                        memory_status,
                    )
                    target = self._entity_create(
                        conn,
                        namespace_id,
                        memory_id,
                        item.value["target"],
                        "unknown",
                        [],
                        {**provenance, "rule": item.to_dict()},
                        memory_status,
                    )
                    entities.extend([source, target])
                    relation = self._relation_create(
                        conn,
                        namespace_id,
                        source["entity_id"],
                        target["entity_id"],
                        item.value["relation_type"],
                        memory_id,
                        {**provenance, "rule": item.to_dict()},
                        memory_status,
                        item.confidence,
                    )
                    relations.append(relation)
                    conflicts.extend(
                        self._automatic_conflicts(conn, namespace_id, relation, memory_id)
                    )
            for row in conn.execute(
                "SELECT memory_id FROM memories WHERE namespace_id=? AND normalized_content=? AND memory_id<>? ORDER BY created_at,memory_id LIMIT 10",
                (namespace_id, normalize(content), memory_id),
            ).fetchall():
                proposal = self._proposal_create(
                    conn,
                    namespace_id,
                    "duplicate",
                    row["memory_id"],
                    memory_id,
                    None,
                    {"method": "normalized_exact", "normalized_content": normalize(content)},
                )
                if proposal:
                    duplicates.append(proposal)
                    conn.execute(
                        "UPDATE memories SET mention_count=mention_count+1 WHERE memory_id=?",
                        (row["memory_id"],),
                    )
            if self.extractor:
                try:
                    proposed = self.extractor.extract(content, locale)
                    for value in proposed:
                        self._proposal_create(
                            conn,
                            namespace_id,
                            "extraction",
                            memory_id,
                            new_id(),
                            None,
                            {"adapter": self.extractor.health(), "proposal": value},
                        )
                except Exception:
                    pass
            aliases = []
            for entity in entities:
                aliases.extend([entity["label"], *entity["aliases"]])
            self._sync_fts(conn, memory_id, namespace_id, content, normalize(content), aliases)
            embedding_status = self._index_embedding(conn, memory_id, content)
            self._audit(conn, "memory_append", memory_id, namespace_id, correlation_id)
            row = conn.execute("SELECT * FROM memories WHERE memory_id=?", (memory_id,)).fetchone()
            return {
                **self._memory(row),
                "extractions": [e.to_dict() for e in parsed.extractions],
                "unresolved": parsed.unresolved,
                "method": parsed.method,
                "entities": entities,
                "relations": relations,
                "duplicate_candidates": duplicates,
                "conflicts": conflicts,
                "embedding": embedding_status,
            }

    def _entity_create(
        self,
        conn,
        namespace_id,
        memory_id,
        label,
        entity_type,
        aliases,
        provenance,
        memory_status,
        entity_id=None,
    ):
        label = text(label, "entity label", maximum=512)
        entity_type = text(entity_type, "entity type", maximum=128)
        if not isinstance(aliases, list) or any(not isinstance(a, str) for a in aliases):
            raise ValidationError("entity aliases must be a list of strings")
        aliases = [text(a, "alias", maximum=256) for a in aliases]
        entity_id = entity_id or str(
            uuid5(
                NAMESPACE_URL, f"mnemora:{namespace_id}:{normalize(label)}:{normalize(entity_type)}"
            )
        )
        existing = conn.execute(
            "SELECT * FROM entities WHERE namespace_id=? AND entity_id=?", (namespace_id, entity_id)
        ).fetchone()
        if existing:
            if memory_id and not existing["memory_id"]:
                conn.execute(
                    "UPDATE entities SET memory_id=?,updated_at=? WHERE namespace_id=? AND entity_id=?",
                    (memory_id, utc_now(), namespace_id, entity_id),
                )
            return self._entity(
                conn.execute(
                    "SELECT * FROM entities WHERE namespace_id=? AND entity_id=?",
                    (namespace_id, entity_id),
                ).fetchone()
            )
        now = utc_now()
        conn.execute(
            "INSERT INTO entities(namespace_id,entity_id,label,entity_type,aliases,provenance,memory_id,status,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (
                namespace_id,
                entity_id,
                label,
                entity_type,
                encode(list(dict.fromkeys(aliases))),
                encode(provenance),
                memory_id,
                memory_status,
                now,
                now,
            ),
        )
        return self._entity(
            conn.execute(
                "SELECT * FROM entities WHERE namespace_id=? AND entity_id=?",
                (namespace_id, entity_id),
            ).fetchone()
        )

    def _relation_create(
        self,
        conn,
        namespace_id,
        source_id,
        target_id,
        relation_type,
        memory_id,
        provenance,
        memory_status,
        confidence_value=None,
        relation_id=None,
        legacy_id=None,
    ):
        relation_type = text(relation_type, "relation type", maximum=128)
        confidence_value = confidence(confidence_value)
        for entity_id in (source_id, target_id):
            if not conn.execute(
                "SELECT 1 FROM entities WHERE namespace_id=? AND entity_id=?",
                (namespace_id, entity_id),
            ).fetchone():
                raise NotFoundError("entity not found")
        explicit_id = relation_id is not None
        relation_id = relation_id or new_id()
        if (
            relation_id
            and conn.execute(
                "SELECT 1 FROM relations WHERE relation_id=?", (relation_id,)
            ).fetchone()
        ):
            return self._relation(
                conn.execute(
                    "SELECT * FROM relations WHERE relation_id=?", (relation_id,)
                ).fetchone()
            )
        existing = (
            None
            if explicit_id
            else conn.execute(
                "SELECT * FROM relations WHERE namespace_id=? AND source_id=? AND target_id=? AND relation_type=? AND (memory_id=? OR memory_id IS NULL)",
                (namespace_id, source_id, target_id, relation_type, memory_id),
            ).fetchone()
        )
        if existing:
            return self._relation(existing)
        now = utc_now()
        conn.execute(
            "INSERT INTO relations(relation_id,namespace_id,source_id,target_id,relation_type,status,confidence,provenance,memory_id,actor_id,created_at,updated_at,legacy_id) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                relation_id,
                namespace_id,
                source_id,
                target_id,
                relation_type,
                memory_status,
                confidence_value,
                encode(provenance),
                memory_id,
                self.actor.principal_id,
                now,
                now,
                legacy_id,
            ),
        )
        return self._relation(
            conn.execute("SELECT * FROM relations WHERE relation_id=?", (relation_id,)).fetchone()
        )

    def _proposal_create(
        self, conn, namespace_id, proposal_kind, left_id, right_id, relation_id, evidence
    ):
        if left_id and right_id and left_id > right_id and proposal_kind == "conflict":
            left_id, right_id = right_id, left_id
        existing = conn.execute(
            "SELECT * FROM proposals WHERE namespace_id=? AND kind=? AND left_id IS ? AND right_id IS ?",
            (namespace_id, proposal_kind, left_id, right_id),
        ).fetchone()
        if existing:
            return None
        proposal_id = new_id()
        conn.execute(
            "INSERT INTO proposals(proposal_id,namespace_id,kind,left_id,right_id,relation_id,actor_id,evidence,created_at) VALUES (?,?,?,?,?,?,?,?,?)",
            (
                proposal_id,
                namespace_id,
                proposal_kind,
                left_id,
                right_id,
                relation_id,
                self.actor.principal_id,
                encode(metadata(evidence)),
                utc_now(),
            ),
        )
        return self._proposal(
            conn.execute("SELECT * FROM proposals WHERE proposal_id=?", (proposal_id,)).fetchone()
        )

    def _automatic_conflicts(self, conn, namespace_id, relation, memory_id):
        rows = conn.execute(
            "SELECT * FROM relations WHERE namespace_id=? AND source_id=? AND relation_type=? AND target_id<>? AND memory_id IS NOT NULL",
            (namespace_id, relation["source_id"], relation["relation_type"], relation["target_id"]),
        ).fetchall()
        conflicts = []
        for row in rows:
            if row["memory_id"] == memory_id:
                continue
            proposal = self._proposal_create(
                conn,
                namespace_id,
                "conflict",
                row["memory_id"],
                memory_id,
                None,
                {
                    "method": "deterministic_relation",
                    "relation_type": relation["relation_type"],
                    "source_id": relation["source_id"],
                    "targets": [row["target_id"], relation["target_id"]],
                },
            )
            if proposal:
                conflicts.append(proposal)
        return conflicts

    def read(self, memory_id: str) -> dict:
        memory_id = text(memory_id, "memory ID", maximum=200)
        with self._operation("memory_read", target=memory_id) as conn:
            row = self._memory_row(conn, memory_id)
            value = self._memory(row)
            value["entities"] = [
                self._entity(r)
                for r in conn.execute("SELECT * FROM entities WHERE memory_id=?", (memory_id,))
            ]
            value["relations"] = [
                self._relation(r)
                for r in conn.execute("SELECT * FROM relations WHERE memory_id=?", (memory_id,))
            ]
            value["proposals"] = [
                self._proposal(r)
                for r in conn.execute(
                    "SELECT * FROM proposals WHERE namespace_id=? AND (left_id=? OR right_id=?)",
                    (row["namespace_id"], memory_id, memory_id),
                )
            ]
            return value

    @aliases({"limit": "limit_value", "status": "status_value", "kind": "kind_value"})
    def search(
        self,
        query: str,
        *,
        namespace_id="default",
        limit_value=20,
        status_value=None,
        kind_value=None,
        source_type=None,
        source_ref=None,
        actor_id=None,
        since=None,
        until=None,
        include_archived=False,
        mode="lexical",
    ) -> dict:
        query = text(query, "query", maximum=2048, empty=True)
        namespace_id = identifier(namespace_id, "namespace ID")
        limit_value = limit(limit_value)
        if status_value is not None:
            status_value = status(status_value)
        if kind_value is not None:
            kind_value = kind(kind_value)
        if source_type is not None:
            source_type = identifier(source_type, "source type")
        if source_ref is not None:
            source_ref = text(source_ref, "source reference", maximum=512)
        if actor_id is not None:
            actor_id = identifier(actor_id, "actor ID")
        since = timestamp(since, "since")
        until = timestamp(until, "until")
        if mode not in {"lexical", "hybrid"}:
            raise ValidationError("mode must be lexical or hybrid")
        if not isinstance(include_archived, bool):
            raise ValidationError("include_archived must be a boolean")
        filters = {
            "status": status_value,
            "kind": kind_value,
            "source_type": source_type,
            "source_ref": source_ref,
            "actor_id": actor_id,
            "since": since,
            "until": until,
            "include_archived": include_archived,
        }
        with self._operation("memory_search", namespace=namespace_id, permission="read") as conn:
            self._namespace(conn, namespace_id)
            lexical = lexical_search(
                conn,
                namespace_id=namespace_id,
                query=query,
                filters=filters,
                fts=self.db.fts_available,
                limit=limit_value,
            )
            items = [
                {
                    "memory_id": item["row"]["memory_id"],
                    "memory": self._memory(item["row"]),
                    "score": item["lexical"],
                    "channels": {"lexical": item["lexical"], "semantic": None},
                    "exact": item["exact"],
                    "fts": item["fts"],
                }
                for item in lexical
            ]
            semantic = []
            available = (
                self.embedding.health()
                if self.embedding
                else {"available": False, "reason": "disabled"}
            )
            languages = available.get("languages")
            query_limitation = (
                language_limitation(query, languages if isinstance(languages, list) else [])
                if available.get("available")
                else None
            )
            semantic_failure = query_limitation
            if mode == "hybrid" and available.get("available") and not query_limitation:
                model = available
                try:
                    vector = self.embedding.embed([query])[0]
                    if len(vector) != model["dimension"] or not all(
                        isinstance(value, (int, float)) and math.isfinite(value) for value in vector
                    ):
                        raise ValueError("invalid embedding dimension or values")
                except Exception:
                    vector = None
                    semantic_failure = (
                        "embedding inference failed; lexical search remains available"
                    )
                for row in conn.execute(
                    "SELECT v.*,m.* FROM vectors v JOIN memories m ON m.memory_id=v.memory_id WHERE m.namespace_id=? AND v.model_id=? AND v.revision=? AND v.checksum=? AND v.dimension=?",
                    (
                        namespace_id,
                        model["model_id"],
                        model["revision"],
                        model["checksum"],
                        model["dimension"],
                    ),
                ):
                    if vector is None:
                        break
                    if status_value and row["status"] != status_value:
                        continue
                    if kind_value and row["kind"] != kind_value:
                        continue
                    if (
                        not include_archived
                        and not status_value
                        and row["status"] in {"rejected", "archived"}
                    ):
                        continue
                    if source_type and row["source_type"] != source_type:
                        continue
                    if source_ref and row["source_ref"] != source_ref:
                        continue
                    if actor_id and row["actor_id"] != actor_id:
                        continue
                    if since and (row["valid_time"] or row["created_at"]) < since:
                        continue
                    if until and (row["valid_time"] or row["created_at"]) > until:
                        continue
                    stored = list(struct.unpack(f"<{row['dimension']}f", row["vector"]))
                    semantic.append(
                        {"memory_id": row["memory_id"], "score": cosine(vector, stored), "row": row}
                    )
                semantic.sort(key=lambda x: (-x["score"], x["memory_id"]))
                semantic = semantic[:limit_value]
                if semantic:
                    by_id = {i["memory_id"]: i for i in items}
                    for i in semantic:
                        if i["memory_id"] not in by_id:
                            by_id[i["memory_id"]] = {
                                "memory_id": i["memory_id"],
                                "memory": self._memory(i["row"]),
                                "channels": {"lexical": None, "semantic": i["score"]},
                                "exact": False,
                                "fts": False,
                            }
                    fused = fuse(
                        [{**i, "score": i["channels"]["lexical"]} for i in items],
                        semantic,
                        limit=limit_value,
                    )
                    items = []
                    for value in fused:
                        item = by_id[value["memory_id"]]
                        item["score"] = value["rrf"]
                        item["channels"] = {
                            "lexical": value["lexical"],
                            "semantic": value["semantic"],
                        }
                        items.append(item)
            if semantic_failure:
                available = {**available, "available": False, "reason": semantic_failure}
            return {
                "query": query,
                "namespace_id": namespace_id,
                "mode": mode,
                "channel": "hybrid" if semantic else "lexical",
                "degraded": mode == "hybrid" and not semantic,
                "degraded_reason": (
                    available.get("reason") or "no indexed vectors; run model reindex"
                )
                if mode == "hybrid" and not semantic
                else None,
                "semantic": available,
                "language_limitation": query_limitation,
                "items": items,
                "limit": limit_value,
            }

    @aliases({"limit": "limit_value", "status": "status_value", "kind": "kind_value"})
    def list_recent(
        self,
        namespace_id="default",
        *,
        limit_value=20,
        status_value=None,
        kind_value=None,
        include_archived=False,
    ) -> list[dict]:
        namespace_id = identifier(namespace_id, "namespace ID")
        limit_value = limit(limit_value)
        if status_value is not None:
            status_value = status(status_value)
        if kind_value is not None:
            kind_value = kind(kind_value)
        if not isinstance(include_archived, bool):
            raise ValidationError("include_archived must be a boolean")
        with self._operation(
            "memory_list_recent", namespace=namespace_id, permission="read"
        ) as conn:
            self._namespace(conn, namespace_id)
            sql = "SELECT * FROM memories WHERE namespace_id=?"
            params = [namespace_id]
            if status_value:
                sql += " AND status=?"
                params.append(status_value)
            elif not include_archived:
                sql += " AND status NOT IN ('rejected','archived')"
            if kind_value:
                sql += " AND kind=?"
                params.append(kind_value)
            sql += " ORDER BY created_at DESC,memory_id DESC LIMIT ?"
            params.append(limit_value)
            return [self._memory(row) for row in conn.execute(sql, params)]

    def list_entities(self, namespace_id="default") -> list[dict]:
        namespace_id = identifier(namespace_id, "namespace ID")
        with self._operation(
            "memory_list_entities", namespace=namespace_id, permission="read"
        ) as conn:
            return [
                self._entity(row)
                for row in conn.execute(
                    "SELECT * FROM entities WHERE namespace_id=? ORDER BY label,entity_id",
                    (namespace_id,),
                )
            ]

    def graph(self, namespace_id="default") -> dict:
        namespace_id = identifier(namespace_id, "namespace ID")
        with self._operation("memory_graph", namespace=namespace_id, permission="read") as conn:
            return {
                "namespace_id": namespace_id,
                "nodes": [
                    self._entity(row)
                    for row in conn.execute(
                        "SELECT * FROM entities WHERE namespace_id=? ORDER BY entity_id",
                        (namespace_id,),
                    )
                ],
                "edges": [
                    self._relation(row)
                    for row in conn.execute(
                        "SELECT * FROM relations WHERE namespace_id=? ORDER BY relation_id",
                        (namespace_id,),
                    )
                ],
            }

    def propose_relation(
        self,
        namespace_id: str,
        source_id: str,
        target_id: str,
        relation_type: str,
        *,
        evidence=None,
        correlation_id=None,
    ) -> dict:
        namespace_id = identifier(namespace_id, "namespace ID")
        source_id = text(source_id, "source ID", maximum=200)
        target_id = text(target_id, "target ID", maximum=200)
        relation_type = text(relation_type, "relation type", maximum=128)
        evidence = metadata(evidence)
        with self._operation(
            "memory_propose_relation",
            namespace=namespace_id,
            permission="propose",
            correlation=correlation_id,
        ) as conn:
            relation = self._relation_create(
                conn,
                namespace_id,
                source_id,
                target_id,
                relation_type,
                None,
                {"source_type": "agent", "actor": self.actor.principal_id, "evidence": evidence},
                "pending",
            )
            proposal = self._proposal_create(
                conn,
                namespace_id,
                "relation",
                relation["relation_id"],
                None,
                relation["relation_id"],
                evidence,
            )
            self._audit(
                conn,
                "memory_propose_relation",
                relation["relation_id"],
                namespace_id,
                correlation_id,
            )
            return {"relation": relation, "proposal": proposal}

    def report_conflict(
        self, namespace_id: str, left_id: str, right_id: str, reason: str, *, correlation_id=None
    ) -> dict:
        namespace_id = identifier(namespace_id, "namespace ID")
        reason = text(reason, "reason", maximum=2048)
        with self._operation(
            "memory_report_conflict",
            namespace=namespace_id,
            permission="propose",
            correlation=correlation_id,
        ) as conn:
            self._memory_row(conn, left_id, namespace_id)
            self._memory_row(conn, right_id, namespace_id)
            if left_id == right_id:
                raise ValidationError("conflict requires two distinct memories")
            proposal = self._proposal_create(
                conn, namespace_id, "conflict", left_id, right_id, None, {"reason": reason}
            )
            if not proposal:
                raise ConflictError("conflict already reported")
            self._audit(
                conn,
                "memory_report_conflict",
                proposal["proposal_id"],
                namespace_id,
                correlation_id,
            )
            return proposal

    @aliases({"status": "target_status"})
    def review(
        self,
        target_id: str,
        target_status: str,
        *,
        target_type="memory",
        reason=None,
        correlation_id=None,
    ) -> dict:
        target_id = text(target_id, "target ID", maximum=200)
        target_status = status(target_status)
        if target_type not in {"memory", "relation", "proposal"}:
            raise ValidationError("invalid review target type")
        if reason is not None:
            reason = text(reason, "reason", maximum=2048)
        with self._operation("memory_review", target=target_id, correlation=correlation_id) as conn:
            table = {
                "memory": ("memories", "memory_id"),
                "relation": ("relations", "relation_id"),
                "proposal": ("proposals", "proposal_id"),
            }[target_type]
            row = conn.execute(
                f"SELECT * FROM {table[0]} WHERE {table[1]}=?", (target_id,)
            ).fetchone()
            if not row:
                raise NotFoundError("target not found")
            self._require(conn, "review", row["namespace_id"])
            now = utc_now()
            entry = {"actor_id": self.actor.principal_id, "status": target_status, "timestamp": now}
            if reason is not None:
                entry["reason"] = reason
            if target_type == "memory":
                provenance = decode(row["provenance"], {})
                if not isinstance(provenance.get("reviews"), list):
                    provenance["reviews"] = []
                provenance["reviews"].append(entry)
                conn.execute(
                    "UPDATE memories SET status=?,updated_at=?,provenance=? WHERE memory_id=?",
                    (target_status, now, encode(provenance), target_id),
                )
            elif target_type == "relation":
                provenance = decode(row["provenance"], {})
                if not isinstance(provenance.get("reviews"), list):
                    provenance["reviews"] = []
                provenance["reviews"].append(entry)
                conn.execute(
                    "UPDATE relations SET status=?,updated_at=?,provenance=? WHERE relation_id=?",
                    (target_status, now, encode(provenance), target_id),
                )
            else:
                if target_status not in {"accepted", "rejected"}:
                    raise ValidationError("proposal review must be accepted or rejected")
                evidence = decode(row["evidence"], {})
                if not isinstance(evidence.get("reviews"), list):
                    evidence["reviews"] = []
                evidence["reviews"].append(entry)
                conn.execute(
                    "UPDATE proposals SET status=?,resolved_at=?,evidence=? WHERE proposal_id=?",
                    (target_status, now, encode(evidence), target_id),
                )
                if row["relation_id"]:
                    relation = conn.execute(
                        "SELECT provenance FROM relations WHERE relation_id=?",
                        (row["relation_id"],),
                    ).fetchone()
                    if relation:
                        provenance = decode(relation["provenance"], {})
                        if not isinstance(provenance.get("reviews"), list):
                            provenance["reviews"] = []
                        provenance["reviews"].append(entry)
                        conn.execute(
                            "UPDATE relations SET status=?,updated_at=?,provenance=? WHERE relation_id=?",
                            (target_status, now, encode(provenance), row["relation_id"]),
                        )
            self._audit(
                conn,
                "memory_review",
                target_id,
                row["namespace_id"],
                correlation_id,
                summary=f"{target_type} reviewed: {target_status}",
            )
            return {
                "target_id": target_id,
                "target_type": target_type,
                "status": target_status,
                "reason": reason,
            }

    @aliases(
        {
            "kind": "kind_value",
            "metadata": "metadata_value",
            "confidence": "confidence_value",
            "status": "target_status",
        }
    )
    def update(
        self,
        memory_id: str,
        *,
        content=None,
        kind_value=None,
        metadata_value=None,
        confidence_value=None,
        valid_time=None,
        target_status=None,
        correlation_id=None,
    ) -> dict:
        memory_id = text(memory_id, "memory ID", maximum=200)
        if content is not None:
            content = text(content, "content", maximum=65536)
        if kind_value is not None:
            kind_value = kind(kind_value)
        if metadata_value is not None:
            metadata_value = metadata(metadata_value)
        if confidence_value is not None:
            confidence_value = confidence(confidence_value)
        if valid_time is not None:
            valid_time = timestamp(valid_time, "valid time")
        if target_status is not None:
            target_status = status(target_status)
        with self._operation("memory_update", target=memory_id, correlation=correlation_id) as conn:
            row = self._memory_row(conn, memory_id)
            self._require(conn, "update", row["namespace_id"])
            if not any(
                x is not None
                for x in (
                    content,
                    kind_value,
                    metadata_value,
                    confidence_value,
                    valid_time,
                    target_status,
                )
            ):
                raise ValidationError("no update fields provided")
            provenance = decode(row["provenance"], {})
            if content is not None and content != row["content"]:
                provenance.setdefault("history", []).append(
                    {
                        "content": row["content"],
                        "updated_at": utc_now(),
                        "actor_id": self.actor.principal_id,
                    }
                )
            new_content = content if content is not None else row["content"]
            new_kind = kind_value if kind_value is not None else row["kind"]
            new_meta = metadata_value if metadata_value is not None else decode(row["metadata"], {})
            new_conf = confidence_value if confidence_value is not None else row["confidence"]
            new_valid = valid_time if valid_time is not None else row["valid_time"]
            new_status = target_status if target_status is not None else row["status"]
            conn.execute(
                "UPDATE memories SET content=?,normalized_content=?,kind=?,metadata=?,confidence=?,valid_time=?,status=?,provenance=?,updated_at=? WHERE memory_id=?",
                (
                    new_content,
                    normalize(new_content),
                    new_kind,
                    encode(new_meta),
                    new_conf,
                    new_valid,
                    new_status,
                    encode(provenance),
                    utc_now(),
                    memory_id,
                ),
            )
            self._sync_fts(
                conn,
                memory_id,
                row["namespace_id"],
                new_content,
                normalize(new_content),
                aliases_for(conn, memory_id),
            )
            if content is not None and content != row["content"]:
                conn.execute("DELETE FROM vectors WHERE memory_id=?", (memory_id,))
                self._index_embedding(conn, memory_id, new_content)
            self._audit(conn, "memory_update", memory_id, row["namespace_id"], correlation_id)
            return self._memory(
                conn.execute("SELECT * FROM memories WHERE memory_id=?", (memory_id,)).fetchone()
            )

    def archive(self, memory_id: str, *, correlation_id=None) -> dict:
        memory_id = text(memory_id, "memory ID", maximum=200)
        with self._operation(
            "memory_archive", target=memory_id, correlation=correlation_id
        ) as conn:
            row = self._memory_row(conn, memory_id)
            self._require(conn, "archive", row["namespace_id"])
            conn.execute(
                "UPDATE memories SET status='archived',updated_at=? WHERE memory_id=?",
                (utc_now(), memory_id),
            )
            self._audit(conn, "memory_archive", memory_id, row["namespace_id"], correlation_id)
            return self._memory(
                conn.execute("SELECT * FROM memories WHERE memory_id=?", (memory_id,)).fetchone()
            )

    def delete(self, memory_id: str, *, correlation_id=None) -> dict:
        memory_id = text(memory_id, "memory ID", maximum=200)
        with self._operation("memory_delete", target=memory_id, correlation=correlation_id) as conn:
            row = self._memory_row(conn, memory_id)
            self._require(conn, "delete", row["namespace_id"])
            conn.execute("DELETE FROM vectors WHERE memory_id=?", (memory_id,))
            conn.execute("UPDATE proposals SET left_id=NULL WHERE left_id=?", (memory_id,))
            conn.execute("UPDATE proposals SET right_id=NULL WHERE right_id=?", (memory_id,))
            if conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='memory_fts'"
            ).fetchone():
                fts_row = conn.execute(
                    "SELECT row_id FROM memory_fts_ids WHERE memory_id=?", (memory_id,)
                ).fetchone()
                if fts_row:
                    conn.execute("DELETE FROM memory_fts WHERE rowid=?", (fts_row[0],))
            conn.execute("DELETE FROM memories WHERE memory_id=?", (memory_id,))
            self._audit(conn, "memory_delete", memory_id, row["namespace_id"], correlation_id)
            return {"memory_id": memory_id, "deleted": True}

    @aliases({"limit": "limit_value"})
    def audit(self, namespace_id=None, *, limit_value=50) -> list[dict]:
        if namespace_id is not None:
            namespace_id = identifier(namespace_id, "namespace ID")
        limit_value = limit(limit_value, 50)
        with self._operation(
            "memory_get_audit",
            namespace=namespace_id,
            permission="audit" if namespace_id else None,
            audit_denial=True,
        ) as conn:
            p = principal(conn, self.actor)
            if namespace_id:
                rows = conn.execute(
                    "SELECT * FROM audit WHERE namespace_id=? ORDER BY timestamp DESC,audit_id DESC LIMIT ?",
                    (namespace_id, limit_value),
                ).fetchall()
            elif p["role"] == "owner":
                rows = conn.execute(
                    "SELECT * FROM audit ORDER BY timestamp DESC,audit_id DESC LIMIT ?",
                    (limit_value,),
                ).fetchall()
            else:
                grants = conn.execute(
                    "SELECT namespace_id,role,permissions FROM grants WHERE agent_id=?",
                    (self.actor.principal_id,),
                ).fetchall()
                accessible = [
                    row["namespace_id"]
                    for row in grants
                    if "audit"
                    in set(decode(row["permissions"], []))
                    | set(ROLE_PERMISSIONS.get(row["role"], set()))
                ]
                if not accessible:
                    raise AuthorizationError("access denied")
                placeholders = ",".join("?" for _ in accessible)
                rows = conn.execute(
                    f"SELECT * FROM audit WHERE namespace_id IN ({placeholders}) ORDER BY timestamp DESC,audit_id DESC LIMIT ?",
                    (*accessible, limit_value),
                ).fetchall()
            return [dict(row) for row in rows]

    def status(self) -> dict:
        with self._operation("memory_get_status", audit_denial=False) as conn:
            principal(conn, self.actor)
            with self.db.connect() as check:
                version = check.execute("PRAGMA user_version").fetchone()[0]
            semantic = (
                self.embedding.health()
                if self.embedding
                else {
                    "available": False,
                    "reason": "disabled",
                    "model_id": None,
                    "revision": None,
                    "checksum": None,
                }
            )
            adapters = {
                "parser": self.parser.health() if self.parser else {"available": False},
                "duckling": {"available": False, "reason": "not configured"},
                "cactus": {
                    "available": False,
                    "reason": "candidate not accepted; no runtime dependency",
                },
                "llm": self.extractor.health()
                if self.extractor
                else {"available": False, "reason": "disabled"},
            }
            if self.parser and getattr(self.parser, "id", "") == "duckling":
                adapters["duckling"] = self.parser.health()
            return {
                "ok": True,
                "schema_version": version,
                "supported_schema_version": SCHEMA_VERSION,
                "storage": "sqlite",
                "journal_mode": self.db.journal_mode,
                "fts5": self.db.fts_available,
                "lexical_fallback": not self.db.fts_available,
                "semantic": semantic,
                "adapters": adapters,
                "mcp": {
                    "transport": "stdio",
                    "sdk_installed": importlib.util.find_spec("mcp") is not None,
                },
                "namespaces": [
                    r["namespace_id"]
                    for r in conn.execute(
                        "SELECT namespace_id FROM grants WHERE agent_id=? ORDER BY namespace_id",
                        (self.actor.principal_id,),
                    )
                ],
                "pending_migrations": 0,
            }

    def backup(self, destination: str | Path, *, base_dir=None, correlation_id=None) -> dict:
        self._owner_check("backup", str(destination))
        path = self.db.backup(destination, base_dir=base_dir)
        with self.db.transaction() as conn:
            self._audit(conn, "backup", path, None, correlation_id)
        return {"path": path}

    def restore(
        self, source: str | Path, *, base_dir=None, backup=None, correlation_id=None
    ) -> dict:
        self._owner_check("restore", str(source))
        with self.db.connect() as conn:
            prior = [dict(row) for row in conn.execute("SELECT * FROM audit")]
        result = self.db.restore(source, base_dir=base_dir, backup=backup)
        with self.db.transaction() as conn:
            for row in prior:
                conn.execute(
                    "INSERT OR IGNORE INTO audit(audit_id,actor_id,credential_id,namespace_id,operation,target_id,timestamp,correlation_id,request_id,result,summary) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    tuple(
                        row[k]
                        for k in (
                            "audit_id",
                            "actor_id",
                            "credential_id",
                            "namespace_id",
                            "operation",
                            "target_id",
                            "timestamp",
                            "correlation_id",
                            "request_id",
                            "result",
                            "summary",
                        )
                    ),
                )
            self._audit(conn, "restore", str(source), None, correlation_id)
        return result

    def inspect_import(self, path, *, namespace_id="default", batch_id=None, base_dir=None) -> dict:
        from .migration import apply, inspect, read_source

        self._owner_check("migration_inspect", str(path))
        data, digest, source = read_source(path, base_dir)
        plan = inspect(data, source_sha256=digest, namespace_id=namespace_id, batch_id=batch_id)
        report = apply(self, None, plan, dry_run=True, source_ref=str(source))
        plan.pop("data", None)
        return {**plan, "report": report, "dry_run": True, "source": str(source)}

    def import_file(
        self,
        path,
        *,
        namespace_id="default",
        batch_id=None,
        dry_run=False,
        base_dir=None,
        correlation_id=None,
    ) -> dict:
        from .migration import apply, inspect, read_source

        self._owner_check("memory_import", str(path))
        data, digest, source = read_source(path, base_dir)
        plan = inspect(data, source_sha256=digest, namespace_id=namespace_id, batch_id=batch_id)
        if dry_run:
            return {
                "batch_id": plan["batch_id"],
                "source_sha256": digest,
                "dry_run": True,
                "report": apply(self, None, plan, dry_run=True, source_ref=str(source)),
            }
        with self.db.connect() as conn:
            existing = conn.execute(
                "SELECT * FROM imports WHERE batch_id=?", (plan["batch_id"],)
            ).fetchone()
            if existing:
                if existing["source_sha256"] != digest:
                    raise ConflictError("import batch already exists with different source")
                return {
                    "batch_id": plan["batch_id"],
                    "source_sha256": digest,
                    "dry_run": False,
                    "idempotent": True,
                    "report": decode(existing["report"], {}),
                }
            same = conn.execute(
                "SELECT * FROM imports WHERE namespace_id=? AND source_sha256=?",
                (namespace_id, digest),
            ).fetchone()
            if same:
                return {
                    "batch_id": same["batch_id"],
                    "source_sha256": digest,
                    "dry_run": False,
                    "idempotent": True,
                    "report": decode(same["report"], {}),
                }
            self._namespace(conn, namespace_id)
        backup = None
        if self.db.path:
            backup = self.db.backup(
                self.db.path.parent
                / "backups"
                / f"pre-import-{plan['batch_id'][:16]}-{new_id()}.sqlite3"
            )
        with self._operation(
            "memory_import", namespace=namespace_id, permission="manage", correlation=correlation_id
        ) as conn:
            report = apply(self, conn, plan, source_ref=str(source))
            conn.execute(
                "INSERT INTO imports(batch_id,namespace_id,source_sha256,format,report,applied_at,actor_id) VALUES (?,?,?,?,?,?,?)",
                (
                    plan["batch_id"],
                    namespace_id,
                    digest,
                    plan["format"],
                    encode(report),
                    utc_now(),
                    self.actor.principal_id,
                ),
            )
            self._audit(conn, "memory_import", plan["batch_id"], namespace_id, correlation_id)
            return {
                "batch_id": plan["batch_id"],
                "source_sha256": digest,
                "dry_run": False,
                "backup": backup,
                "report": report,
            }

    def export(self, namespace_id=None, *, format="mnemora", include_audit=False) -> dict:
        from .migration import export_data

        if namespace_id is not None:
            namespace_id = identifier(namespace_id, "namespace ID")
        if format not in {"mnemora", "cortexkg"}:
            raise ValidationError("invalid export format")
        with self._operation(
            "memory_export", namespace=namespace_id, permission="export", audit_denial=True
        ) as conn:
            if namespace_id:
                self._namespace(conn, namespace_id)
                namespaces = [namespace_id]
            else:
                namespaces = [
                    r["namespace_id"]
                    for r in conn.execute(
                        "SELECT namespace_id FROM grants WHERE agent_id=?",
                        (self.actor.principal_id,),
                    )
                ]
            return export_data(self, conn, namespaces, format=format, include_audit=include_audit)

    def export_file(
        self,
        destination,
        *,
        namespace_id=None,
        format="mnemora",
        base_dir=None,
        force=False,
        include_audit=False,
    ) -> dict:
        import os

        data = self.export(namespace_id, format=format, include_audit=include_audit)
        target = safe_path(destination, base_dir)
        if target.exists() and not force:
            raise ValidationError("export destination already exists")
        target.parent.mkdir(parents=True, exist_ok=True)
        temp = target.with_name(f".{target.name}.{new_id()}.tmp")
        try:
            temp.write_text(
                json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8"
            )
            os.chmod(temp, 0o600)
            os.replace(temp, target)
        except OSError as exc:
            temp.unlink(missing_ok=True)
            raise ValidationError("cannot write export file") from exc
        return {"path": str(target), "format": format}

    def reindex_embeddings(self, namespace_id="default", *, correlation_id=None) -> dict:
        namespace_id = identifier(namespace_id, "namespace ID")
        with self._operation(
            "embedding_reindex",
            namespace=namespace_id,
            permission="manage",
            correlation=correlation_id,
        ) as conn:
            if not self.embedding or not self.embedding.health().get("available"):
                return {"available": False, "written": 0, "reason": "semantic adapter unavailable"}
            model = self.embedding.health()
            rows = conn.execute(
                "SELECT memory_id,content FROM memories WHERE namespace_id=? ORDER BY memory_id",
                (namespace_id,),
            ).fetchall()
            skipped = {
                row["memory_id"]
                for row in rows
                if language_limitation(row["content"], model.get("languages") or [])
            }
            rows = [row for row in rows if row["memory_id"] not in skipped]
            vectors = self.embedding.embed([r["content"] for r in rows]) if rows else []
            if len(vectors) != len(rows):
                raise ValidationError("embedding adapter returned an invalid number of vectors")
            for row, vector in zip(rows, vectors):
                if len(vector) != model["dimension"] or not all(
                    isinstance(x, (int, float)) and math.isfinite(x) for x in vector
                ):
                    raise ValidationError("embedding dimension or values are invalid")
                conn.execute(
                    "INSERT INTO vectors(memory_id,model_id,revision,dimension,checksum,vector,created_at) VALUES (?,?,?,?,?,?,?) ON CONFLICT(memory_id,model_id,revision,checksum) DO UPDATE SET vector=excluded.vector,created_at=excluded.created_at",
                    (
                        row["memory_id"],
                        model["model_id"],
                        model["revision"],
                        model["dimension"],
                        model["checksum"],
                        struct.pack(f"<{len(vector)}f", *vector),
                        utc_now(),
                    ),
                )
            self._audit(conn, "embedding_reindex", namespace_id, namespace_id, correlation_id)
            return {
                "available": True,
                "written": len(rows),
                "skipped": sorted(skipped),
                "model_id": model["model_id"],
                "revision": model["revision"],
            }
