# Implementation Plan and Verification Tasks

Status legend: [ ] planned, [x] completed with evidence, [!] blocked. All tasks begin planned. Do not check a task until its acceptance evidence is recorded.

## Phase 0 — Repository baseline and OpenSpec governance

- [x] 0.1 Record the current fork baseline, upstream commit, existing modules, dependencies, tests, and current CI behavior.
- [x] 0.2 Initialize OpenSpec configuration and validate the change artifacts.
- [x] 0.3 Establish project principles: offline-first, core/optional dependency boundary, SQLite source of truth, server-enforced authorization, provenance, and evidence-based integrations.
- [x] 0.4 Add CI checks for formatting, static checks, unit tests, OpenSpec validation, and dependency-boundary checks.
- [x] 0.5 Create a decision log for accepted/rejected integration candidates.

**Exit gate:** OpenSpec validates; baseline inventory and dependency graph are documented; existing prototype behavior is not misrepresented as target functionality.

## Phase 1 — Core domain and SQLite storage

- [x] 1.1 Define versioned domain contracts for memory, observation, entity, relation, namespace, principal, grant, provenance, review state, and audit event.
- [x] 1.2 Implement SQLite schema migrations with foreign keys, WAL policy, busy timeout, and safe future-schema refusal.
- [x] 1.3 Implement repositories and application services; keep NetworkX, Neo4j, LLM, MCP SDK, and model packages out of core imports.
- [x] 1.4 Implement transactional append/read/list/update/archive/delete service methods with authorization hooks.
- [x] 1.5 Implement atomic audit writes and stable correlation IDs.
- [x] 1.6 Implement backup, restore, integrity check, schema migration, and crash-recovery tests.
- [x] 1.7 Add property tests for IDs, timestamps, metadata validation, relation endpoints, and serialization round trips.
- [x] 1.8 Add concurrency tests with threads and multiple processes; verify no lost writes, duplicate IDs, or audit gaps.
- [x] 1.9 Measure startup, RSS, database growth, and write/search latency at 1k/10k/100k records.

**Exit gate:** core-only install passes all storage and lifecycle tests with network blocked; no optional package imported on core startup.

## Phase 2 — Deterministic ingestion and lexical retrieval

- [x] 2.1 Define ingestion pipeline and parser/extractor protocols.
- [x] 2.2 Preserve raw input and provenance regardless of extraction success.
- [x] 2.3 Implement Unicode normalization, safe tokenization, exact lookup, aliases, and versioned deterministic rules.
- [x] 2.4 Implement language-scoped entity and relation patterns with source spans; do not claim broad NLP.
- [x] 2.5 Implement FTS5/BM25 capability detection and a tested lexical fallback.
- [x] 2.6 Implement filters for namespace, status, type, provenance, and time.
- [x] 2.7 Implement duplicate candidates and contradiction proposals without automatic trusted overwrite.
- [x] 2.8 Add fixed English, Persian, and mixed-language ingestion/retrieval fixtures; record unsupported patterns honestly.
- [x] 2.9 Test empty text, huge text, invalid Unicode, adversarial strings, and malformed metadata.

**Exit gate:** a model-free user can append, search, retrieve, and inspect provenance; all tests pass offline.

## Phase 3 — Optional semantic embeddings

- [x] 3.1 Define an embedding adapter contract with model ID/revision, dimensions, language coverage, normalization, checksum, and capability health.
- [!] 3.2 Evaluate exact pinned quantized all-MiniLM-L6-v2 ONNX artifacts; measure actual bytes rather than relying on marketing-size estimates. No production artifact was provisioned; explicitly blocked.
- [x] 3.3 Implement explicit model provisioning and checksum verification; never download at import or server startup.
- [x] 3.4 Implement CPU ONNX inference behind the optional extra and model cache.
- [x] 3.5 Add vector persistence/indexing with strict model-version isolation and safe rebuild behavior.
- [!] 3.6 Evaluate Persian and mixed-language alternatives; choose no multilingual default until retrieval quality and size are measured. No default selected; real model evaluation remains blocked.
- [!] 3.7 Implement transparent hybrid ranking and ablation against lexical-only BM25. RRF and lexical fallback are implemented; real semantic ablation is blocked without pinned artifacts.
- [x] 3.8 Test missing/corrupt weights, tokenizer mismatch, dimension mismatch, long/empty input, CPU-only inference, and reproducibility.
- [!] 3.9 Publish retrieval benchmark corpus, Recall@k, MRR/nDCG, latency, peak RSS, and artifact size. Lexical fixture and metrics are published; semantic artifact size/quality/latency/RSS remain blocked.

**Exit gate:** semantic search is demonstrably better on declared supported languages and remains fully optional; lexical-only mode still passes.

## Phase 4 — MCP server and multi-agent security

- [x] 4.1 Add MCP using the official Python SDK as an optional package extra.
- [x] 4.2 Implement stdio transport first; ensure stdout is reserved for protocol frames and logs go to stderr.
- [x] 4.3 Implement server-managed principals, credentials, namespace grants, role/permission policies, expiry, rotation, and revocation.
- [x] 4.4 Enforce authorization in application services and again at transport/tool boundaries where appropriate.
- [x] 4.5 Implement read/search/list/status/append/propose-relation/report-conflict tools.
- [x] 4.6 Implement owner/curator-only review, update, archive, delete, export, and agent administration tools.
- [x] 4.7 Derive actor identity from authenticated context; reject identity and role spoofing in tool arguments.
- [x] 4.8 Ensure every successful mutation and security-sensitive denial has an audit event.
- [x] 4.9 Add full RBAC matrix tests, namespace isolation tests, revoked-token tests, privilege-escalation tests, and multi-agent concurrency tests.
- [x] 4.10 Add MCP protocol conformance tests for initialize, tools/list, tools/call, errors, cancellation, and malformed frames.
- [!] 4.11 Add Streamable HTTP only after threat model, authorization, origin/host checks, and remote-access tests pass; keep loopback-only default. Intentionally deferred; stdio only.
- [x] 4.12 Publish example configurations for at least two agents with separate credentials and namespace scopes.

**Exit gate:** a reader cannot write; a writer can append but cannot update/delete; a revoked or cross-namespace principal cannot access protected data; protocol tests pass.

## Phase 5 — Optional parser and extraction adapters

- [x] 5.1 Implement built-in date/number/quantity parsers with locale-specific fixtures and no external runtime.
- [x] 5.2 Implement Duckling adapter behind an optional extra/service configuration; add timeout and unavailable-service fallback tests.
- [!] 5.3 Verify Cactus and Needle upstream APIs, license, platform support, model provisioning, and true offline execution before writing the adapter. Upstream README/license/provisioning inspected; offline runtime/platform evidence is unavailable and no adapter was written.
- [x] 5.4 Build a fixed extraction evaluation set with English, Persian, and mixed-language cases, including negatives and ambiguous examples.
- [!] 5.5 Compare rule-only, Duckling-assisted, Needle/Cactus-assisted, and optional LLM-assisted extraction using precision, recall, exact schema validity, latency, RSS, and installation size. Real optional services/runtimes were not provisioned.
- [x] 5.6 Accept Needle/Cactus only if it yields a measurable quality gain that justifies its runtime and artifact footprint; otherwise document a rejected/experimental decision.
- [x] 5.7 Ensure all adapter outputs remain proposals unless trusted policy explicitly promotes them.
- [x] 5.8 Add dependency-blocking tests proving core imports and tests work with every optional package absent.

**Exit gate:** optional adapters can be removed without breaking the core; no adapter is enabled by default without evidence.

## Phase 6 — RecaMem candidate extraction and proof

- [!] 6.1 Inventory candidate RecaMem modules, source tests, licenses, and transitive dependencies. README-level inventory exists; exact source/tests were not imported or claimed as evaluated.
- [!] 6.2 Evaluate two-channel recall as a design candidate: exact episodic evidence plus optional semantic prior. Mnemora implements an independent lexical/RRF design; RecaMem parity evidence is blocked.
- [x] 6.3 Evaluate provenance-aware lifecycle/retirement independently of neural memory.
- [!] 6.4 Evaluate bounded consolidation only if it operates over symbolic records and does not require Torch, RTU weights, or a model anchor. No consolidation candidate accepted.
- [!] 6.5 Extract one candidate at a time into a clean Mnemora module; do not add a runtime dependency on the RecaMem repository. No candidate accepted for extraction.
- [!] 6.6 Port source-behavior tests and add Mnemora-specific property, migration, and adversarial tests. Mnemora tests exist; no source behavior was ported.
- [!] 6.7 Run baseline/candidate/combined ablations on fixed datasets; report effect sizes and confidence intervals where sample size permits. No accepted candidate to ablate.
- [!] 6.8 Measure latency, RSS, startup, database growth, and operational complexity. Core measurements exist; candidate-specific measurements are blocked.
- [x] 6.9 Reject candidates that do not improve retrieval/lifecycle outcomes or violate lightweight/offline constraints.
- [x] 6.10 Document each accepted or rejected candidate and the evidence.

**Exit gate:** no RecaMem code is integrated merely for reuse. Every accepted algorithm has reproducible tests and measured value. RTU and full neural engine remain excluded from default core.

## Phase 7 — CortexKG migration, CLI, and management surface

- [x] 7.1 Implement read-only migration inspection and dry-run report for CortexKG graph JSON.
- [x] 7.2 Implement idempotent import with backup, batch ID, provenance, and loss report.
- [x] 7.3 Add fixtures from current CortexKG graph format and malformed/legacy variants.
- [x] 7.4 Implement CLI init, status, inspect, serve, import, export, backup, restore, and agent management.
- [x] 7.5 Make MCP/core startup the primary workflow; no API key or LLM configuration required.
- [x] 7.6 Refactor the existing Streamlit UI into an optional management client over application services; remove direct graph/file mutation.
- [x] 7.7 Keep LLM chat/extraction as an optional plugin, not the default application path.
- [x] 7.8 Add end-to-end migration and restart tests; verify source export remains unchanged.

**Exit gate:** existing user data can be migrated safely; CLI/MCP work without UI or LLM; UI uses the same service and authorization layer.

## Phase 8 — Release hardening and documentation

- [x] 8.1 Define minimal core install and optional extras in packaging metadata.
- [x] 8.2 Add CI matrix for core-only, MCP, ONNX, and optional-adapter contract tiers.
- [x] 8.3 Add offline network-denial tests and dependency-import boundary checks.
- [x] 8.4 Run full unit, integration, security, property, migration, concurrency, and stress suites.
- [x] 8.5 Run 1k/10k/100k benchmarks and publish reproducible raw results.
- [ ] 8.6 Test fresh installation on Linux, Windows, and macOS CPU-only environments. Linux and Windows 3.11/3.12 passed in GitHub Actions; macOS jobs were queued without a runner at the last check.
- [x] 8.7 Audit license and attribution for every adopted dependency, model artifact, and extracted algorithm. Direct dependency licenses recorded; no production model or RecaMem algorithm adopted.
- [x] 8.8 Update README and Persian README with verified features only; distinguish implemented, optional, experimental, and planned capabilities.
- [x] 8.9 Produce release checklist, migration guide, MCP agent setup guide, threat model, and troubleshooting documentation.

**Exit gate:** all mandatory release gates pass; optional failures are clearly reported; no unsupported capability claims remain.

## Cross-phase quality rules

- Every phase adds tests before or alongside implementation.
- Use temporary directories and isolated databases in tests; never touch user data.
- No test may silently substitute mocks for a real optional adapter.
- Mark unavailable model/service tests as skipped or blocked with a reason, not passed.
- Run static analysis, formatting, type checks, and dependency audits in CI.
- Record benchmark machine, Python/SQLite versions, dependency versions, model hashes, dataset hashes, and commands.
- No broad rewrite or sibling-project import without a small reviewed design and measurable benefit.

## Recorded implementation evidence

- Core contracts and SQLite: `mnemora/core/models.py`, `mnemora/storage/`, `mnemora/service.py`; `tests/test_core.py`, `tests/test_property.py`, `tests/test_concurrency.py`.
- Deterministic ingestion and lexical retrieval: `mnemora/ingest/parser.py`, `mnemora/retrieval/lexical.py`, `tests/fixtures/ingestion.json`, `tests/fixtures/retrieval.json`.
- MCP and security: `mnemora/mcp/server.py`, `mnemora/security/auth.py`, `tests/test_mcp.py`, `tests/test_security.py`; official SDK protocol `2025-11-25`, 19 tools, stdout framing and malformed-frame recovery tested.
- Optional adapters and limitations: `mnemora/adapters/`, `tests/test_optional.py`, `tests/test_onnx_real.py`, `docs/decisions.md`; tiny ONNX inference is a contract test, not MiniLM quality evidence.
- Migration and surfaces: `mnemora/migration.py`, `mnemora/cli.py`, `mnemora/ui.py`, `tests/test_migration.py`, `tests/test_cli.py`.
- Local commands: `python -m pytest -q`; `python -m unittest discover -s tests -q`; `ruff check mnemora tests scripts`; `ruff format --check mnemora tests scripts`; `mypy mnemora --ignore-missing-imports`; `python -m build`; `pip-audit -r requirements.txt`; `npx --yes @fission-ai/openspec@2.4.2 validate offline-agent-memory-platform --strict`.
- Benchmarks: `docs/benchmarks/README.md`, `docs/benchmarks/offline-core.json`, `docs/benchmarks/offline-core.csv`, `docs/benchmarks/retrieval-baseline.json`; 10k lexical p95 26.127 ms on the recorded reference machine, below the provisional 50 ms gate.
