import json
import tempfile
import unittest
from pathlib import Path

from mnemora import Database, MemoryService, ValidationError


class MigrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.db = Database(self.root / "memory.sqlite3")
        self.service = MemoryService(self.db)

    def tearDown(self):
        self.db.close()
        self.temp.cleanup()

    def graph(self):
        return {
            "directed": True,
            "multigraph": False,
            "graph": {"custom": "root"},
            "nodes": [
                {
                    "id": "n1",
                    "label": "Alice",
                    "entity_type": "person",
                    "status": "confirmed",
                    "created_at": "2020-01-01T00:00:00Z",
                    "mention_count": 3,
                    "custom": {"keep": True},
                },
                {"id": "n2", "label": "Acme", "status": "unreviewed"},
            ],
            "links": [{"source": "n1", "target": "n2", "label": "works_at", "extra": 42}],
        }

    def test_dry_run_idempotency_metadata_and_source_integrity(self):
        source = self.root / "graph.json"
        original = json.dumps(self.graph(), ensure_ascii=False).encode()
        source.write_bytes(original)
        dry = self.service.import_file(source, dry_run=True)
        self.assertTrue(dry["dry_run"])
        self.assertEqual(len(dry["report"]["imported"]), 3)
        self.assertEqual(self.service.list_recent(), [])
        applied = self.service.import_file(source)
        self.assertEqual(len(applied["report"]["imported"]), 3)
        self.assertTrue(Path(applied["backup"]).exists())
        replay = self.service.import_file(source)
        self.assertTrue(replay["idempotent"])
        self.assertEqual(len(self.service.list_recent()), 2)
        self.assertEqual(len(self.service.graph()["edges"]), 1)
        row = self.service.list_recent()[0]
        self.assertEqual(row["source_type"], "legacy_cortexkg")
        self.assertEqual(source.read_bytes(), original)
        legacy = self.service.export(format="cortexkg")
        self.assertEqual(legacy["nodes"][0]["custom"], {"keep": True})
        self.assertEqual(legacy["links"][0]["extra"], 42)
        self.db.close()
        self.db = Database(self.root / "memory.sqlite3")
        self.service = MemoryService(self.db)
        self.assertEqual(len(self.service.graph()["edges"]), 1)
        self.assertEqual(
            self.service.read(applied["report"]["imported"][0]["memory_id"])["content"], "Alice"
        )
        self.assertEqual(source.read_bytes(), original)

    def test_missing_timestamps_remain_unknown(self):
        source = self.root / "graph.json"
        source.write_text(json.dumps(self.graph()))
        self.service.import_file(source)
        records = self.service.list_recent()
        acme = next(r for r in records if r["content"] == "Acme")
        self.assertIsNone(acme["source_created_at"])
        self.assertIsNone(acme["source_updated_at"])
        self.assertIsNone(acme["provenance"]["source_created_at"])

    def test_malformed_and_dangling(self):
        source = self.root / "bad.json"
        source.write_text(
            json.dumps(
                {
                    "nodes": [{"id": "a"}, {"id": "a"}],
                    "links": [{"source": "a", "target": "missing"}],
                }
            )
        )
        report = self.service.import_file(source, dry_run=True)["report"]
        self.assertEqual(len(report["rejected"]), 2)
        with self.assertRaises(ValidationError):
            self.service.import_file(self.root / "missing.json")
        with self.assertRaises(ValidationError):
            self.service.import_file(source, base_dir=self.root / "confined")

    def test_malformed_status_aliases_and_loss_report(self):
        source = self.root / "bad-fields.json"
        source.write_text(
            json.dumps(
                {
                    "nodes": [{"id": "n", "label": "Node", "status": [], "aliases": [3, "valid"]}],
                    "links": [{"source": "n", "target": "missing"}],
                }
            )
        )
        dry = self.service.import_file(source, dry_run=True)
        self.assertEqual(len(dry["report"]["loss_report"]), 1)
        self.assertTrue(any(item["field"] == "aliases" for item in dry["report"]["transformed"]))
        self.service.import_file(source)
        self.assertEqual(self.service.graph()["nodes"][0]["aliases"], ["valid"])

    def test_native_roundtrip(self):
        item = self.service.append("native memory", metadata_value={"key": "value"})
        data = self.service.export("default")
        source = self.root / "native.json"
        source.write_text(json.dumps(data, ensure_ascii=False))
        fresh = Database(self.root / "fresh.sqlite3")
        restored = MemoryService(fresh)
        restored.import_file(source)
        self.assertEqual(restored.read(item["memory_id"])["content"], "native memory")
        self.assertEqual(restored.read(item["memory_id"])["metadata"], {"key": "value"})
        fresh.close()


if __name__ == "__main__":
    unittest.main()
