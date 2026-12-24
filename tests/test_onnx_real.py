import hashlib
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

from mnemora.adapters.onnx import ONNXEmbedding, install_model

AVAILABLE = all(
    importlib.util.find_spec(name) for name in ("onnx", "onnxruntime", "tokenizers", "numpy")
)


@unittest.skipUnless(AVAILABLE, "optional ONNX runtime/tokenizer/model-builder not installed")
class RealONNXTests(unittest.TestCase):
    def test_cpu_inference_empty_long_and_reproducible(self):
        import numpy as np
        import onnx
        from onnx import TensorProto, helper, numpy_helper
        from tokenizers import Tokenizer
        from tokenizers.models import WordLevel
        from tokenizers.pre_tokenizers import Whitespace

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            model = root / "model.onnx"
            tokenizer_path = root / "tokenizer.json"
            manifest = root / "manifest.json"
            weights = numpy_helper.from_array(
                np.array([[0.0, 0.0], [0.1, 0.2], [1.0, 0.0], [0.0, 1.0]], dtype=np.float32),
                name="weights",
            )
            graph = helper.make_graph(
                [
                    helper.make_node("Gather", ["weights", "input_ids"], ["gathered"], axis=0),
                    helper.make_node("ReduceMean", ["gathered"], ["embedding"], axes=[1]),
                ],
                "tiny",
                [
                    helper.make_tensor_value_info("input_ids", TensorProto.INT64, [None, None]),
                    helper.make_tensor_value_info(
                        "attention_mask", TensorProto.INT64, [None, None]
                    ),
                ],
                [helper.make_tensor_value_info("embedding", TensorProto.FLOAT, [None, 2])],
                [weights],
            )
            model_proto = helper.make_model(
                graph, opset_imports=[helper.make_opsetid("", 13)], ir_version=8
            )
            onnx.save(model_proto, model)
            tokenizer = Tokenizer(
                WordLevel({"[PAD]": 0, "[UNK]": 1, "alpha": 2, "beta": 3}, unk_token="[UNK]")
            )
            tokenizer.pre_tokenizer = Whitespace()
            tokenizer.save(str(tokenizer_path))
            data = {
                "model_id": "test/tiny",
                "revision": "1",
                "dimension": 2,
                "languages": ["en"],
                "model_sha256": hashlib.sha256(model.read_bytes()).hexdigest(),
                "tokenizer_sha256": hashlib.sha256(tokenizer_path.read_bytes()).hexdigest(),
                "max_length": 8,
            }
            manifest.write_text(json.dumps(data))
            install_model(model, tokenizer_path, manifest, root / "cache")
            adapter = ONNXEmbedding(root / "cache", "test/tiny", "1")
            self.assertTrue(adapter.health()["available"])
            first = adapter.embed(["alpha", "", "alpha " * 100])
            second = adapter.embed(["alpha", "", "alpha " * 100])
            self.assertEqual(first, second)
            self.assertTrue(all(len(v) == 2 for v in first))
            self.assertTrue(all(all(isinstance(x, float) for x in v) for v in first))
            data["dimension"] = 3
            manifest.write_text(json.dumps(data))
            install_model(model, tokenizer_path, manifest, root / "cache")
            incompatible = ONNXEmbedding(root / "cache", "test/tiny", "1")
            with self.assertRaisesRegex(RuntimeError, "dimension mismatch"):
                incompatible.embed(["alpha"])


if __name__ == "__main__":
    unittest.main()
