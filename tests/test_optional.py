import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from mnemora import Database, MemoryService, ValidationError
from mnemora.adapters.duckling import DucklingParser
from mnemora.adapters.onnx import ONNXEmbedding, install_model


class NamedTestEmbedding:
    def health(self):
        return {
            "available": True,
            "model_id": "named-test",
            "revision": "1",
            "dimension": 2,
            "checksum": "test",
            "languages": ["en"],
        }

    def embed(self, texts):
        return [[1.0, 0.0] if "alpha" in text else [0.0, 1.0] for text in texts]


class WrongDimensionEmbedding(NamedTestEmbedding):
    def embed(self, texts):
        return [[1.0] for _ in texts]


class OptionalTests(unittest.TestCase):
    def test_hybrid_degrades_without_model(self):
        service = MemoryService(Database())
        service.append("alpha")
        result = service.search("alpha", mode="hybrid")
        self.assertTrue(result["degraded"])
        self.assertEqual(result["channel"], "lexical")
        self.assertIsNone(result["items"][0]["channels"]["semantic"])

    def test_named_embedding_contract_and_version_isolation(self):
        service = MemoryService(Database(), embedding=NamedTestEmbedding())
        service.append("alpha")
        self.assertEqual(service.reindex_embeddings()["written"], 1)
        result = service.search("alpha", mode="hybrid")
        self.assertFalse(result["degraded"])
        self.assertEqual(result["channel"], "hybrid")
        self.assertEqual(result["items"][0]["channels"]["semantic"], 1.0)

    def test_dimension_mismatch_never_writes_vectors(self):
        service = MemoryService(Database(), embedding=WrongDimensionEmbedding())
        item = service.append("alpha")
        self.assertFalse(item["embedding"]["available"])
        self.assertTrue(service.search("alpha", mode="hybrid")["degraded"])
        with service.db.connect() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM vectors").fetchone()[0], 0)
        with self.assertRaises(ValidationError):
            service.reindex_embeddings()

    def test_persian_language_limitation_is_explicit(self):
        service = MemoryService(Database(), embedding=NamedTestEmbedding())
        item = service.append("سلام دنیا")
        self.assertFalse(item["embedding"]["available"])
        result = service.search("سلام", mode="hybrid")
        self.assertTrue(result["degraded"])
        self.assertIn("Persian", result["degraded_reason"])
        self.assertEqual(result["items"][0]["memory_id"], item["memory_id"])
        self.assertIsNone(result["items"][0]["channels"]["semantic"])
        self.assertEqual(service.reindex_embeddings()["skipped"], [item["memory_id"]])

    def test_duckling_failure_falls_back(self):
        parser = DucklingParser("http://127.0.0.1:1", timeout=0.01)
        service = MemoryService(Database(), parser=parser)
        item = service.append("amount: 42", locale="en")
        self.assertEqual(item["extractions"][0]["value"], 42)
        self.assertFalse(service.status()["adapters"]["duckling"]["available"])

    def test_model_install_checksums_and_missing_artifacts(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            model = root / "model.onnx"
            tokenizer = root / "tokenizer.json"
            manifest = root / "manifest.json"
            model.write_bytes(b"test-model")
            tokenizer.write_bytes(b"{}")
            data = {
                "model_id": "test/model",
                "revision": "1",
                "dimension": 2,
                "languages": ["en"],
                "model_sha256": hashlib.sha256(model.read_bytes()).hexdigest(),
                "tokenizer_sha256": hashlib.sha256(tokenizer.read_bytes()).hexdigest(),
            }
            manifest.write_text(json.dumps(data))
            with self.assertRaises(ValidationError):
                install_model(model, tokenizer, root / "missing", root / "cache")
            installed = install_model(model, tokenizer, manifest, root / "cache")
            self.assertTrue(installed["installed"])
            adapter = ONNXEmbedding(root / "cache", "test/model", "1")
            self.assertIn("available", adapter.health())
            cached_tokenizer = root / "cache" / "test__model" / "1" / "tokenizer.json"
            cached_tokenizer.write_bytes(b"changed")
            self.assertFalse(adapter.health()["available"])
            self.assertEqual(adapter.health()["reason"], "checksum mismatch")
            model.write_bytes(b"corrupt")
            with self.assertRaises(ValidationError):
                install_model(model, tokenizer, manifest, root / "cache")
            self.assertFalse(
                ONNXEmbedding(root / "missing", "test/model", "1").health()["available"]
            )


if __name__ == "__main__":
    unittest.main()
