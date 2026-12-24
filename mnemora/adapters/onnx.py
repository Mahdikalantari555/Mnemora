"""Optional CPU ONNX embeddings. No model is fetched or imported implicitly."""

import hashlib
import importlib.util
import json
import math
import os
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from mnemora.core.errors import ValidationError
from mnemora.core.validation import identifier, safe_path


class EmbeddingAdapter(Protocol):
    def health(self) -> dict: ...
    def embed(self, texts: list[str]) -> list[list[float]]: ...


@dataclass(frozen=True)
class ModelManifest:
    model_id: str
    revision: str
    dimension: int
    languages: list[str]
    model_sha256: str
    tokenizer_sha256: str
    normalize: bool = True
    max_length: int = 256

    @classmethod
    def from_dict(cls, data):
        if not isinstance(data, dict):
            raise ValidationError("model manifest must be an object")
        required = [
            "model_id",
            "revision",
            "dimension",
            "languages",
            "model_sha256",
            "tokenizer_sha256",
        ]
        if any(key not in data for key in required):
            raise ValidationError("model manifest is missing required fields")
        if not isinstance(data["model_id"], str) or not isinstance(data["revision"], str):
            raise ValidationError("model ID and revision must be strings")
        if (
            isinstance(data["dimension"], bool)
            or not isinstance(data["dimension"], int)
            or data["dimension"] <= 0
        ):
            raise ValidationError("model dimension must be positive")
        if not isinstance(data["languages"], list) or not all(
            isinstance(x, str) for x in data["languages"]
        ):
            raise ValidationError("model languages must be a list")
        for key in ("model_sha256", "tokenizer_sha256"):
            if (
                not isinstance(data[key], str)
                or len(data[key]) != 64
                or any(c not in "0123456789abcdef" for c in data[key])
            ):
                raise ValidationError(f"{key} must be lowercase SHA-256")
        return cls(
            data["model_id"],
            data["revision"],
            data["dimension"],
            data["languages"],
            data["model_sha256"],
            data["tokenizer_sha256"],
            data.get("normalize", True),
            data.get("max_length", 256),
        )

    def to_dict(self):
        return {
            "model_id": self.model_id,
            "revision": self.revision,
            "dimension": self.dimension,
            "languages": self.languages,
            "model_sha256": self.model_sha256,
            "tokenizer_sha256": self.tokenizer_sha256,
            "normalize": self.normalize,
            "max_length": self.max_length,
        }


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def install_model(model_path, tokenizer_path, manifest_path, cache_dir) -> dict:
    model = safe_path(model_path)
    tokenizer = safe_path(tokenizer_path)
    manifest_file = safe_path(manifest_path)
    try:
        manifest = ModelManifest.from_dict(json.loads(manifest_file.read_text(encoding="utf-8")))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValidationError("cannot read model manifest") from exc
    if not model.is_file() or not tokenizer.is_file():
        raise ValidationError("model and tokenizer files must exist")
    if sha256(model) != manifest.model_sha256 or sha256(tokenizer) != manifest.tokenizer_sha256:
        raise ValidationError("model or tokenizer checksum mismatch")
    cache = safe_path(cache_dir)
    model_component = identifier(manifest.model_id.replace("/", "__"), "model ID")
    revision_component = identifier(manifest.revision, "model revision")
    target = cache / model_component / revision_component
    target.mkdir(parents=True, exist_ok=True)
    for source, name in ((model, "model.onnx"), (tokenizer, "tokenizer.json")):
        destination = target / name
        temp = target / (name + ".tmp")
        shutil.copyfile(source, temp)
        os.replace(temp, destination)
    (target / "manifest.json").write_text(
        json.dumps(manifest.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return {"installed": True, "path": str(target), **manifest.to_dict()}


class ONNXEmbedding:
    def __init__(self, cache_dir: str | Path, model_id: str, revision: str):
        model_component = identifier(model_id.replace("/", "__"), "model ID")
        revision_component = identifier(revision, "model revision")
        self.cache = safe_path(cache_dir) / model_component / revision_component
        self._manifest: ModelManifest | None = None
        self._session = None
        self._tokenizer = None
        self._reason = None
        self._signature = None
        try:
            self._manifest = ModelManifest.from_dict(
                json.loads((self.cache / "manifest.json").read_text(encoding="utf-8"))
            )
            if (
                sha256(self.cache / "model.onnx") != self._manifest.model_sha256
                or sha256(self.cache / "tokenizer.json") != self._manifest.tokenizer_sha256
            ):
                self._reason = "checksum mismatch"
            else:
                self._signature = self._artifact_signature()
        except (OSError, json.JSONDecodeError, ValidationError):
            self._reason = "missing or invalid model manifest/artifacts"
        self._expected = {"model_id": model_id, "revision": revision}

    def _artifact_signature(self):
        return tuple(
            (path.stat().st_size, path.stat().st_mtime_ns)
            for path in (self.cache / "model.onnx", self.cache / "tokenizer.json")
        )

    def health(self) -> dict:
        if self._manifest and self._signature is not None:
            try:
                if self._artifact_signature() != self._signature:
                    if (
                        sha256(self.cache / "model.onnx") != self._manifest.model_sha256
                        or sha256(self.cache / "tokenizer.json") != self._manifest.tokenizer_sha256
                    ):
                        self._reason = "checksum mismatch"
                    else:
                        self._signature = self._artifact_signature()
            except OSError:
                self._reason = "missing model artifact"
        if self._reason or self._manifest is None:
            return {
                "available": False,
                "reason": self._reason or "missing model manifest",
                **self._expected,
                "dimension": None,
                "checksum": None,
                "languages": [],
            }
        if (
            importlib.util.find_spec("onnxruntime") is None
            or importlib.util.find_spec("tokenizers") is None
        ):
            return {
                "available": False,
                "reason": "install mnemora[onnx]",
                **self._expected,
                "dimension": self._manifest.dimension,
                "checksum": self._manifest.model_sha256,
                "languages": self._manifest.languages,
            }
        return {
            "available": True,
            "reason": None,
            "model_id": self._manifest.model_id,
            "revision": self._manifest.revision,
            "dimension": self._manifest.dimension,
            "checksum": self._manifest.model_sha256,
            "languages": self._manifest.languages,
            "normalize": self._manifest.normalize,
        }

    def _load(self):
        if self._session is not None:
            return
        if self._manifest is None:
            raise RuntimeError("missing model manifest")
        try:
            import numpy as np
            import onnxruntime as ort
            from tokenizers import Tokenizer
        except ImportError as exc:
            self._reason = "install mnemora[onnx]"
            raise RuntimeError(self._reason) from exc
        self._np = np
        self._session = ort.InferenceSession(
            str(self.cache / "model.onnx"), providers=["CPUExecutionProvider"]
        )
        self._tokenizer = Tokenizer.from_file(str(self.cache / "tokenizer.json"))
        self._tokenizer.enable_truncation(max_length=self._manifest.max_length)
        self._tokenizer.enable_padding(
            pad_id=0, pad_token="[PAD]", length=self._manifest.max_length
        )

    def embed(self, texts: list[str]) -> list[list[float]]:
        if self._reason:
            raise RuntimeError(self._reason)
        manifest = self._manifest
        if manifest is None:
            raise RuntimeError("missing model manifest")
        self._load()
        if not texts:
            return []
        if self._tokenizer is None or self._session is None:
            raise RuntimeError("model runtime not initialized")
        encodings = self._tokenizer.encode_batch(texts)
        inputs = {
            "input_ids": self._np.array([e.ids for e in encodings], dtype="int64"),
            "attention_mask": self._np.array([e.attention_mask for e in encodings], dtype="int64"),
        }
        input_names = {i.name for i in self._session.get_inputs()}
        if "token_type_ids" in input_names:
            inputs["token_type_ids"] = self._np.array(
                [e.type_ids for e in encodings], dtype="int64"
            )
        output = self._session.run(None, inputs)[0]
        if len(output.shape) == 3:
            mask = inputs["attention_mask"][:, :, None]
            output = (output * mask).sum(axis=1) / mask.sum(axis=1).clip(min=1)
        if len(output.shape) != 2 or output.shape[1] != manifest.dimension:
            raise RuntimeError("embedding dimension mismatch")
        vectors = []
        for row in output:
            value = [float(x) for x in row]
            if not all(math.isfinite(x) for x in value):
                raise RuntimeError("embedding contains non-finite values")
            if manifest.normalize:
                norm = math.sqrt(sum(x * x for x in value))
                value = [x / norm for x in value] if norm else value
            vectors.append(value)
        return vectors
