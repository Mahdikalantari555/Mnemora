# Capability: Offline Memory Core

## ADDED Requirements

### Requirement: Model-independent core operation

The system SHALL initialize, store, read, search lexically, export, import, and report health without an LLM, embedding model, network connection, GPU, or external database.

#### Scenario: First run without model configuration
- GIVEN a clean installation containing only core dependencies
- AND no model files, API keys, or network connection
- WHEN the user initializes the database and appends a memory
- THEN the memory is persisted and can be read back
- AND the service reports semantic embeddings as unavailable rather than failing.

#### Scenario: No implicit network access
- GIVEN the core package is imported and the service is started
- WHEN no explicit model-install or remote-provider command is invoked
- THEN no network request or model download is attempted.

### Requirement: Canonical transactional persistence

The system SHALL use a versioned SQLite database as the canonical source of truth for memories, entities, relations, namespaces, and audit events.

#### Scenario: Atomic memory and audit write
- GIVEN a writer has permission to append in a namespace
- WHEN a memory is appended
- THEN the memory and its audit event commit in one transaction
- AND neither record is visible if the transaction rolls back.

#### Scenario: Unknown future schema
- GIVEN a database schema version newer than the running application supports
- WHEN the application opens the database
- THEN it refuses unsafe writes with an actionable compatibility error
- AND it does not downgrade or rewrite the database.

### Requirement: Provenance-preserving memory records

The system SHALL preserve original content, source, actor, timestamps, namespace, review status, and adapter/rule provenance for every ingested record.

#### Scenario: Unknown source time
- GIVEN an imported record has no source timestamp
- WHEN it is migrated
- THEN its source time remains unknown
- AND the importer does not invent a timestamp.

### Requirement: Conservative memory lifecycle

The system SHALL preserve conflicting claims as separately sourced records until an authorized review or explicit policy resolves them.

#### Scenario: Contradictory agent writes
- GIVEN two agents append incompatible claims about the same subject
- WHEN the second claim is ingested
- THEN both claims remain traceable with their own provenance
- AND the system creates a conflict/proposal rather than silently overwriting the first claim.

### Requirement: Durable local operation

The system SHALL provide safe backup, restore, integrity checking, and deterministic schema migration for local databases.

#### Scenario: Interrupted write
- GIVEN a process is terminated during a transaction
- WHEN the database is reopened
- THEN SQLite recovery leaves either the committed transaction or no partial transaction
- AND the integrity check reports the resulting database state.
