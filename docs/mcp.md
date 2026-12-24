# MCP setup and security

Mnemora implements the official Python MCP SDK over stdio. It does not open a network listener. `stdout` is reserved for JSON-RPC; application errors go to stderr. The current protocol is negotiated by the SDK (tested with `2025-11-25`).

## Install and provision

```bash
python -m pip install -e '.[mcp]'
python -m mnemora init --db ./memory.sqlite3
python -m mnemora namespace create team --db ./memory.sqlite3
python -m mnemora agent create reader-a --role reader --namespace team --db ./memory.sqlite3
python -m mnemora agent create writer-b --role writer --namespace team --db ./memory.sqlite3
```

`agent create` returns a token once. Store it in a secret manager or restrictive environment; never put it in Git, logs or tool arguments. `MNEMORA_CREDENTIAL` is read by the process. Without it, stdio assumes the local OS user is the bootstrap owner; this is intentionally documented and suitable only for a trusted local process. Use credentials for every untrusted agent.

## Example client configurations

Reader A:

```json
{
  "mcpServers": {
    "mnemora-reader": {
      "command": "python",
      "args": ["-m", "mnemora", "--db", "/absolute/path/memory.sqlite3", "serve"],
      "env": {"MNEMORA_CREDENTIAL": "<reader-token>"}
    }
  }
}
```

Writer B (separate credential and explicit team grant):

```json
{
  "mcpServers": {
    "mnemora-writer": {
      "command": "python",
      "args": ["-m", "mnemora", "--db", "/absolute/path/memory.sqlite3", "serve"],
      "env": {"MNEMORA_CREDENTIAL": "<writer-token>"}
    }
  }
}
```

Use an absolute database path shared by both clients. SQLite WAL supports concurrent readers and serialized writers. Each process derives actor identity from its credential; `agent_id`, `role`, `owner` and permission overrides in tool arguments are rejected.

## Tools

- `memory_search`, `memory_read`, `memory_list_recent`, `memory_get_status`, `memory_graph`, `memory_list_entities`
- `memory_append`, `memory_propose_relation`, `memory_report_conflict`
- `memory_review`, `memory_get_audit` (curator/owner; filtered)
- `memory_update`, `memory_delete`, `memory_export` (owner)
- `memory_archive` (owner or curator when namespace policy/explicit permission allows)
- `agent_list`, `agent_create`, `agent_revoke`, `grant_set` (owner)

All tools publish JSON schemas with `additionalProperties: false`. Successful calls return JSON text; errors return `isError: true` and a stable `code` plus privacy-safe message. IDs are stable; audit records include actor, credential ID (not token), namespace, operation, target, timestamp, request/correlation ID and outcome.

## Roles

| Role | Default permissions |
|---|---|
| reader | read/search/list/status in granted namespaces |
| writer | reader plus append, relation and conflict proposals |
| curator | read, review and filtered audit; archive only with policy or explicit permission |
| owner | namespace management, grants, update, archive, delete, export and agent administration |

New agents default to reader. A writer does not gain update/delete/admin. Namespace grants are deny-by-default; owner access to memory still requires a grant (the owner is granted namespaces it creates, including `default`).

## Revocation and rotation

```bash
python -m mnemora agent credential revoke <credential-id> --db ./memory.sqlite3
python -m mnemora agent credential rotate <credential-id> --db ./memory.sqlite3
python -m mnemora agent revoke <agent-id> --db ./memory.sqlite3
```

Revocation is checked on every call and takes effect immediately for existing sessions. Rotation revokes the old credential and prints the new token once. The bootstrap owner cannot be revoked through the CLI.

## Transport limits

Streamable HTTP is intentionally not shipped. A network listener would require a separate threat model, bearer/OAuth validation, origin/host checks and remote security tests. Do not wrap stdio in an unauthenticated network proxy.
