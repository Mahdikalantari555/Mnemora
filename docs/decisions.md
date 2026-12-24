# Integration decision log

Date: 2026-12-24. Optional integrations are evidence-gated; absence is not a failed core operation.

## Accepted: SQLite, deterministic rules and lexical-first retrieval

- Decision: canonical SQLite; FTS5/BM25 when available, deterministic fallback otherwise.
- Evidence: offline tests, concurrency/process tests, migration tests and 1k/10k/100k benchmark raw output in `docs/benchmarks/`. The 10k p95 gate passed locally at 26.127 ms; the 100k p95 was 220.809 ms and is reported without claiming a 100k target.
- No mandatory model, network, NetworkX, Neo4j, LangChain or MCP SDK in the core package.

## Accepted: official MCP SDK as an optional extra

- Decision: stdio only; actor derived from credential/session, not tool arguments.
- Evidence: official SDK initialize/list/call tests, spoofing and reader denial tests, stdout framing test. SDK is optional and lazy-loaded.
- HTTP is deferred: no unauthenticated listener and no remote security claims.

## Experimental: ONNX CPU adapter

- Decision: implement a strict adapter and explicit local provisioning; do not bundle or silently download weights.
- Contract: model ID, revision, dimension, languages, model/tokenizer SHA-256, normalization and max length; vectors isolated by model/revision/checksum.
- Evidence: real CPU inference test uses a tiny generated ONNX model and tokenizer; it verifies reproducibility, empty/long input and dimension. This is a contract test, not MiniLM quality evidence.
- Blocked: exact pinned quantized all-MiniLM-L6-v2 artifact, measured artifact size, English/Persian/mixed quality, latency/RSS and multilingual default selection. No default model is activated.

## Optional: Duckling HTTP adapter

- Decision: explicit URL/timeout; only configured supported locales; built-in fallback on timeout/malformed/unavailable service.
- Evidence: unavailable-service fallback test and locale gating. No Persian support is claimed.
- Upstream: [facebook/duckling](https://github.com/facebook/duckling) documents a Haskell HTTP service and BSD license. The service is external and separately provisioned.

## Optional: LLM extraction

- Decision: explicitly configured OpenAI-compatible endpoint only; structured output remains proposals and never overwrites accepted memory.
- No provider SDK is mandatory; HTTP is opt-in and disabled by default. No provider/quality benchmark is claimed.

## Rejected for default: Cactus / Needle

- Upstream: [cactus-compute/cactus](https://github.com/cactus-compute/cactus), [cactus-compute/needle](https://github.com/cactus-compute/needle) (redirected project), Apache-2.0.
- Upstream README states Python 3.9+, `pip install -U cactus-compute`, and that the package downloads/caches engine and requested weights on first use; anonymous usage telemetry can be disabled with `CACTUS_TELEMETRY=0`.
- Decision: do not add a runtime dependency or enable an adapter by default. Offline provisioning, platform matrix, structured extraction quality, latency/RSS and artifact size have not been independently measured. Deterministic ingestion remains available.

## Rejected for default: full RecaMem / RTU

- Upstream: [Mahdikalantari555/recamem](https://github.com/Mahdikalantari555/recamem), MIT.
- Upstream README identifies mandatory Torch/NumPy/safetensors/psutil, optional ONNX anchor/GGUF, and RTU/training components. It reports real-model/grounding tiers blocked without weights/checkpoints and no advantage in its Vela PoC.
- Decision: no wholesale import and no RTU/neural stack. Two-channel recall is represented independently as lexical plus optional semantic RRF; provenance-preserving lifecycle and bounded symbolic proposals are implemented without RecaMem runtime dependencies. No RecaMem algorithm is claimed as ported or benchmark-proven.

## Deferred: NetworkX / Neo4j

- NetworkX is an optional read-only projection adapter (`.[graph]`); it is not canonical storage.
- Neo4j remains a legacy optional dependency only; no core operation requires it.

## Licenses

- Mnemora inherited MIT license: `LICENSE`.
- Direct optional packages: MCP Python SDK MIT; ONNX Runtime MIT; tokenizers Apache-2.0; NumPy BSD-3-Clause; Streamlit Apache-2.0; NetworkX BSD-3-Clause. Development tools: ONNX Apache-2.0; pytest, Ruff, mypy, build and setuptools MIT; Hypothesis MPL-2.0; pip-audit Apache-2.0.
- Legacy extras remain separately licensed and are not imported by the core. No production model artifact or RecaMem algorithm is bundled; exact model licenses must be checked before provisioning.
