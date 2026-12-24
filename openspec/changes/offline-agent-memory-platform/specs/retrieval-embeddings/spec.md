# Capability: Lexical-First and Optional Semantic Retrieval

## ADDED Requirements

### Requirement: Useful lexical retrieval without embeddings

The system SHALL provide namespace-filtered lexical retrieval when no embedding adapter or model artifact is installed.

#### Scenario: Search with all models disabled
- GIVEN a database with memories and no embedding artifacts
- WHEN an agent searches for a phrase or matching terms
- THEN the system returns deterministic lexical results with source and status metadata
- AND it does not attempt to load or download a model.

### Requirement: Optional versioned embeddings

The system SHALL isolate embedding generation behind a versioned adapter contract and SHALL bind every stored vector to its model identifier, revision, dimension, and checksum.

#### Scenario: Missing model artifact
- GIVEN semantic retrieval is enabled in configuration but its pinned artifact is missing
- WHEN the service starts
- THEN lexical retrieval remains available
- AND semantic capability is reported as unavailable with the expected artifact identity.

### Requirement: Explicit model provisioning

The system SHALL download or install model artifacts only after an explicit user command and SHALL verify their pinned checksum before activation.

#### Scenario: Corrupt or mismatched model
- GIVEN an ONNX model file has an invalid checksum or incompatible vector dimension
- WHEN the user activates the model
- THEN activation fails safely
- AND no vectors are written using that artifact.

### Requirement: Honest multilingual capability

The system SHALL expose tested language coverage for each embedding model and SHALL NOT claim Persian or multilingual support without evaluation evidence.

#### Scenario: Persian query against English-only model
- GIVEN the selected model has no validated Persian coverage
- WHEN a Persian query is searched
- THEN the response identifies the semantic limitation
- AND lexical retrieval remains available.

### Requirement: Explainable hybrid ranking

The system SHALL expose retrieval channels and component scores separately and SHALL use deterministic tie-breaking.

#### Scenario: Hybrid retrieval with semantic adapter unavailable
- GIVEN lexical retrieval is operational and semantic retrieval is unavailable
- WHEN hybrid mode is requested
- THEN the system returns lexical results with a degraded-capability explanation
- AND it does not fabricate semantic scores.
