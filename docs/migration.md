# CortexKG migration and interchange

Mnemora imports NetworkX node-link JSON (`nodes` plus `links` or `edges`) and its own versioned export format. The legacy Streamlit UI remains available at `app/legacy_app.py`; it is not the default and must not be used as canonical storage after migration.

## Safe workflow

```bash
python -m mnemora init --db ./memory.sqlite3
python -m mnemora inspect graph_memory.json --db ./memory.sqlite3
python -m mnemora import graph_memory.json --dry-run --db ./memory.sqlite3
python -m mnemora import graph_memory.json --db ./memory.sqlite3
python -m mnemora export mnemora.json --db ./memory.sqlite3
```

- `inspect` and `--dry-run` do not write memories or audit events.
- Relative input paths are confined to `--import-root` (default current directory). To import elsewhere, pass an explicit trusted root: `--import-root /absolute/path`.
- Maximum input size is 20 MiB. Duplicate JSON keys, invalid UTF-8, duplicate node IDs and dangling edges are reported; malformed root structures are rejected.
- The source file is never modified.
- A consistent SQLite backup is created in `backups/` beside a file-backed database before applying. In-memory databases have no durable backup target.
- Reapplying the same source hash in the same namespace is idempotent. An explicit `--batch-id` may be supplied; reusing it with different content is rejected.

## Preserved fields

- Node IDs are preserved as entity IDs in the target namespace; canonical memory IDs are deterministic UUIDv5 values derived from batch, namespace and legacy ID.
- Labels, entity types, statuses, mention counts, edge labels, source/target references and unknown node/edge values are retained.
- `unreviewed` maps to `pending`; `confirmed` maps to `accepted`. Unknown statuses map to pending and retain the original value in metadata.
- Source `created_at`/`updated_at` are preserved separately as `source_created_at`/`source_updated_at`; missing or invalid source timestamps remain unknown and are never fabricated. Canonical ingestion timestamps record when Mnemora imported the record.
- Graph-level metadata is retained in the import report; native export includes import reports when available.
- Reports contain `imported`, `skipped`, `transformed`, `rejected` and `loss_report` arrays. Unknown metadata is preserved, not silently dropped.

## Native format

`mnemora.memory` schema v1 includes namespaces, memories, entities, relations and proposals. Audit is excluded by default; owner-only `include_audit=True` in the Python API can export audit for archival purposes, but import does not replay audit events. Credentials and token hashes are never exported.

Native import preserves canonical IDs and content; conflicting IDs with different content are rejected. It imports into an existing namespace selected by the owner. The importer's authenticated actor is recorded, while the original actor is preserved in provenance.

## Recovery

Use `mnemora backup` before major changes. `mnemora restore` verifies schema and integrity before restoring, optionally saves the current database with `--backup`, and preserves prior audit history in the active store. Test restores on a disposable copy before replacing production data.
