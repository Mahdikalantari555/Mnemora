"""Version 1 SQLite schema. Migrations are explicit and never downgrade."""

SCHEMA = """
CREATE TABLE IF NOT EXISTS schema_migrations (
 version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS namespaces (
 namespace_id TEXT PRIMARY KEY, description TEXT NOT NULL DEFAULT '',
 trusted_ingestion INTEGER NOT NULL DEFAULT 0 CHECK(trusted_ingestion IN (0,1)),
 curator_archive INTEGER NOT NULL DEFAULT 0 CHECK(curator_archive IN (0,1)),
 created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS principals (
 agent_id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE, role TEXT NOT NULL
 CHECK(role IN ('reader','writer','curator','owner')), created_at TEXT NOT NULL,
 revoked_at TEXT
);
CREATE TABLE IF NOT EXISTS credentials (
 credential_id TEXT PRIMARY KEY, agent_id TEXT NOT NULL REFERENCES principals(agent_id),
 token_hash TEXT NOT NULL UNIQUE, label TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL,
 expires_at TEXT, revoked_at TEXT
);
CREATE TABLE IF NOT EXISTS grants (
 agent_id TEXT NOT NULL REFERENCES principals(agent_id), namespace_id TEXT NOT NULL REFERENCES namespaces(namespace_id),
 role TEXT NOT NULL CHECK(role IN ('reader','writer','curator')), permissions TEXT NOT NULL,
 created_at TEXT NOT NULL, PRIMARY KEY(agent_id,namespace_id)
);
CREATE TABLE IF NOT EXISTS memories (
 memory_id TEXT PRIMARY KEY, namespace_id TEXT NOT NULL REFERENCES namespaces(namespace_id),
 kind TEXT NOT NULL CHECK(kind IN ('observation','fact','entity','relation','preference','event','note')),
 content TEXT NOT NULL, normalized_content TEXT NOT NULL,
 status TEXT NOT NULL CHECK(status IN ('pending','accepted','rejected','superseded','archived')),
 confidence REAL CHECK(confidence IS NULL OR (confidence >= 0 AND confidence <= 1)),
 source_type TEXT NOT NULL, source_ref TEXT, actor_id TEXT NOT NULL REFERENCES principals(agent_id),
 created_at TEXT NOT NULL, updated_at TEXT NOT NULL, valid_time TEXT, metadata TEXT NOT NULL,
 dedupe_key TEXT, provenance TEXT NOT NULL, mention_count INTEGER NOT NULL DEFAULT 1 CHECK(mention_count >= 0),
 source_created_at TEXT, source_updated_at TEXT, UNIQUE(namespace_id,dedupe_key)
);
CREATE INDEX IF NOT EXISTS memories_namespace_status ON memories(namespace_id,status,created_at DESC);
CREATE INDEX IF NOT EXISTS memories_namespace_kind ON memories(namespace_id,kind,created_at DESC);
CREATE INDEX IF NOT EXISTS memories_namespace_normalized ON memories(namespace_id,normalized_content);
CREATE INDEX IF NOT EXISTS memories_namespace_time ON memories(namespace_id,valid_time);
CREATE INDEX IF NOT EXISTS memories_actor ON memories(actor_id,created_at DESC);
CREATE TABLE IF NOT EXISTS entities (
 namespace_id TEXT NOT NULL REFERENCES namespaces(namespace_id), entity_id TEXT NOT NULL,
 label TEXT NOT NULL, entity_type TEXT NOT NULL, aliases TEXT NOT NULL, provenance TEXT NOT NULL,
 memory_id TEXT REFERENCES memories(memory_id) ON DELETE SET NULL, status TEXT NOT NULL DEFAULT 'pending'
 CHECK(status IN ('pending','accepted','rejected','superseded','archived')),
 created_at TEXT NOT NULL, updated_at TEXT NOT NULL, PRIMARY KEY(namespace_id,entity_id)
);
CREATE INDEX IF NOT EXISTS entities_memory ON entities(memory_id);
CREATE INDEX IF NOT EXISTS entities_label ON entities(namespace_id,label);
CREATE TABLE IF NOT EXISTS relations (
 relation_id TEXT PRIMARY KEY, namespace_id TEXT NOT NULL REFERENCES namespaces(namespace_id),
 source_id TEXT NOT NULL, target_id TEXT NOT NULL, relation_type TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending'
 CHECK(status IN ('pending','accepted','rejected','superseded','archived')),
 confidence REAL CHECK(confidence IS NULL OR (confidence >= 0 AND confidence <= 1)),
 provenance TEXT NOT NULL, memory_id TEXT REFERENCES memories(memory_id) ON DELETE SET NULL, actor_id TEXT NOT NULL REFERENCES principals(agent_id),
 created_at TEXT NOT NULL, updated_at TEXT NOT NULL, legacy_id TEXT,
 FOREIGN KEY(namespace_id,source_id) REFERENCES entities(namespace_id,entity_id),
 FOREIGN KEY(namespace_id,target_id) REFERENCES entities(namespace_id,entity_id)
);
CREATE INDEX IF NOT EXISTS relations_source ON relations(namespace_id,source_id,relation_type);
CREATE INDEX IF NOT EXISTS relations_target ON relations(namespace_id,target_id,relation_type);
CREATE TABLE IF NOT EXISTS proposals (
 proposal_id TEXT PRIMARY KEY, namespace_id TEXT NOT NULL REFERENCES namespaces(namespace_id),
 kind TEXT NOT NULL CHECK(kind IN ('duplicate','conflict','relation','extraction')),
 left_id TEXT, right_id TEXT, relation_id TEXT REFERENCES relations(relation_id) ON DELETE SET NULL,
 actor_id TEXT NOT NULL REFERENCES principals(agent_id), status TEXT NOT NULL DEFAULT 'pending',
 evidence TEXT NOT NULL, created_at TEXT NOT NULL, resolved_at TEXT,
 UNIQUE(namespace_id,kind,left_id,right_id)
);
CREATE INDEX IF NOT EXISTS proposals_namespace ON proposals(namespace_id,status,created_at DESC);
CREATE TABLE IF NOT EXISTS audit (
 audit_id TEXT PRIMARY KEY, actor_id TEXT, credential_id TEXT,
 namespace_id TEXT, operation TEXT NOT NULL, target_id TEXT,
 timestamp TEXT NOT NULL, correlation_id TEXT NOT NULL, request_id TEXT, result TEXT NOT NULL,
 summary TEXT NOT NULL CHECK(length(summary) <= 256)
);
CREATE INDEX IF NOT EXISTS audit_namespace ON audit(namespace_id,timestamp DESC);
CREATE INDEX IF NOT EXISTS audit_actor ON audit(actor_id,timestamp DESC);
CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit BEGIN
 SELECT RAISE(ABORT,'audit is append-only'); END;
CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit BEGIN
 SELECT RAISE(ABORT,'audit is append-only'); END;
CREATE TABLE IF NOT EXISTS imports (
 batch_id TEXT PRIMARY KEY, namespace_id TEXT NOT NULL REFERENCES namespaces(namespace_id),
 source_sha256 TEXT NOT NULL, format TEXT NOT NULL, report TEXT NOT NULL, applied_at TEXT NOT NULL,
 actor_id TEXT NOT NULL REFERENCES principals(agent_id)
);
CREATE TABLE IF NOT EXISTS vectors (
 memory_id TEXT NOT NULL REFERENCES memories(memory_id) ON DELETE CASCADE, model_id TEXT NOT NULL,
 revision TEXT NOT NULL, dimension INTEGER NOT NULL, checksum TEXT NOT NULL, vector BLOB NOT NULL,
 created_at TEXT NOT NULL, PRIMARY KEY(memory_id,model_id,revision,checksum)
);
CREATE INDEX IF NOT EXISTS vectors_model ON vectors(model_id,revision,checksum);
CREATE INDEX IF NOT EXISTS imports_namespace_source ON imports(namespace_id,source_sha256);
"""

FTS_MAPPING_SCHEMA = """
CREATE TABLE IF NOT EXISTS memory_fts_ids (
 row_id INTEGER PRIMARY KEY AUTOINCREMENT, memory_id TEXT NOT NULL UNIQUE REFERENCES memories(memory_id) ON DELETE CASCADE
);
"""

FTS_SCHEMA = """
CREATE VIRTUAL TABLE IF NOT EXISTS memory_fts USING fts5(
 memory_id UNINDEXED, namespace_id UNINDEXED, content, normalized_content, aliases,
 tokenize='unicode61 remove_diacritics 2'
);
"""
