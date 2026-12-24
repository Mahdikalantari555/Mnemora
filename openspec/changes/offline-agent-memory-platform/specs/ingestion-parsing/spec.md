# Capability: Deterministic Ingestion and Parsing

## ADDED Requirements

### Requirement: Raw observation retention

The system SHALL preserve the original submitted text even when no entity, relation, date, or structured fact can be extracted.

#### Scenario: Unsupported language or pattern
- GIVEN a writer submits a valid text observation in an unsupported language
- WHEN deterministic parsing produces no structured result
- THEN the raw observation is stored with provenance
- AND the response states that no structured extraction was performed.

### Requirement: Evidence-backed deterministic extraction

The system SHALL attach rule identifiers, parser versions, and source spans/evidence to structured fields created by deterministic rules.

#### Scenario: Rule-based relation extraction
- GIVEN a sentence matches a versioned rule with a supported locale
- WHEN ingestion runs
- THEN the extracted relation includes the matching rule ID and source evidence
- AND the original observation remains retrievable.

### Requirement: Optional parser adapters

The system SHALL treat Duckling and other parser services as optional adapters whose absence or failure does not block core ingestion.

#### Scenario: Duckling unavailable
- GIVEN Duckling is configured but its service is unavailable or times out
- WHEN a memory is ingested
- THEN ingestion falls back to built-in parsing and raw observation retention
- AND adapter health reports the failure without claiming successful Duckling extraction.

### Requirement: No model-generated fact promotion

The system SHALL keep uncertain model/parser extraction as pending proposals unless an explicit trusted policy or authorized reviewer promotes them.

#### Scenario: Optional extractor proposes an entity
- GIVEN an optional Needle/Cactus or LLM adapter proposes an entity and relation
- WHEN the proposal is returned
- THEN the proposal records adapter/model identity and source evidence
- AND it does not overwrite or automatically promote accepted memory.
