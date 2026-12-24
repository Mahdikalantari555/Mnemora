# Mnemora

**Local-first, model-independent memory infrastructure for AI agents.**

Mnemora is being developed as a lightweight persistent memory service that agents can use through MCP or a direct API. Its core design goal is simple: memory must remain useful without a large language model, embedding model, GPU, hosted database, or network connection.

> **Project status: architecture and implementation plan in progress.** The current repository is a CortexKG-derived prototype. The offline-first core, MCP authorization model, optional embedding adapters, and migration workflow described below are the target architecture, not a claim that they are already implemented.

[فارسی](README.fa.md) · [OpenSpec implementation plan](openspec/changes/offline-agent-memory-platform/) · [Current-state baseline](docs/architecture/current-state.md)

## Goals

- **No LLM required:** store, read, search, and manage memory with deterministic core operations.
- **Agent-native:** expose a stable MCP interface so multiple agents can share a persistent memory service.
- **Least privilege:** isolate agents by identity and namespace. Ordinary agents receive only explicitly granted permissions; read/append does not imply update/delete.
- **Local-first:** SQLite-backed storage, CPU-friendly operation, and no implicit network calls.
- **Evidence-based intelligence:** embeddings, parsers, and small models are optional adapters, never core dependencies.
- **Portable data:** versioned schemas, provenance, JSON export/import, and a safe CortexKG migration path.

## Target architecture

```text
Agent clients
    │
    ▼
MCP server / Python API / CLI
    │
    ▼
Authentication + namespace authorization + audit
    │
    ▼
Memory application services
    ├── deterministic ingestion and lifecycle
    ├── lexical retrieval (always available)
    ├── optional semantic retrieval (ONNX)
    ├── optional parser/extractor adapters
    └── optional graph projection / management UI
    │
    ▼
SQLite canonical store
```

The agent supplies language understanding and reasoning. Mnemora supplies durable, attributable, searchable memory. An optional LLM may help propose structured memories, but it is never required to run the memory service.

## Capability tiers

| Tier | Capabilities | Requirement |
|---|---|---|
| Core offline | Persistence, lexical search, provenance, lifecycle, import/export | No model or network |
| Optional semantic | Dense vectors and hybrid retrieval | Explicitly installed ONNX model |
| Optional extraction | Structured extraction assistance | Validated Needle/Cactus adapter |
| Optional parsing | Date/time and quantity dimensions | Built-in rules; Duckling adapter optional |
| Optional LLM | Ambiguity resolution and extraction proposals | Explicit provider configuration |
| Agent interface | MCP tools and per-agent permissions | MCP extra and credentials |

## Security model

- Every agent has a server-managed identity and explicit namespace grants.
- Authorization is enforced by Mnemora, not by the agent prompt or tool description.
- Reader, writer, curator, and owner permissions are distinct.
- A writer may append only when granted; it cannot silently rewrite or delete accepted memories.
- New or uncertain agent submissions retain provenance and can remain pending review.
- Destructive operations and agent administration are owner-only by default.
- Mutations are audited. Revoked credentials must stop working immediately.

## Integration policy

Mnemora does not absorb other projects wholesale.

- **RecaMem:** candidate algorithms are evaluated individually. The full PyTorch/RTU/model-training stack is not part of the default core. An algorithm is accepted only after isolated correctness tests, ablation against the Mnemora baseline, and resource measurements.
- **MiniLM ONNX:** an optional semantic-retrieval candidate. Exact model size, artifact checksum, English/Persian quality, latency, and memory use must be measured before making a default recommendation.
- **Cactus / Needle:** optional local extraction candidate. It must demonstrate offline operation, valid structured output, quality gains, and acceptable footprint.
- **Duckling:** optional structured parser for supported dimensions, not a general entity/relation engine.
- **NetworkX / Neo4j:** visualization or external graph adapters, not mandatory canonical storage.

## Current repository status

This repository began as a fork of [CortexKG](https://github.com/pooyaphoenix/CortexKG). The current snapshot includes a Streamlit UI, NetworkX graph services, JSON graph persistence, and an LLM-based extraction/chat path. Those components are a prototype and migration source; they are not yet the promised model-independent MCP memory platform.

The [current-state baseline](docs/architecture/current-state.md) records the inspected code, dependency and CI gaps, and RecaMem integration constraints.

The active implementation plan is tracked in OpenSpec:

- [Proposal](openspec/changes/offline-agent-memory-platform/proposal.md)
- [Architecture and decisions](openspec/changes/offline-agent-memory-platform/design.md)
- [Requirements](openspec/changes/offline-agent-memory-platform/specs/)
- [Phased implementation and verification tasks](openspec/changes/offline-agent-memory-platform/tasks.md)

All tasks are currently planned. No implementation or test completion is implied by these documents.

## Intended quick start

The final quick start will be documented after the core CLI and MCP server are implemented and tested. Until then, the inherited Streamlit application should be treated as the original prototype, not as the target Mnemora setup.

## Development principles

1. Core operations must work with network access disabled.
2. Optional packages are lazy-loaded and isolated behind adapters.
3. Missing model files never trigger silent mock behavior or automatic downloads.
4. SQLite is the canonical source of truth; graph views are projections.
5. Every memory has provenance and namespace ownership.
6. Every mutation is authorized and auditable.
7. No sibling-project integration is accepted without reproducible evidence.
8. Documentation must distinguish implemented, optional, experimental, blocked, and planned capabilities.

## License

The inherited license file is retained from the upstream project. Review dependency and model licenses before enabling optional integrations.
