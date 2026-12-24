"""Authorization policies; no identity is accepted from tool arguments."""

import hashlib
import secrets
from datetime import datetime, timezone

from mnemora.core.errors import AuthenticationError, AuthorizationError
from mnemora.core.models import ROLE_PERMISSIONS, Actor
from mnemora.storage.sqlite import decode


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def new_token() -> str:
    return secrets.token_urlsafe(32)


def expired(value: str | None) -> bool:
    if not value:
        return False
    return datetime.fromisoformat(value.replace("Z", "+00:00")) <= datetime.now(timezone.utc)


def principal(conn, actor: Actor):
    if not isinstance(actor, Actor):
        raise AuthenticationError("authentication required")
    row = conn.execute(
        "SELECT * FROM principals WHERE agent_id=?", (actor.principal_id,)
    ).fetchone()
    if not row or row["revoked_at"]:
        raise AuthenticationError("authentication required")
    if actor.credential_id:
        cred = conn.execute(
            "SELECT * FROM credentials WHERE credential_id=? AND agent_id=?",
            (actor.credential_id, actor.principal_id),
        ).fetchone()
        if not cred or cred["revoked_at"] or expired(cred["expires_at"]):
            raise AuthenticationError("authentication required")
    elif row["role"] != "owner":
        raise AuthenticationError("credential required")
    return row


def grant(conn, actor: Actor, namespace_id: str):
    principal_row = principal(conn, actor)
    row = conn.execute(
        "SELECT * FROM grants WHERE agent_id=? AND namespace_id=?",
        (actor.principal_id, namespace_id),
    ).fetchone()
    if not row:
        return principal_row, None
    return principal_row, row


def allowed(conn, actor: Actor, permission: str, namespace_id: str | None = None) -> bool:
    principal_row = principal(conn, actor)
    if principal_row["role"] == "owner":
        return bool(
            namespace_id is None
            or conn.execute(
                "SELECT 1 FROM grants WHERE agent_id=? AND namespace_id=?",
                (actor.principal_id, namespace_id),
            ).fetchone()
        )
    if permission == "manage":
        return False
    if namespace_id is None:
        return False
    _, row = grant(conn, actor, namespace_id)
    if not row:
        return False
    perms = set(decode(row["permissions"], [])) | set(ROLE_PERMISSIONS[row["role"]])
    if permission == "archive":
        ns = conn.execute(
            "SELECT curator_archive FROM namespaces WHERE namespace_id=?", (namespace_id,)
        ).fetchone()
        return "archive" in perms or (
            row["role"] == "curator" and bool(ns and ns["curator_archive"])
        )
    return permission in perms


def require(conn, actor: Actor, permission: str, namespace_id: str | None = None) -> None:
    if not allowed(conn, actor, permission, namespace_id):
        raise AuthorizationError("access denied")
