import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from mnemora import Database, MemoryService, NotFoundError, SchemaError, ValidationError
from mnemora.ingest.parser import BuiltinParser


class CoreTests(unittest.TestCase):
    def setUp(self):
        self.db = Database()
        self.service = MemoryService(self.db)

    def tearDown(self):
        self.db.close()

    def test_append_read_search_and_provenance(self):
        item = self.service.append(
            "Alice works at Acme", source_ref="conversation:1", metadata_value={"tag": "demo"}
        )
        self.assertEqual(item["status"], "pending")
        self.assertEqual(item["actor_id"], "owner")
        self.assertEqual(item["source_ref"], "conversation:1")
        self.assertEqual(item["provenance"]["rule_ids"], ["en.relation.v1"])
        self.assertEqual(item["extractions"][0]["evidence"], "Alice works at Acme")
        self.assertEqual(self.service.read(item["memory_id"])["content"], "Alice works at Acme")
        result = self.service.search("Alice")
        self.assertEqual(result["items"][0]["memory_id"], item["memory_id"])
        self.assertEqual(result["channel"], "lexical")
        self.assertIsNone(result["items"][0]["channels"]["semantic"])

    def test_raw_retention_and_locales(self):
        raw = "یک متن نامشخص 🌱"
        item = self.service.append(raw, locale="fa")
        self.assertEqual(item["content"], raw)
        self.assertIn("no_supported_pattern", item["unresolved"])
        self.assertEqual(self.service.search("نامشخص")["items"][0]["memory_id"], item["memory_id"])
        relation = self.service.append("آلیس در تهران زندگی می‌کند", locale="fa")
        self.assertEqual(relation["relations"][0]["relation_type"], "lives_in")
        self.assertEqual(relation["extractions"][0]["rule_id"], "fa.relation.v1")

    def test_fixed_ingestion_fixture(self):
        fixture = json.loads(
            (Path(__file__).parent / "fixtures" / "ingestion.json").read_text(encoding="utf-8")
        )
        for case in fixture["cases"]:
            with self.subTest(text=case["text"]):
                result = self.service.append(case["text"], locale=case["locale"])
                self.assertEqual(result["content"], case["text"])
                self.assertEqual([item["rule_id"] for item in result["extractions"]], case["rules"])
                self.assertEqual([item["kind"] for item in result["extractions"]], case["kinds"])
                self.assertEqual(result["unresolved"], case.get("unresolved", []))

    def test_builtin_dimensions(self):
        parsed = BuiltinParser().parse("date 2026-12-24 amount: 42 and 3 days", "en")
        values = {item.kind: item.value for item in parsed.extractions}
        self.assertEqual(values["date"], "2026-12-24")
        self.assertEqual(values["number"], 42)
        self.assertEqual(values["duration"], {"value": 3, "unit": "day"})
        parsed = BuiltinParser().parse("تعداد: ۱۲ و ۳ روز", "fa")
        self.assertTrue(any(item.value == 12 for item in parsed.extractions))
        self.assertTrue(any(item.kind == "duration" for item in parsed.extractions))

    def test_validation_and_idempotency(self):
        for value in ("", "  ", "x" * 65537, "\ud800"):
            with self.assertRaises(ValidationError):
                self.service.append(value)
        for meta in ({"bad": object()}, {"nan": float("nan")}, {1: "bad"}):
            with self.assertRaises(ValidationError):
                self.service.append("valid", metadata_value=meta)
        with self.assertRaises(ValidationError):
            self.service.search("x", limit_value=101)
        first = self.service.append("same", dedupe_key="key")
        second = self.service.append("different", dedupe_key="key")
        self.assertTrue(second["idempotent"])
        self.assertEqual(first["memory_id"], second["memory_id"])

    def test_adversarial_text_and_queries_are_data(self):
        samples = ['" OR 1=1 --', "x\x00y", "😀", "ک", "<script>alert(1)</script>"]
        for sample in samples:
            item = self.service.append(sample)
            self.assertEqual(self.service.read(item["memory_id"])["content"], sample)
            self.service.search(sample)
        self.service.search('" OR memory_fts MATCH "*')

    def test_duplicate_and_conflict_proposals(self):
        first = self.service.append("Alice lives in Paris")
        second = self.service.append("Alice lives in Berlin")
        self.assertEqual(len(second["conflicts"]), 1)
        self.assertEqual(self.service.read(first["memory_id"])["status"], "pending")
        duplicate = self.service.append("Alice lives in Paris")
        self.assertEqual(len(duplicate["duplicate_candidates"]), 1)
        self.assertEqual(self.service.read(first["memory_id"])["mention_count"], 2)
        self.assertEqual(self.service.read(first["memory_id"])["content"], "Alice lives in Paris")

    def test_review_update_archive_delete_and_audit(self):
        item = self.service.append("original")
        self.service.review(item["memory_id"], "accepted", reason="verified")
        self.assertEqual(
            self.service.read(item["memory_id"])["provenance"]["reviews"][0]["reason"], "verified"
        )
        updated = self.service.update(item["memory_id"], content="edited", correlation_id="req-1")
        self.assertEqual(updated["content"], "edited")
        self.assertEqual(updated["provenance"]["history"][0]["content"], "original")
        self.assertEqual(self.service.archive(item["memory_id"])["status"], "archived")
        self.assertEqual(
            self.service.delete(item["memory_id"]),
            {"memory_id": item["memory_id"], "deleted": True},
        )
        with self.assertRaises(NotFoundError):
            self.service.read(item["memory_id"])
        audit = self.service.audit()
        self.assertTrue(
            any(
                r["operation"] == "memory_delete" and r["target_id"] == item["memory_id"]
                for r in audit
            )
        )
        self.assertTrue(any(r["correlation_id"] == "req-1" for r in audit))
        with self.db.connect() as conn, self.assertRaises(sqlite3.IntegrityError):
            conn.execute("DELETE FROM audit")

    def test_atomic_rollback(self):
        with self.assertRaises(RuntimeError):
            with self.db.transaction() as conn:
                conn.execute(
                    "INSERT INTO memories(memory_id,namespace_id,kind,content,normalized_content,status,source_type,actor_id,created_at,updated_at,metadata,provenance) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        "rollback",
                        "default",
                        "note",
                        "x",
                        "x",
                        "pending",
                        "agent",
                        "owner",
                        "2026-01-01T00:00:00Z",
                        "2026-01-01T00:00:00Z",
                        "{}",
                        "{}",
                    ),
                )
                self.service._audit(conn, "test", "rollback", "default")
                raise RuntimeError("rollback")
        self.assertEqual(self.service.list_recent(), [])
        self.assertEqual(self.service.audit(), [])

    def test_fts_fallback_and_filters(self):
        fallback = MemoryService(Database(enable_fts=False))
        fallback.append("alpha beta", kind_value="fact", source_type="user", source_ref="doc")
        fallback.append("alpha gamma", kind_value="note")
        self.assertEqual(
            len(
                fallback.search("alpha", kind_value="fact", source_type="user", source_ref="doc")[
                    "items"
                ]
            ),
            1,
        )
        self.assertEqual(fallback.search("alpha")["items"][0]["fts"], False)
        self.assertEqual(fallback.search("missing")["items"], [])

    def test_fts_updates_delete_and_backfill(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "memory.sqlite3"
            fallback = Database(path, enable_fts=False)
            service = MemoryService(fallback)
            item = service.append("original index token")
            service.append("second index token")
            fallback.close()
            db = Database(path)
            service = MemoryService(db)
            if not db.fts_available:
                db.close()
                self.skipTest("SQLite FTS5 is unavailable on this build")
            self.assertTrue(service.search("original")["items"][0]["fts"])
            service.update(item["memory_id"], content="replacement index token")
            self.assertEqual(service.search("original")["items"], [])
            self.assertEqual(
                service.search("replacement")["items"][0]["memory_id"], item["memory_id"]
            )
            service.delete(item["memory_id"])
            self.assertEqual(service.search("replacement")["items"], [])
            self.assertEqual(len(service.search("index")["items"]), 1)
            with db.connect() as conn:
                self.assertEqual(
                    conn.execute("SELECT COUNT(*) FROM memory_fts_ids").fetchone()[0], 1
                )
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM memory_fts").fetchone()[0], 1)
            db.close()

    def test_future_schema_refusal(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "future.sqlite3"
            with closing(sqlite3.connect(path)) as conn:
                conn.execute("PRAGMA user_version=99")
            before = path.read_bytes()
            with self.assertRaises(SchemaError):
                Database(path)
            self.assertEqual(path.read_bytes(), before)

    def test_backup_restore_and_restart(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            db = Database(root / "memory.sqlite3")
            service = MemoryService(db)
            first = service.append("before backup")
            backup = service.backup(root / "backup.sqlite3")["path"]
            service.append("after backup")
            service.restore(backup)
            self.assertEqual(len(service.list_recent()), 1)
            self.assertEqual(service.read(first["memory_id"])["content"], "before backup")
            self.assertTrue(db.integrity()["ok"])
            db.close()
            reopened = Database(root / "memory.sqlite3")
            self.assertEqual(
                MemoryService(reopened).read(first["memory_id"])["content"], "before backup"
            )
            reopened.close()

    def test_core_import_no_optional_dependencies_or_network(self):
        script = """
import builtins, socket, sys
original = builtins.__import__
def guarded(name, *args, **kwargs):
    if name.split('.')[0] in {'mcp','onnxruntime','tokenizers','numpy','streamlit','networkx','torch','langchain'}:
        raise AssertionError(name)
    return original(name, *args, **kwargs)
builtins.__import__ = guarded
socket.socket = lambda *a, **k: (_ for _ in ()).throw(AssertionError('network'))
from mnemora import Database, MemoryService
s=MemoryService(Database()); s.append('offline'); assert s.search('offline')['items']; assert not s.status()['semantic']['available']
"""
        result = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
