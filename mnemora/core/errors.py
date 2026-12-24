"""Stable public errors for Python, CLI and MCP surfaces."""


class MnemoraError(Exception):
    code = "mnemora_error"


class ValidationError(MnemoraError):
    code = "validation_error"


class AuthenticationError(MnemoraError):
    code = "authentication_required"


class AuthorizationError(MnemoraError):
    code = "access_denied"


class NotFoundError(MnemoraError):
    code = "not_found"


class ConflictError(MnemoraError):
    code = "conflict"


class DatabaseError(MnemoraError):
    code = "database_error"


class SchemaError(DatabaseError):
    code = "incompatible_schema"
