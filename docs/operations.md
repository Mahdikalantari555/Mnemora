# Operations, threat model and troubleshooting

## Storage

- SQLite is canonical. Default path: `~/.local/share/mnemora/memory.sqlite3`; override with `MNEMORA_DB` or `--db`.
- Python 3.11+; no mandatory third-party runtime dependencies. SQLite FTS5 is detected; if absent, lexical fallback remains available.
- WAL is enabled for file databases when supported; busy timeout is 10 seconds and foreign keys are enforced. Each operation uses a short transaction; writes are serialized by SQLite.
- Schema v1 is recorded in `PRAGMA user_version`. Future versions are refused before migration or journal-mode changes.
- `mnemora integrity` runs `PRAGMA integrity_check` and `foreign_key_check`.

## Backup and restore

```bash
python -m mnemora backup ./backup.sqlite3 --db ./memory.sqlite3
python -m mnemora restore ./backup.sqlite3 --backup ./pre-restore.sqlite3 --db ./memory.sqlite3
```

Backups use SQLite's backup API and mode `0600`. Restore validates schema/integrity first. Audit history is append-only for ordinary agents; restore merges prior audit rows into the restored store when possible. Keep backup files outside untrusted directories.

## Threat model

| Threat | Mitigation |
|---|---|
| Namespace crossover | Deny-by-default grants; authorization before search/read/graph/export/audit; inaccessible IDs return the same not-found shape. |
| Identity/role spoofing | Actor derives from credential or trusted local owner; MCP schemas reject unknown identity/role fields. |
| Privilege escalation | Roles and explicit grants; writers cannot update/delete/admin; owner-only destructive operations. |
| Credential leakage | Random 256-bit tokens, SHA-256 stored only, token shown once, revocation/expiry checked per call; no tokens in audit. |
| Memory poisoning/prompt injection | New writes pending unless namespace policy explicitly trusts ingestion; stored text is data, never executable policy. |
| Audit tampering | SQLite triggers reject audit UPDATE/DELETE; mutations and security-sensitive denials are transactional with audit. |
| Path traversal | Import/export roots are explicit; resolved paths must stay inside configured roots; input size is bounded. |
| Resource exhaustion | Content/metadata/query/file limits; bounded result sizes; SQLite busy timeout; no background workers. |
| Network/model surprise | Core imports stdlib only; optional adapters are lazy; no model download at import/startup/ingestion. |
| Concurrent writes/crashes | WAL plus explicit transactions; rollback and process/thread tests; SQLite recovery on reopen. |

Stdio trust boundary: a local process running as the same OS user can access the database unless a credential is explicitly configured. The default owner context is for trusted local use only. Use separate credentials for agents; do not expose stdio through an unauthenticated proxy. HTTP MCP is not shipped.

## Troubleshooting

- `MCP is optional; install with pip install 'mnemora[mcp]'`: install the MCP extra; core and CLI remain usable without it.
- `database schema N is newer`: upgrade Mnemora; the application will not downgrade or rewrite the database.
- `access denied` / `memory not found`: verify credential, role and namespace grant; inaccessible IDs deliberately look missing.
- `authentication required`: token expired/revoked, agent revoked, or credential omitted for a non-owner actor.
- `semantic unavailable`: lexical search still works. Install a manifest and verified model/tokenizer explicitly; no model is downloaded automatically.
- `Duckling unavailable`: built-in parser and raw retention continue; check explicit URL/timeout and locale coverage.
- `database is locked`: another writer is active; bounded timeout is 10 seconds. Avoid long-running manual SQLite transactions.
- FTS5 unavailable: status reports `lexical_fallback: true`; deterministic token/phrase matching remains enabled.

## Optional UI

```bash
python -m pip install -e '.[ui]'
python -m mnemora ui
```

The UI binds to `127.0.0.1` by default and calls the same service/authorization layer. The Docker image defaults to MCP stdio (`docker run -i ...`); Docker Compose explicitly enables the optional UI and maps only `127.0.0.1:8501` on the host. Do not expose it publicly without an authentication boundary.
