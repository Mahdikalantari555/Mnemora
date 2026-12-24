# Design: Offline-First Multi-Agent Memory Platform

## 1. Architectural decision

Mnemora is a memory service, not an LLM application. Its core owns durable memory, provenance, indexing, lifecycle, authorization, and retrieval. Agents own language generation and higher-order reasoning.

The primary dependency direction is:

Agent / MCP Client -> MCP Adapter -> Application Services -> Memory Core -> SQLite

Optional adapters plug into application services through narrow protocols:

- Parser adapter: deterministic built-ins, optional Duckling.
- Embedding adapter: lexical-only by default, optional ONNX MiniLM or a validated multilingual model.
- Extraction adapter: rule engine by default, optional Needle/Cactus, optional external LLM.
- Graph projection: SQLite relation queries by default, optional NetworkX visualization/export.
- External graph database: deferred; Neo4j is not a core persistence dependency.

No optional adapter may be imported eagerly by the core package.

## 2. Package and runtime boundaries

Proposed package layout:

- mnemora/core: domain models, validation, identifiers, clocks, errors, service protocols.
- mnemora/storage: SQLite schema, migrations, repositories, backup/restore.
- mnemora/ingest: raw observation intake, deterministic rules, parser interfaces.
- mnemora/retrieval: lexical ranking, optional vector index, hybrid fusion.
- mnemora/lifecycle: review state, deduplication proposals, contradiction reporting, retention/consolidation policies.
- mnemora/security: identities, credentials, permissions, namespace policy, audit.
- mnemora/mcp: official MCP SDK adapter and tool schemas.
- mnemora/adapters: optional duckling, onnx, cactus/needle, llm, networkx.
- mnemora/cli: init, serve, status, inspect, import/export, model install, agent management.
- tests: core, integration, security, migration, optional, stress, benchmarks.

The exact module split may change during implementation, but dependency direction and optionality are architectural invariants.

### Dependency tiers

Core:
- Supported Python runtime.
- Python standard library.
- SQLite supplied by Python.
- No mandatory torch, transformers, onnxruntime, langchain, networkx, neo4j, MCP SDK, or model weights.

Optional extras:
- mcp: official MCP Python SDK.
- onnx: ONNX Runtime and minimal tokenizer/runtime dependencies required by the selected model.
- duckling: client adapter; Duckling service/binary is external and separately provisioned.
- cactus: Cactus/Needle runtime, only after compatibility verification.
- llm: provider-specific SDKs, explicitly enabled.
- ui: optional local management interface.
- dev: test, lint, typing, property-test and benchmark tools.

The MCP server is a primary product surface, but packaging it as an extra keeps the direct Python core lean. The CLI must explain how to install the MCP extra.

## 3. Canonical data model

SQLite is the source of truth. Do not use a NetworkX object or an exported JSON file as the canonical mutable database.

Core records:

### Memory item

- memory_id: stable UUID/ULID.
- namespace_id: isolation boundary.
- kind: observation, fact, entity, relation, preference, event, or note.
- content: original human-readable text or canonical value.
- normalized_content: optional deterministic normalized form.
- status: pending, accepted, rejected, superseded, or archived.
- confidence: nullable calibrated/heuristic score; never imply probability unless calibrated.
- source_type and source_ref: source provenance.
- actor_id: authenticated writer identity.
- created_at and updated_at: UTC timestamps.
- valid_time: optional real-world time represented by the memory.
- metadata: schema-validated JSON.
- dedupe_key: optional deterministic idempotency key.

### Entities and relations

Entities have stable IDs, labels, types, aliases, and provenance. Relations are directed, typed, timestamped records linking existing entity IDs. Relation creation must not create dangling references. A relation inferred by a low-trust parser remains pending until policy or owner review permits promotion.

### Provenance

Every accepted or pending memory must retain origin: agent, user, import, parser, or optional model adapter; source conversation/document reference when available; parser/adapter version; and ingestion timestamp. Do not overwrite original text during normalization.

### Audit events

Audit rows are append-only for ordinary agents. Each row records actor, credential identity, namespace, operation, target, timestamp, request/correlation ID, result, and a privacy-safe summary. Secrets and full sensitive payloads must not be copied into logs.

### Agent and namespace

An agent identity is a server-managed principal, not a caller-supplied free-text field. Credentials map to principals and scopes. A principal has explicit namespace grants and permission sets. Default namespace isolation is deny-by-default.

## 4. Storage design

SQLite is selected for zero-service local deployment, transactions, portability, and low operational burden.

- Enable foreign keys and a bounded busy timeout.
- Use WAL for concurrent readers and serialized writers where supported.
- Use explicit transactions for multi-record graph writes and permission/audit updates.
- Version every schema migration and refuse unknown future schema versions safely.
- Keep FTS5 as an optional detected capability; when absent, use a tested deterministic lexical fallback rather than failing startup.
- Store vector payloads in a separately managed table keyed by memory ID and embedding model/version. Never mix vectors from different model revisions.
- Maintain indexes for namespace, status, timestamps, entity IDs, relation endpoints, and idempotency keys.
- Provide consistent backup using SQLite backup API or equivalent safe snapshot semantics.
- Do not use arbitrary pickle for persisted data.

NetworkX is a read-only projection adapter for visualization/algorithms if useful. It must not be a second source of truth. Neo4j remains deferred until a demonstrated scale or query need justifies operational complexity.

## 5. Ingestion without LLM

Ingestion always preserves the original input, even when no structure can be extracted.

Pipeline:
1. Validate payload size, encoding, namespace, and idempotency key.
2. Attach authenticated actor and source provenance.
3. Normalize Unicode and whitespace without destroying original content.
4. Apply deterministic parsing and known relation rules.
5. Extract supported temporal/quantity dimensions through built-ins; optionally delegate to Duckling.
6. Resolve exact aliases and deterministic duplicate candidates.
7. Store raw observation and any high-confidence deterministic structures transactionally.
8. Store uncertain extraction as a proposal/pending item; never invent facts.
9. Return IDs, extraction method, confidence semantics, and unresolved fields.

Rule engine output must include rule ID/version and spans or evidence supporting each extracted field. Rules must be language-scoped and tested. An unsupported sentence is still stored as an observation and can be retrieved lexically.

Duckling is a structured dimension parser, not a general-purpose semantic parser. It is optional and its result is accepted only for dimensions and locales covered by tests. A built-in parser should cover simple ISO dates, numeric values, and explicit patterns without requiring a service.

## 6. Retrieval design

Retrieval must be useful with no embeddings.

Baseline:
- Namespace-filtered exact ID and alias lookup.
- SQLite FTS5/BM25 when available.
- Deterministic token/phrase fallback if FTS5 is unavailable.
- Filters for status, type, provenance, time range, and source.
- Stable tie-breaking and explainable result metadata.

Optional semantic retrieval:
- An embedding protocol with model ID, revision, dimension, normalization, language coverage, and checksum.
- ONNX Runtime CPU provider as the initial optional implementation.
- Evaluate quantized all-MiniLM-L6-v2 as an English baseline. The expected artifact size must be measured from the exact pinned artifact; do not advertise a fixed 20 MB size without evidence.
- Model/tokenizer files are installed by an explicit command. Runtime must never auto-download.
- A multilingual model may be selected only after English, Persian, and mixed-language retrieval evaluations.
- Missing, corrupt, or mismatched model artifacts disable semantic retrieval with an explicit status; lexical search continues.

Hybrid ranking should be transparent and ablatable. Start with reciprocal-rank fusion or a small deterministic weighted combination of lexical score, semantic score, recency, status, and access signals. Do not train a learned ranker until labelled feedback data exists and held-out evaluation proves improvement. Never report uncalibrated scores as probabilities.

## 7. Lifecycle and consolidation

Initial lifecycle should be conservative and explainable:

- New agent writes enter pending/unreviewed unless the namespace policy explicitly allows trusted ingestion.
- Repeated observations can increase mention counts and create duplicate candidates, but must not silently overwrite content.
- Contradictions create linked competing claims with provenance and time; they are not resolved by last-write-wins.
- Owner or trusted policy may accept, reject, supersede, or archive records.
- Retrieval can down-rank rejected/archived records by default while retaining audit/history.
- Consolidation can group repeated observations into a summary only when source references remain recoverable and a reversible link to the original records is preserved.
- Forgetting must be policy-driven, bounded, auditable, and reversible where feasible. Physical deletion is owner-only and separate from logical retirement.

No background worker is required for MVP. Deterministic consolidation may run on explicit request or bounded maintenance command.

## 8. MCP and access control

Use the official MCP SDK and conform to its supported protocol/transport version. Start with stdio for local agents. Add Streamable HTTP only with a documented authentication model and security tests.

Server-side authorization is mandatory for every tool call. Do not trust agent_id, role, owner flags, namespace access, or permission names supplied in tool arguments.

Roles and permissions:
- reader: search/read/list/status within granted namespaces.
- writer: reader plus append observations and submit relation/conflict proposals.
- curator: explicitly granted review/promote/supersede permissions; not automatically assigned.
- owner: manage agents, grants, namespace settings, update, logical delete, export, and physical deletion.
- default new agent role: reader; a separately granted writer role enables append.
- default policy for an ordinary agent: read + append only if explicitly granted; no update/delete/admin.

The user-requested default template may create a writer with read+append, but credentials must be provisioned by the owner. Never grant every connected agent append by implicit default.

MCP tool design:
- memory_search
- memory_read
- memory_append
- memory_propose_relation
- memory_report_conflict
- memory_list_recent
- memory_get_status
- memory_get_audit (curator/owner only, filtered)
- memory_review (curator/owner only)
- memory_update (owner only by default)
- memory_archive (owner/curator policy)
- memory_delete (owner only)
- agent_list / agent_create / agent_revoke / grant_set (owner only)

The server derives actor identity from authenticated transport/session context. Tool arguments cannot override the actor. Every mutation is transactional with its audit event. Authorization failure must happen before any storage mutation. Return least-privilege errors that do not leak whether inaccessible records exist.

STDIO security: local process access is equivalent to local OS-user access unless a credential is explicitly configured. Support per-client credentials via environment/config with restrictive file permissions; document the trust boundary honestly. HTTP security: use the protocol-supported authorization mechanism and validated bearer/OAuth credentials; never ship an unauthenticated network listener by default. Bind local-only by default.

## 9. Optional intelligence adapters

### MiniLM ONNX

Optional semantic index only. It must not be used for extraction, identity, authorization, or truth validation. Pin artifacts and verify SHA-256. Test CPU-only execution, empty/long text, tokenizer/model compatibility, vector dimension, deterministic output tolerance, corruption, and missing model behavior. Keep the model cache outside the repository.

### Cactus / Needle

Optional extraction adapter. Before acceptance, verify upstream API/version, offline model provisioning, structured output contract, platform support, cold-start and warm latency, peak RSS, artifact size, and quality. Use fixed English, Persian, and mixed-language fixtures with entity/relation precision, recall, and exact JSON validity. Compare against deterministic baseline. Reject if quality does not justify runtime and maintenance cost.

### Duckling

Optional process/client adapter. Test timeouts, malformed responses, service unavailable, locale handling, and offline behavior. A missing Duckling service must not prevent startup or basic ingestion.

### LLM

Optional adapter for ambiguous or complex extraction only. Disabled by default. It may create proposals, never directly overwrite accepted facts or change access control. Explicit user/owner policy is required before network calls. Record model/provider/version and source evidence.

## 10. RecaMem integration gate

Do not vendor or import RecaMem wholesale.

Candidate evaluation sequence:
1. Identify the exact source module, tests, license, dependency closure, and documented behavior.
2. Extract a minimal algorithm into a separate Mnemora adapter/module with no runtime import from RecaMem.
3. Port or write reference tests for algorithmic semantics.
4. Add property tests for bounded state, determinism, schema migration, and malformed inputs.
5. Compare against the Mnemora baseline on fixed synthetic and real labelled memory workloads.
6. Run ablations: baseline only, candidate only, combined.
7. Measure latency, peak RSS, database growth, startup time, and dependency impact.
8. Accept only if the candidate produces a statistically and operationally meaningful improvement without violating offline/lightweight constraints.

Initial candidates worth investigating:
- two-channel recall as a retrieval design (episodic exact evidence plus optional semantic prior);
- provenance-preserving lifecycle and retirement concepts;
- bounded consolidation/replay policies only if they work over symbolic records without Torch or trained weights.

Explicitly excluded from default Mnemora:
- RTU neural language-model stack and checkpoints;
- full DroidEngine / full RecaMem package dependency;
- mandatory Torch, safetensors, ONNX anchor, or GGUF generation;
- learned plasticity requiring model weights or training;
- any RecaMem feature whose claimed benefit has not been independently reproduced.

## 11. Security threat model

Threats:
- unauthorized read across namespaces;
- unauthorized update/delete or privilege escalation;
- spoofed agent identity in tool arguments;
- malicious or prompt-injection content stored as memory;
- untrusted memory poisoning through repeated append;
- path traversal or arbitrary file access during import/export;
- oversized payloads and resource exhaustion;
- concurrent-write races and audit gaps;
- credential leakage through logs, exceptions, config export, or UI.

Mitigations:
- deny-by-default authorization and namespace scoping;
- server-derived principal identity;
- bounded input size, strict schema validation, safe JSON serialization;
- append-only provenance and audit;
- pending/review state for untrusted writes;
- import path confinement and dry-run validation;
- transactionally coupled mutation/audit;
- rate limits and bounded query sizes;
- constant-shape authorization errors where practical;
- secret redaction and restrictive credential storage;
- fuzz/property and adversarial tests.

MCP tools are capabilities, not trusted instructions. Stored content is data and must never be interpreted as executable policy.

## 12. Migration strategy

Provide an importer for CortexKG node-link JSON and the existing graph_memory.json shape.

- Parse in a read-only/dry-run phase first.
- Validate schema, duplicate IDs, node/edge references, unsupported metadata, and file size.
- Preserve node IDs, labels, entity types, status, edge labels, created_at, updated_at, mention_count, and unknown/legacy values.
- Preserve missing timestamps as unknown; never fabricate dates.
- Map legacy nodes/edges into the normalized schema with source_type=legacy_cortexkg and import provenance.
- Use an import batch ID and idempotency key to prevent duplicate imports.
- Create a backup before applying.
- Produce a report of imported, skipped, transformed, and rejected records.
- Keep the original file untouched.
- Test round-trip export/import and representative malformed/old fixtures.

## 13. Observability and operations

Expose health/status for core storage, schema version, FTS capability, optional adapter availability, model artifact identity, MCP transport, and pending migration state.

Use structured logs with correlation IDs. Do not log full memory payloads by default. Provide database backup, restore, integrity check, export, and safe shutdown commands.

The UI is an optional management surface for graph exploration, memory review, agent permissions, audit, and health. It must call the same application services as MCP and CLI. It must not contain a separate memory implementation or require an LLM.

## 14. Test and release strategy

Test tiers:
- core offline: no network, no weights, no optional dependencies.
- parser/ingestion: deterministic fixtures and malformed input.
- retrieval: lexical correctness, ranking determinism, model adapter contract.
- MCP protocol: initialize/list/call, schemas, errors, cancellation, transport framing.
- security: full permission matrix, namespace isolation, spoofing, privilege escalation, injection, audit completeness.
- storage: migrations, rollback, corruption, backups, concurrent access, process restart.
- optional: ONNX, Duckling, Cactus/Needle, LLM, each isolated and skippable with explicit blocked status.
- integration: multiple agents against one store; restart and recover; export/import.
- benchmarks: 1k/10k/100k memories, cold/warm latency, RSS, DB size, write throughput.

Release gate:
- all core offline tests pass;
- security and migration suites pass;
- no unapproved network access on the default path;
- no optional dependency imported on core startup;
- benchmarks and environment are published;
- every skipped optional test is reported as skipped/blocked, never as passed;
- no integration is accepted solely because it imports or runs a demo.

## 15. Sequencing and decisions still open

Phase order is in tasks.md. The following are intentionally evidence-gated:
- whether MiniLM is the default optional embedding or only an English profile;
- whether a multilingual ONNX model offers enough Persian benefit for its size;
- whether Cactus/Needle is useful enough to ship as an adapter;
- whether Duckling's service overhead is justified for the required locales;
- which RecaMem algorithm, if any, survives extraction and ablation;
- whether HTTP MCP transport is included in the first stable release.

The default release remains lexical-first, SQLite-backed, offline, and model-independent regardless of these decisions.
