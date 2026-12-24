# Mnemora

**Local-first, model-independent memory infrastructure for AI agents.**

Mnemora provides a transactional SQLite memory core, a direct Python API, a CLI and an optional standards-compliant MCP stdio server. It stores attributable observations, facts, entities and directed relations; searches lexically without models; and keeps untrusted writes pending for review. No LLM, embedding model, external database, GPU or network connection is required for core operations.

[فارسی](README.fa.md) · [OpenSpec change](openspec/changes/offline-agent-memory-platform/) · [MCP setup](docs/mcp.md) · [Migration](docs/migration.md) · [Operations and threat model](docs/operations.md) · [Integration decisions](docs/decisions.md) · [Benchmarks](docs/benchmarks/README.md)

## Quick start

Python 3.11+; SQLite is supplied by Python. The core has **zero runtime dependencies**.

```bash
python -m pip install -e .
python -m mnemora init --db ./memory.sqlite3
python -m mnemora append 'Alice works at Acme' --db ./memory.sqlite3
python -m mnemora search Alice --db ./memory.sqlite3
python -m mnemora status --db ./memory.sqlite3
```

The default database is `~/.local/share/mnemora/memory.sqlite3` (override with `MNEMORA_DB` or `--db`). The bootstrap local owner is `owner`; no API key is needed. Use credentials for agents and never expose the owner credential to an untrusted process.

### Python API

```python
from mnemora import Database, MemoryService

with Database("./memory.sqlite3") as db:
    owner = MemoryService(db)
    memory = owner.append("Alice works at Acme", source_ref="conversation:42")
    print(owner.read(memory["memory_id"]))
    print(owner.search("Alice")["items"])
```

### MCP stdio

```bash
python -m pip install -e '.[mcp]'
python -m mnemora serve --db ./memory.sqlite3
```

Provision separate credentials and namespace grants before connecting agents:

```bash
python -m mnemora namespace create team --db ./memory.sqlite3
python -m mnemora agent create reader-a --role reader --namespace team --db ./memory.sqlite3
python -m mnemora agent create writer-b --role writer --namespace team --db ./memory.sqlite3
```

`agent create` prints the token once. Store it in the client's environment as `MNEMORA_CREDENTIAL`; do not commit it. The MCP server uses the official Python SDK and reserves stdout for protocol frames. See [MCP setup](docs/mcp.md) for schemas and two-agent examples.

## Implemented

- SQLite schema v1, WAL, foreign keys, busy timeout, explicit transactions, future-schema refusal, backup/restore and integrity checks.
- Versioned memory contracts: observations, facts, entities, relations, preferences, events and notes; provenance, UTC timestamps, metadata, status and idempotency keys.
- Namespace isolation and server-managed reader, writer, curator and owner identities; hashed credentials, expiry, rotation and revocation; append-only audit.
- Deterministic English/Persian rules with source spans, ISO dates, numbers, quantities and durations; raw text is retained when no rule matches.
- FTS5/BM25 when available; deterministic lexical fallback when absent; exact ID and alias lookup; filters and explainable channel scores.
- Duplicate and contradiction proposals; pending writes by default; explicit review, archive and owner-only update/physical deletion.
- CortexKG node-link JSON inspection, dry-run, idempotent import, backup before apply, loss report and native export/import.
- CLI, Python API, MCP stdio and an optional Streamlit management client over the same service.
- Offline tests, RBAC/security tests, migration tests, concurrency/process tests, and reproducible 1k/10k/100k benchmarks.

## Optional and gated capabilities

| Capability | Status |
|---|---|
| MCP | Implemented with the official SDK; install `.[mcp]`. |
| ONNX CPU embeddings | Adapter and explicit checksum-verified local provisioning implemented; `.[onnx]`. No MiniLM artifact is bundled or claimed as evaluated. |
| Hybrid retrieval | Deterministic reciprocal-rank fusion; lexical fallback when semantic capability is unavailable. |
| Duckling | Optional HTTP adapter; explicit `MNEMORA_DUCKLING_URL`; built-in fallback on failure. Persian support is not claimed. |
| LLM extraction | Explicit OpenAI-compatible endpoint; proposals only, disabled by default. |
| Cactus / Needle | Not enabled: upstream downloads engine/weights on first use; no offline/quality/resource evidence accepted. |
| RecaMem | Full engine/RTU excluded; no algorithm vendored. Candidate decisions are recorded separately. |
| Streamable HTTP | Not shipped; stdio is the only MCP transport in this release. |
| UI | Optional `.[ui]`; `python -m mnemora ui`; loopback by default. |

See [integration decisions](docs/decisions.md) for evidence and rejection criteria. Missing adapters are reported as unavailable; production never substitutes mock vectors.

## Migration and operations

```bash
python -m mnemora inspect graph_memory.json --db ./memory.sqlite3
python -m mnemora import graph_memory.json --dry-run --db ./memory.sqlite3
python -m mnemora import graph_memory.json --db ./memory.sqlite3
python -m mnemora export memory.json --db ./memory.sqlite3
python -m mnemora backup backup.sqlite3 --db ./memory.sqlite3
python -m mnemora restore backup.sqlite3 --db ./memory.sqlite3
```

The original file is never modified. Import paths are confined to `--import-root` (default `.`); use an explicit root for files elsewhere. See [migration](docs/migration.md) and [operations](docs/operations.md).

## Development and verification

```bash
python -m pip install -e '.[dev,mcp,onnx]'
python -m unittest discover -s tests -v
python -m pytest -q
ruff check mnemora tests scripts
ruff format --check mnemora tests scripts
mypy mnemora --ignore-missing-imports
npx --yes @fission-ai/openspec@2.4.2 validate offline-agent-memory-platform --strict
python -m scripts.benchmark --output docs/benchmarks/offline-core.json
```

Core tests run without optional packages; optional tests report skips explicitly. The legacy CortexKG UI is retained at `app/legacy_app.py` for migration reference and is not the default. The [baseline inventory](docs/architecture/current-state.md) describes the inherited prototype, not current Mnemora capabilities.

## License

MIT. See [LICENSE](LICENSE). Optional dependency and model licenses are recorded in [integration decisions](docs/decisions.md).
