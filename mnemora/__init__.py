"""Mnemora: local-first, model-independent memory for agents."""

from .core.errors import (
    AuthenticationError,
    AuthorizationError,
    ConflictError,
    DatabaseError,
    MnemoraError,
    NotFoundError,
    SchemaError,
    ValidationError,
)
from .core.models import (
    Actor,
    AuditEvent,
    Entity,
    Grant,
    Memory,
    Namespace,
    Observation,
    Principal,
    Provenance,
    Relation,
    ReviewState,
)
from .service import MemoryService
from .storage.sqlite import Database

__version__ = "0.1.0"
__all__ = [
    "Actor",
    "AuditEvent",
    "AuthenticationError",
    "AuthorizationError",
    "ConflictError",
    "Database",
    "DatabaseError",
    "Entity",
    "Grant",
    "Memory",
    "MemoryService",
    "MnemoraError",
    "Namespace",
    "NotFoundError",
    "Observation",
    "Principal",
    "Provenance",
    "Relation",
    "ReviewState",
    "SchemaError",
    "ValidationError",
]
