# Release checklist

## Mandatory

- [x] Core packaging has no runtime dependencies; optional extras are isolated.
- [x] Offline core tests pass without MCP/ONNX/UI/LLM packages.
- [x] MCP stdio initialize/list/call, schema rejection, spoofing, reader denial, malformed-frame recovery and cancellation pass with the official SDK.
- [x] RBAC, namespace isolation, revocation/expiry/rotation and audit atomicity tests pass.
- [x] CortexKG dry-run, idempotency, metadata preservation, malformed input and native round-trip tests pass.
- [x] Thread/process concurrency, rollback, backup/restore and restart tests pass.
- [x] 1k/10k/100k benchmark command and raw output are committed; machine/Python/SQLite/dataset hash recorded.
- [x] OpenSpec strict validation, Ruff formatting/lint, mypy and core dependency audit pass locally.
- [x] README and Persian README distinguish implemented, optional, experimental and blocked capabilities.

## Optional / explicitly blocked

- [ ] Exact MiniLM model artifact provisioned and benchmarked (English/Persian/mixed); no default semantic model claimed.
- [ ] Cactus/Needle offline quality/resource gate; not enabled.
- [ ] RecaMem isolated algorithm ablation; no runtime import.
- [ ] Real Duckling service and locale coverage evaluation; unavailable-service fallback is tested.
- [ ] Streamable HTTP threat model, auth, origin/host and remote security tests; not shipped.

## CI and platform evidence

CI is configured for core-only Python 3.11/3.12 on Linux, Windows and macOS, plus MCP/quality and optional ONNX jobs. Linux and Windows 3.11/3.12 passed in GitHub Actions; macOS jobs were queued without a runner at the last check. Local verification is reported separately from GitHub Actions status; do not claim a platform passed until its job completes.
