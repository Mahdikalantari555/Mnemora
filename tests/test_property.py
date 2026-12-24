import json
import random
import string
import unittest
from datetime import datetime

from mnemora import Database, MemoryService, NotFoundError, ValidationError


class PropertyTests(unittest.TestCase):
    def test_relation_endpoints_never_dangle(self):
        service = MemoryService(Database())
        source = service.append("entity: Source")["entities"][0]["entity_id"]
        target = service.append("entity: Target")["entities"][0]["entity_id"]
        for invalid in ("missing", "x" * 201):
            with self.assertRaises((NotFoundError, ValidationError)):
                service.propose_relation("default", source, invalid, "related_to")
        relation = service.propose_relation("default", source, target, "related_to")
        self.assertEqual(relation["relation"]["source_id"], source)
        self.assertEqual(relation["relation"]["target_id"], target)
        self.assertTrue(service.db.integrity()["ok"])

    def test_ids_timestamps_metadata_roundtrip(self):
        rng = random.Random(42)
        service = MemoryService(Database())
        seen = set()
        for index in range(100):
            value = "".join(rng.choice(string.ascii_letters + " فارسی") for _ in range(20))
            meta = {"index": index, "nested": {"value": value, "list": [index, True, None]}}
            row = service.append(value, metadata_value=meta)
            self.assertNotIn(row["memory_id"], seen)
            seen.add(row["memory_id"])
            self.assertIsNotNone(
                datetime.fromisoformat(row["created_at"].replace("Z", "+00:00")).tzinfo
            )
            self.assertEqual(service.read(row["memory_id"])["metadata"], meta)
            self.assertEqual(json.loads(json.dumps(row, ensure_ascii=False)), row)


if __name__ == "__main__":
    unittest.main()
