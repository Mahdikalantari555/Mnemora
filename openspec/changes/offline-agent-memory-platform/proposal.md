# Proposal: Offline-First Multi-Agent Memory Platform

## Summary

Transform the current CortexKG-derived Mnemora prototype into a lightweight, local-first memory service that any agent can use through MCP or a direct Python API. The system must remain useful when no LLM, embedding model, external database, or network connection is available.

Mnemora will provide persistent episodic and semantic records, an optional knowledge graph, deterministic ingestion and retrieval, optional local semantic embeddings, controlled multi-agent access, provenance, review workflows, and reliable import/export.

## Problem

The current repository is a Streamlit application whose knowledge extraction path calls a configured LLM through LangChain. Its graph is held in NetworkX and persisted as JSON. This is useful as a prototype and UI reference, but it does not yet satisfy the intended role of a shared, independent memory service:

- A configured LLM is required for automatic entity/relation extraction.
- The application and memory engine are coupled.
- There is no independent MCP-first agent interface with server-enforced per-agent permissions.
- The current graph model is not a robust transactional, multi-writer canonical store.
- Optional local intelligence, deterministic parsing, and semantic retrieval are not cleanly isolated.
- The current README describes the prototype as an LLM-oriented application rather than the intended model-independent infrastructure.

## Product goal

Any compatible agent should be able to connect to Mnemora, read relevant memories, append new observations, and report conflicts without bringing its own memory database or requiring Mnemora to run a large language model.

The core must support:
1. Read, append, search, list, export, and health/status operations without models.
2. Deterministic parsing for supported patterns and graceful retention of unparsed text.
3. Lexical retrieval as a first-class, useful default.
4. Optional local embeddings and optional lightweight extraction adapters.
5. MCP access with isolated agent identities, namespaces, permissions, and audit records.
6. Human/owner-controlled promotion, editing, and deletion of trusted memory.
7. Import of existing CortexKG graph exports without silently losing metadata.

## Outcomes and acceptance targets

The following are proposed gates, not claims about current performance. Measure on a documented CPU-only reference machine and revise only with recorded evidence.

- Core installation has no mandatory model runtime, PyTorch, Transformers, ONNX Runtime, LangChain, Neo4j, or network dependency.
- A clean core install can initialize a database, append, search lexically, read, export, import, and run the MCP stdio server with networking disabled.
- Removing every optional model artifact does not break core operations.
- Model downloads never occur implicitly at import, startup, ingestion, or retrieval.
- Agent permissions are checked server-side on every call; a reader cannot append, an ordinary writer cannot update/delete, and one agent cannot access another namespace without an explicit grant.
- Every mutation records actor, operation, target, timestamp, and outcome in an append-only audit trail.
- CortexKG JSON import is dry-runnable, idempotent, and preserves available source metadata.
- Performance is measured at 1k, 10k, and 100k records. Provisional target for lexical top-k search is p95 below 50 ms at 10k records on the reference CPU; report rather than conceal any miss.
- A reproducible offline test tier passes without model weights or network access.
- Optional integrations are included only when their isolated test suites demonstrate correctness, measurable benefit, and acceptable resource cost.

## Scope

### In scope

- A small Python memory core and stable data contracts.
- SQLite canonical persistence with migrations, transactions, backup, and recovery.
- Episodic records, facts, entities, directed relations, provenance, confidence, review state, and temporal metadata.
- Deterministic rule-based ingestion and a parser adapter interface.
- Optional Duckling adapter for supported dimensions; built-in parsing remains available when Duckling is absent.
- Optional quantized ONNX sentence embedding adapter, initially evaluating all-MiniLM-L6-v2.
- Lexical-first and hybrid retrieval, with no fabricated/mock embeddings in production.
- Optional Cactus/Needle adapter behind a strict capability and quality gate.
- Optional LLM extraction adapter, disabled by default and never required by core.
- MCP server with agent credentials, namespace scoping, RBAC, owner-only destructive operations, and audit.
- CLI, Python API, MCP examples, operational docs, and a small optional management UI.
- CortexKG JSON migration and export/import contracts.
- A rigorous offline, security, migration, concurrency, and benchmark suite.

### Explicit non-goals for this change

- Requiring an LLM for memory creation, retrieval, consolidation, or server startup.
- Building a general-purpose chatbot or model-serving platform.
- Copying the full RecaMem engine, RTU neural architecture, training pipeline, checkpoints, or PyTorch dependency into Mnemora.
- Automatically trusting every agent-submitted statement as fact.
- Enabling agents to erase or rewrite trusted memory by default.
- Requiring Neo4j, a hosted vector database, Docker, a GPU, or internet access.
- Claiming multilingual semantic quality before benchmark evidence exists.
- Automatically running external research or web ingestion.
- Replacing the existing UI before the memory API and migration contracts are stable.

## Integration policy for sibling projects

Potential integrations are candidates, not commitments.

### RecaMem

Inspect and isolate individual algorithms only. Candidate concepts include two-channel recall, provenance-aware episodic retrieval, bounded lifecycle/retirement, and consolidation policies. Each candidate must first be reimplemented or extracted behind a narrow adapter without importing the full RecaMem runtime.

Reject any component that brings mandatory PyTorch, trained weights, a model anchor, large transitive dependencies, non-deterministic behavior without controls, or unproven benefit. RTU and neural plasticity are out of scope for the default memory core. A candidate is accepted only after parity tests against its source behavior, Mnemora-specific correctness tests, ablation against the Mnemora baseline, and resource benchmarks.

### Cactus / Needle

Optional local intelligence only. Prove installation size, offline runtime, supported platforms, structured-output validity, latency, memory use, and extraction quality on a fixed corpus. Never make it a core dependency. If unavailable, deterministic ingestion and raw-text retention must continue to work.

### Duckling

Optional parser adapter for date/time, duration, number, and other supported dimensions. It is not a general entity/relation extractor. Keep the core parser contract independent of Duckling and test language coverage explicitly; Persian support must not be assumed.

### MiniLM ONNX

Optional semantic retrieval adapter. Pin model/tokenizer revisions and checksums; require an explicit model installation action. Evaluate all-MiniLM-L6-v2 as an English baseline, not a multilingual guarantee. Compare Persian and multilingual candidates on a fixed retrieval dataset before choosing defaults. BM25 remains available and useful with no model.

## User experience principles

- A one-command local setup should start the memory service without asking for an LLM provider or API key.
- Agents should need only an MCP endpoint/configuration and a credential.
- The core API should be stable and usable without the UI.
- Missing optional capabilities should be reported as unavailable, never silently replaced with mock intelligence.
- New writes should be attributable and reviewable.
- Data remains local and exportable by default.

## Risks

- The current prototype's assumptions may not map cleanly to the new normalized store.
- Embedding quality may be weak for Persian or mixed-language memory.
- MCP transport authentication and local process identity need careful threat modeling.
- Multi-agent writes can introduce duplicate, contradictory, or malicious content.
- SQLite FTS5 availability and behavior vary by build; startup capability checks and tested fallback behavior are required.
- Optional integrations can quietly increase installation size and break offline guarantees.
- A UI-first migration could preserve the existing LLM coupling; API/core-first sequencing is mandatory.

## Rollout

Implement in gated phases: repository/OpenSpec baseline; core data and SQLite; deterministic ingestion and lexical retrieval; optional embeddings; MCP and security; selective integrations; migration and UI; release hardening. Do not remove the legacy app until its data migration and replacement paths are verified.
