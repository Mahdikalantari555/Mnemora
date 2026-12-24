# Implementation Plan and Verification Tasks

Status legend: [ ] planned, [x] completed with evidence, [!] blocked. All tasks begin planned. Do not check a task until its acceptance evidence is recorded.

## Phase 0 — Repository baseline and OpenSpec governance

- [ ] 0.1 Record the current fork baseline, upstream commit, existing modules, dependencies, tests, and current CI behavior.
- [ ] 0.2 Initialize OpenSpec configuration and validate the change artifacts.
- [ ] 0.3 Establish project principles: offline-first, core/optional dependency boundary, SQLite source of truth, server-enforced authorization, provenance, and evidence-based integrations.
- [ ] 0.4 Add CI checks for formatting, static checks, unit tests, OpenSpec validation, and dependency-boundary checks.
- [ ] 0.5 Create a decision log for accepted/rejected integration candidates.

**Exit gate:** OpenSpec validates; baseline inventory and dependency graph are documented; existing prototype behavior is not misrepresented as target functionality.

## Phase 1 — Core domain and SQLite storage

- [ ] 1.1 Define versioned domain contracts for memory, observation, entity, relation, namespace, principal, grant, provenance, review state, and audit event.
- [ ] 1.2 Implement SQLite schema migrations with foreign keys, WAL policy, busy timeout, and safe future-schema refusal.
- [ ] 1.3 Implement repositories and application services; keep NetworkX, Neo4j, LLM, MCP SDK, and model packages out of core imports.
- [ ] 1.4 Implement transactional append/read/list/update/archive/delete service methods with authorization hooks.
- [ ] 1.5 Implement atomic audit writes and stable correlation IDs.
- [ ] 1.6 Implement backup, restore, integrity check, schema migration, and crash-recovery tests.
- [ ] 1.7 Add property tests for IDs, timestamps, metadata validation, relation endpoints, and serialization round trips.
- [ ] 1.8 Add concurrency tests with threads and multiple processes; verify no lost writes, duplicate IDs, or audit gaps.
- [ ] 1.9 Measure startup, RSS, database growth, and write/search latency at 1k/10k/100k records.

**Exit gate:** core-only install passes all storage and lifecycle tests with network blocked; no optional package imported on core startup.

## Phase 2 — Deterministic ingestion and lexical retrieval

- [ ] 2.1 Define ingestion pipeline and parser/extractor protocols.
- [ ] 2.2 Preserve raw input and provenance regardless of extraction success.
- [ ] 2.3 Implement Unicode normalization, safe tokenization, exact lookup, aliases, and versioned deterministic rules.
- [ ] 2.4 Implement language-scoped entity and relation patterns with source spans; do not claim broad NLP.
- [ ] 2.5 Implement FTS5/BM25 capability detection and a tested lexical fallback.
- [ ] 2.6 Implement filters for namespace, status, type, provenance, and time.
- [ ] 2.7 Implement duplicate candidates and contradiction proposals without automatic trusted overwrite.
- [ ] 2.8 Add fixed English, Persian, and mixed-language ingestion/retrieval fixtures; record unsupported patterns honestly.
- [ ] 2.9 Test empty text, huge text, invalid Unicode, adversarial strings, and malformed metadata.

**Exit gate:** a model-free user can append, search, retrieve, and inspect provenance; all tests pass offline.

## Phase 3 — Optional semantic embeddings

- [ ] 3.1 Define an embedding adapter contract with model ID/revision, dimensions, language coverage, normalization, checksum, and capability health.
- [ ] 3.2 Evaluate exact pinned quantized all-MiniLM-L6-v2 ONNX artifacts; measure actual bytes rather than relying on marketing-size estimates.
- [ ] 3.3 Implement explicit model provisioning and checksum verification; never download at import or server startup.
- [ ] 3.4 Implement CPU ONNX inference behind the optional extra and model cache.
- [ ] 3.5 Add vector persistence/indexing with strict model-version isolation and safe rebuild behavior.
- [ ] 3.6 Evaluate Persian and mixed-language alternatives; choose no multilingual default until retrieval quality and size are measured.
- [ ] 3.7 Implement transparent hybrid ranking and ablation against lexical-only BM25.
- [ ] 3.8 Test missing/corrupt weights, tokenizer mismatch, dimension mismatch, long/empty input, CPU-only inference, and reproducibility.
- [ ] 3.9 Publish retrieval benchmark corpus, Recall@k, MRR/nDCG, latency, peak RSS, and artifact size.

**Exit gate:** semantic search is demonstrably better on declared supported languages and remains fully optional; lexical-only mode still passes.

## Phase 4 — MCP server and multi-agent security

- [ ] 4.1 Add MCP using the official Python SDK as an optional package extra.
- [ ] 4.2 Implement stdio transport first; ensure stdout is reserved for protocol frames and logs go to stderr.
- [ ] 4.3 Implement server-managed principals, credentials, namespace grants, role/permission policies, expiry, rotation, and revocation.
- [ ] 4.4 Enforce authorization in application services and again at transport/tool boundaries where appropriate.
- [ ] 4.5 Implement read/search/list/status/append/propose-relation/report-conflict tools.
- [ ] 4.6 Implement owner/curator-only review, update, archive, delete, export, and agent administration tools.
- [ ] 4.7 Derive actor identity from authenticated context; reject identity and role spoofing in tool arguments.
- [ ] 4.8 Ensure every successful mutation and security-sensitive denial has an audit event.
- [ ] 4.9 Add full RBAC matrix tests, namespace isolation tests, revoked-token tests, privilege-escalation tests, and multi-agent concurrency tests.
- [ ] 4.10 Add MCP protocol conformance tests for initialize, tools/list, tools/call, errors, cancellation, and malformed frames.
- [ ] 4.11 Add Streamable HTTP only after threat model, authorization, origin/host checks, and remote-access tests pass; keep loopback-only default.
- [ ] 4.12 Publish example configurations for at least two agents with separate credentials and namespace scopes.

**Exit gate:** a reader cannot write; a writer can append but cannot update/delete; a revoked or cross-namespace principal cannot access protected data; protocol tests pass.

## Phase 5 — Optional parser and extraction adapters

- [ ] 5.1 Implement built-in date/number/quantity parsers with locale-specific fixtures and no external runtime.
- [ ] 5.2 Implement Duckling adapter behind an optional extra/service configuration; add timeout and unavailable-service fallback tests.
- [ ] 5.3 Verify Cactus and Needle upstream APIs, license, platform support, model provisioning, and true offline execution before writing the adapter.
- [ ] 5.4 Build a fixed extraction evaluation set with English, Persian, and mixed-language cases, including negatives and ambiguous examples.
- [ ] 5.5 Compare rule-only, Duckling-assisted, Needle/Cactus-assisted, and optional LLM-assisted extraction using precision, recall, exact schema validity, latency, RSS, and installation size.
- [ ] 5.6 Accept Needle/Cactus only if it yields a measurable quality gain that justifies its runtime and artifact footprint; otherwise document a rejected/experimental decision.
- [ ] 5.7 Ensure all adapter outputs remain proposals unless trusted policy explicitly promotes them.
- [ ] 5.8 Add dependency-blocking tests proving core imports and tests work with every optional package absent.

**Exit gate:** optional adapters can be removed without breaking the core; no adapter is enabled by default without evidence.

## Phase 6 — RecaMem candidate extraction and proof

- [ ] 6.1 Inventory candidate RecaMem modules, source tests, licenses, and transitive dependencies.
- [ ] 6.2 Evaluate two-channel recall as a design candidate: exact episodic evidence plus optional semantic prior.
- [ ] 6.3 Evaluate provenance-aware lifecycle/retirement independently of neural memory.
- [ ] 6.4 Evaluate bounded consolidation only if it operates over symbolic records and does not require Torch, RTU weights, or a model anchor.
- [ ] 6.5 Extract one candidate at a time into a clean Mnemora module; do not add a runtime dependency on the RecaMem repository.
- [ ] 6.6 Port source-behavior tests and add Mnemora-specific property, migration, and adversarial tests.
- [ ] 6.7 Run baseline/candidate/combined ablations on fixed datasets; report effect sizes and confidence intervals where sample size permits.
- [ ] 6.8 Measure latency, RSS, startup, database growth, and operational complexity.
- [ ] 6.9 Reject candidates that do not improve retrieval/lifecycle outcomes or violate lightweight/offline constraints.
- [ ] 6.10 Document each accepted or rejected candidate and the evidence.

**Exit gate:** no RecaMem code is integrated merely for reuse. Every accepted algorithm has reproducible tests and measured value. RTU and full neural engine remain excluded from default core.

## Phase 7 — CortexKG migration, CLI, and management surface

- [ ] 7.1 Implement read-only migration inspection and dry-run report for CortexKG graph JSON.
- [ ] 7.2 Implement idempotent import with backup, batch ID, provenance, and loss report.
- [ ] 7.3 Add fixtures from current CortexKG graph format and malformed/legacy variants.
- [ ] 7.4 Implement CLI init, status, inspect, serve, import, export, backup, restore, and agent management.
- [ ] 7.5 Make MCP/core startup the primary workflow; no API key or LLM configuration required.
- [ ] 7.6 Refactor the existing Streamlit UI into an optional management client over application services; remove direct graph/file mutation.
- [ ] 7.7 Keep LLM chat/extraction as an optional plugin, not the default application path.
- [ ] 7.8 Add end-to-end migration and restart tests; verify source export remains unchanged.

**Exit gate:** existing user data can be migrated safely; CLI/MCP work without UI or LLM; UI uses the same service and authorization layer.

## Phase 8 — Release hardening and documentation

- [ ] 8.1 Define minimal core install and optional extras in packaging metadata.
- [ ] 8.2 Add CI matrix for core-only, MCP, ONNX, and optional-adapter contract tiers.
- [ ] 8.3 Add offline network-denial tests and dependency-import boundary checks.
- [ ] 8.4 Run full unit, integration, security, property, migration, concurrency, and stress suites.
- [ ] 8.5 Run 1k/10k/100k benchmarks and publish reproducible raw results.
- [ ] 8.6 Test fresh installation on Linux, Windows, and macOS CPU-only environments.
- [ ] 8.7 Audit license and attribution for every adopted dependency, model artifact, and extracted algorithm.
- [ ] 8.8 Update README and Persian README with verified features only; distinguish implemented, optional, experimental, and planned capabilities.
- [ ] 8.9 Produce release checklist, migration guide, MCP agent setup guide, threat model, and troubleshooting documentation.

**Exit gate:** all mandatory release gates pass; optional failures are clearly reported; no unsupported capability claims remain.

## Cross-phase quality rules

- Every phase adds tests before or alongside implementation.
- Use temporary directories and isolated databases in tests; never touch user data.
- No test may silently substitute mocks for a real optional adapter.
- Mark unavailable model/service tests as skipped or blocked with a reason, not passed.
- Run static analysis, formatting, type checks, and dependency audits in CI.
- Record benchmark machine, Python/SQLite versions, dependency versions, model hashes, dataset hashes, and commands.
- No broad rewrite or sibling-project import without a small reviewed design and measurable benefit.
