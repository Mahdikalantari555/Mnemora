# Capability: MCP Interface and Access Control

## ADDED Requirements

### Requirement: Standards-compliant MCP server

The system SHALL expose memory operations through a standards-compliant MCP server using the official SDK and supported protocol version.

#### Scenario: Local stdio client
- GIVEN the MCP extra is installed
- WHEN a client initializes the stdio server and lists tools
- THEN the server returns valid protocol capabilities and documented tool schemas
- AND protocol framing is not corrupted by application logs.

### Requirement: Server-derived identity

The system SHALL derive the acting principal from authenticated transport/session context and SHALL ignore or reject caller-supplied identity and role overrides.

#### Scenario: Agent identity spoofing
- GIVEN agent A is authenticated
- WHEN it supplies agent_id for agent B in tool arguments
- THEN the server continues to authorize the call as agent A or rejects the malformed request
- AND no action is attributed to agent B.

### Requirement: Least-privilege authorization

The system SHALL enforce permissions and namespace grants inside the application service for every read and mutation.

#### Scenario: Reader attempts append
- GIVEN an agent has read-only permission
- WHEN it calls memory_append
- THEN the request is denied before any memory or audit mutation occurs.

#### Scenario: Writer attempts deletion
- GIVEN an agent has read and append permissions but no delete permission
- WHEN it calls memory_delete
- THEN the request is denied
- AND the target memory remains unchanged.

#### Scenario: Cross-namespace access
- GIVEN an agent has a grant for namespace A but not namespace B
- WHEN it searches or reads namespace B
- THEN access is denied without leaking inaccessible record contents.

### Requirement: Owner-only destructive operations

The system SHALL restrict update, delete, agent administration, credential revocation, and permission grants to the owner unless an explicit narrower curator capability is configured.

#### Scenario: Ordinary writer cannot rewrite trusted memory
- GIVEN a writer can append to namespace A
- WHEN it attempts to update or delete an accepted memory
- THEN the server denies the operation
- AND the owner can still perform the authorized action.

### Requirement: Audited mutations

The system SHALL write an append-only audit event atomically with every successful mutation and SHALL record denied security-sensitive operations without exposing secrets.

#### Scenario: Failed authorization audit
- GIVEN an authenticated agent attempts an unauthorized destructive action
- WHEN authorization rejects the call
- THEN the security event is recorded with actor, operation, target reference, and outcome
- AND the protected memory is unchanged.

### Requirement: Safe transport defaults

The system SHALL bind network transports to loopback by default and SHALL require explicit secure authentication before accepting remote connections.

#### Scenario: Remote listener not configured
- GIVEN the default server configuration
- WHEN the MCP service starts
- THEN it uses stdio or loopback-only transport
- AND it does not expose an unauthenticated network listener.
