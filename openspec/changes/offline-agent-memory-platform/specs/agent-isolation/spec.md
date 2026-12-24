# Capability: Multi-Agent Memory and Trust Boundaries

## ADDED Requirements

### Requirement: Namespace isolation

The system SHALL isolate memory by namespace and SHALL apply namespace authorization before retrieval, filtering, graph traversal, export, and audit access.

#### Scenario: Shared and private memory
- GIVEN two agents have separate private namespaces and an explicitly shared namespace
- WHEN each agent searches memory
- THEN each sees only its private namespace and explicitly shared records.

### Requirement: Attributable append-only agent writes

The system SHALL allow authorized writers to append observations while preserving authenticated actor identity and source provenance.

#### Scenario: Agent appends a memory
- GIVEN an agent has read and append permissions in namespace A
- WHEN it appends a memory
- THEN the record includes the authenticated agent identity, source, timestamp, and pending/review state according to namespace policy.

### Requirement: Untrusted memory quarantine

The system SHALL support pending memory and relation proposals so untrusted agent input does not automatically become trusted knowledge.

#### Scenario: Repeated low-trust writes
- GIVEN an agent repeatedly appends semantically similar unreviewed content
- WHEN deduplication runs
- THEN the system links or reports duplicate candidates
- AND it does not silently promote the repeated claim to trusted status.

### Requirement: Conflict reporting without overwrite

The system SHALL allow an agent to report a contradiction or propose a relation without changing the status or content of accepted memories.

#### Scenario: Agent reports a conflict
- GIVEN an agent can append and report conflicts
- WHEN it reports a conflicting claim
- THEN the system stores a linked conflict proposal
- AND the original accepted claim remains unchanged.

### Requirement: Explicit grants and revocation

The system SHALL support owner-managed per-agent credentials, permission grants, namespace scopes, expiry/rotation, and revocation.

#### Scenario: Revoked credential
- GIVEN an agent credential has been revoked
- WHEN that credential makes a subsequent request
- THEN the server rejects the request before memory access.
