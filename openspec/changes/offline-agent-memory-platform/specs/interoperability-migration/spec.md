# Capability: Interoperability and CortexKG Migration

## ADDED Requirements

### Requirement: Stable language-independent memory contract

The system SHALL expose a documented versioned memory schema through Python APIs, CLI, and MCP with equivalent authorization and lifecycle semantics.

#### Scenario: Same operation through different surfaces
- GIVEN an agent has append permission
- WHEN it appends through the Python API, CLI, or MCP
- THEN all surfaces invoke the same application service and persist equivalent provenance and audit fields.

### Requirement: CortexKG import compatibility

The system SHALL import supported CortexKG NetworkX node-link JSON and graph_memory.json exports through a dry-run and report-driven migration process.

#### Scenario: Import legacy graph
- GIVEN a valid CortexKG graph export with nodes, edges, statuses, and timestamps
- WHEN the owner runs migration dry-run and then applies it
- THEN node IDs, labels, entity types, edge labels, statuses, and available timestamps are preserved
- AND the original source file remains unchanged.

### Requirement: Idempotent migration

The system SHALL use an import batch identity and deterministic deduplication so reapplying the same import does not duplicate memories or relations.

#### Scenario: Repeated import
- GIVEN a source file has already been imported successfully
- WHEN the same source and import identity are submitted again
- THEN the importer reports the existing batch and creates no duplicate records.

### Requirement: Optional visualization

The system SHALL allow graph visualization to be installed separately and SHALL keep the graph projection read-only with respect to canonical storage unless changes are routed through authorized application services.

#### Scenario: Visualization dependency missing
- GIVEN NetworkX and UI dependencies are not installed
- WHEN the memory core and MCP server start
- THEN all core memory operations remain available.
