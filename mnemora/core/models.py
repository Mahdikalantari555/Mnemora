"""Version 1 domain contracts. No third-party runtime is required."""

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any
from uuid import uuid4

SCHEMA_VERSION = 1
CONTRACT_VERSION = 1
KINDS = frozenset({"observation", "fact", "entity", "relation", "preference", "event", "note"})
STATUSES = frozenset({"pending", "accepted", "rejected", "superseded", "archived"})
ROLES = frozenset({"reader", "writer", "curator", "owner"})
PERMISSIONS = frozenset(
    {
        "read",
        "append",
        "propose",
        "review",
        "archive",
        "audit",
        "update",
        "delete",
        "export",
        "manage",
    }
)
ROLE_PERMISSIONS = {
    "reader": frozenset({"read"}),
    "writer": frozenset({"read", "append", "propose"}),
    "curator": frozenset({"read", "review", "audit"}),
    "owner": PERMISSIONS,
}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def new_id() -> str:
    return str(uuid4())


def data(value: Any) -> Any:
    if hasattr(value, "to_dict"):
        return value.to_dict()
    if isinstance(value, (list, tuple)):
        return [data(v) for v in value]
    if isinstance(value, dict):
        return {k: data(v) for k, v in value.items()}
    return value


@dataclass(frozen=True)
class Actor:
    principal_id: str
    credential_id: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class Principal:
    agent_id: str
    name: str
    role: str
    created_at: str
    revoked_at: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class Namespace:
    namespace_id: str
    description: str
    trusted_ingestion: bool
    curator_archive: bool
    created_at: str

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class Provenance:
    source_type: str = "agent"
    source_ref: str | None = None
    adapter: str | None = None
    parser_version: str | None = None
    ingested_at: str | None = None
    source_created_at: str | None = None
    source_updated_at: str | None = None
    rule_ids: list[str] = field(default_factory=list)
    import_batch_id: str | None = None
    original_actor: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class Memory:
    memory_id: str
    namespace_id: str
    kind: str
    content: str
    normalized_content: str
    status: str
    confidence: float | None
    source_type: str
    source_ref: str | None
    actor_id: str
    created_at: str
    updated_at: str
    valid_time: str | None
    metadata: dict
    dedupe_key: str | None
    provenance: dict
    mention_count: int = 1

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class Observation:
    memory_id: str
    namespace_id: str
    content: str
    source_type: str
    actor_id: str
    created_at: str
    provenance: dict
    status: str = "pending"

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class Entity:
    namespace_id: str
    entity_id: str
    label: str
    entity_type: str
    aliases: list[str]
    provenance: dict
    status: str
    created_at: str
    updated_at: str
    memory_id: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class Relation:
    relation_id: str
    namespace_id: str
    source_id: str
    target_id: str
    relation_type: str
    status: str
    provenance: dict
    actor_id: str
    created_at: str
    updated_at: str
    confidence: float | None = None
    memory_id: str | None = None
    legacy_id: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class Grant:
    agent_id: str
    namespace_id: str
    role: str
    permissions: list[str]
    created_at: str

    def to_dict(self) -> dict:
        return asdict(self)


class ReviewState(str, Enum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    SUPERSEDED = "superseded"
    ARCHIVED = "archived"


@dataclass(frozen=True)
class AuditEvent:
    audit_id: str
    actor_id: str | None
    credential_id: str | None
    namespace_id: str | None
    operation: str
    target_id: str | None
    timestamp: str
    correlation_id: str
    result: str
    summary: str
    request_id: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)
