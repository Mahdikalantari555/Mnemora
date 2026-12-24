# Capability: Quality, Offline Guarantees, and Integration Gates

## ADDED Requirements

### Requirement: Reproducible offline test tier

The project SHALL provide a core test tier that runs without model artifacts, external services, internet access, or GPU.

#### Scenario: Network disabled test run
- GIVEN a clean core-only environment with outbound network blocked
- WHEN the offline test command runs
- THEN core tests complete without attempting downloads or remote requests
- AND any optional tests are reported separately as skipped or blocked.

### Requirement: Optional adapter contract tests

Every optional adapter SHALL have contract tests for availability, malformed inputs, timeout/failure, determinism where expected, and fallback behavior.

#### Scenario: Optional adapter absent
- GIVEN an optional package is not installed
- WHEN the core package imports and performs supported operations
- THEN imports and operations succeed without that package
- AND the missing capability is explicitly reported.

### Requirement: Security regression suite

The project SHALL test the full permission matrix, namespace isolation, credential revocation, identity spoofing, and mutation/audit atomicity.

#### Scenario: Permission matrix regression
- GIVEN reader, writer, curator, and owner principals
- WHEN each principal attempts every operation against allowed and disallowed namespaces
- THEN only explicitly granted operations succeed
- AND all denied mutation attempts leave protected data unchanged.

### Requirement: Concurrency and recovery suite

The project SHALL test concurrent readers/writers, process restarts, transaction rollback, backup/restore, and database integrity.

#### Scenario: Concurrent append
- GIVEN multiple authorized agents append to the same namespace concurrently
- WHEN all transactions complete
- THEN no committed memory or audit event is lost
- AND no duplicate IDs or dangling relations are created.

### Requirement: Measured performance gates

The project SHALL publish reproducible latency, memory, startup, and database-size measurements at 1k, 10k, and 100k memory records.

#### Scenario: Performance regression
- GIVEN a benchmark baseline from a documented reference machine
- WHEN a change exceeds a defined regression threshold
- THEN CI reports the regression and blocks release according to the agreed gate
- AND raw benchmark data is retained.

### Requirement: No silent model substitution

The system SHALL never substitute deterministic mock vectors or synthetic model output for a missing production model unless a test explicitly opts into a named mock.

#### Scenario: Missing ONNX weights
- GIVEN ONNX model weights are missing
- WHEN semantic retrieval is requested
- THEN the system reports semantic retrieval unavailable and uses lexical retrieval only
- AND it never labels mock output as semantic retrieval.
