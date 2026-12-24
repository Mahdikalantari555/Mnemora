"""Strict, bounded validation shared by all public surfaces."""

import json
import math
import re
import unicodedata
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from .errors import ValidationError
from .models import KINDS, PERMISSIONS, ROLES, STATUSES

MAX_CONTENT = 65_536
MAX_METADATA = 65_536
MAX_QUERY = 2_048
MAX_FILE = 20 * 1024 * 1024
MAX_LIMIT = 100
ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:@-]{0,199}$")


def text(value: Any, name: str = "text", *, maximum: int = 2048, empty: bool = False) -> str:
    if not isinstance(value, str):
        raise ValidationError(f"{name} must be a string")
    try:
        value.encode("utf-8", errors="strict")
    except UnicodeError as exc:
        raise ValidationError(f"{name} contains invalid Unicode") from exc
    if not empty and not value.strip():
        raise ValidationError(f"{name} must not be empty")
    if len(value.encode("utf-8")) > maximum:
        raise ValidationError(f"{name} exceeds {maximum} bytes")
    return value


def identifier(value: Any, name: str = "id") -> str:
    value = text(value, name, maximum=200)
    if not ID_RE.fullmatch(value):
        raise ValidationError(f"{name} contains invalid characters")
    return value


def legacy_identifier(value: Any) -> str:
    if isinstance(value, bool) or value is None or not isinstance(value, (str, int)):
        raise ValidationError("legacy ID must be a string or integer")
    value = text(str(value), "legacy ID", maximum=200)
    if any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise ValidationError("legacy ID contains a control character")
    return value


def choice(value: Any, allowed: Any, name: str) -> str:
    if not isinstance(value, str) or value not in allowed:
        raise ValidationError(f"invalid {name}")
    return value


def kind(value: Any) -> str:
    return choice(value, KINDS, "kind")


def status(value: Any) -> str:
    return choice(value, STATUSES, "status")


def role(value: Any) -> str:
    return choice(value, ROLES, "role")


def permissions(value: Any) -> list[str]:
    if not isinstance(value, (list, tuple, set)):
        raise ValidationError("permissions must be a list")
    for item in value:
        choice(item, PERMISSIONS, "permission")
    if len(value) > len(PERMISSIONS):
        raise ValidationError("too many permissions")
    return sorted(set(value))


def confidence(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValidationError("confidence must be a finite number between 0 and 1")
    if not 0 <= value <= 1:
        raise ValidationError("confidence must be between 0 and 1")
    return float(value)


def timestamp(value: Any, name: str = "timestamp", *, allow_none: bool = True) -> str | None:
    if value is None and allow_none:
        return None
    value = text(value, name, maximum=64)
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            raise ValueError("missing timezone")
        parsed.utcoffset()
    except (ValueError, TypeError) as exc:
        raise ValidationError(f"{name} must be an ISO-8601 timestamp with timezone") from exc
    return parsed.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def iso_date(value: str) -> bool:
    try:
        date.fromisoformat(value)
        return True
    except ValueError:
        return False


def metadata(value: Any) -> dict:
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ValidationError("metadata must be an object")

    def check(item: Any, depth: int = 0) -> None:
        if depth > 12:
            raise ValidationError("metadata nesting exceeds 12 levels")
        if isinstance(item, dict):
            if len(item) > 1000:
                raise ValidationError("metadata contains too many keys")
            for key, child in item.items():
                if not isinstance(key, str):
                    raise ValidationError("metadata keys must be strings")
                text(key, "metadata key", maximum=256)
                check(child, depth + 1)
        elif isinstance(item, (list, tuple)):
            if len(item) > 1000:
                raise ValidationError("metadata contains too many items")
            for child in item:
                check(child, depth + 1)
        elif isinstance(item, str):
            text(item, "metadata value", maximum=MAX_METADATA, empty=True)
        elif item is None or isinstance(item, (bool, int)):
            pass
        elif isinstance(item, float):
            if not math.isfinite(item):
                raise ValidationError("metadata cannot contain non-finite numbers")
        else:
            raise ValidationError("metadata contains a non-JSON value")

    check(value)
    try:
        encoded = json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    except (TypeError, ValueError) as exc:
        raise ValidationError("metadata must be JSON serializable") from exc
    if len(encoded.encode("utf-8")) > MAX_METADATA:
        raise ValidationError(f"metadata exceeds {MAX_METADATA} bytes")
    return json.loads(encoded)


def limit(value: Any, default: int = 20) -> int:
    if value is None:
        return default
    if isinstance(value, bool) or not isinstance(value, int) or value < 1 or value > MAX_LIMIT:
        raise ValidationError(f"limit must be between 1 and {MAX_LIMIT}")
    return value


def normalize(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).split()).casefold()


def tokens(value: str) -> list[str]:
    return list(dict.fromkeys(re.findall(r"[^\W_]+", normalize(value), flags=re.UNICODE)))


def safe_path(path: Any, base_dir: Any = None) -> Path:
    value = text(str(path), "path", maximum=4096)
    candidate = Path(value).expanduser()
    if base_dir is not None:
        root = Path(base_dir).expanduser().resolve()
        candidate = (
            (root / candidate).resolve() if not candidate.is_absolute() else candidate.resolve()
        )
        try:
            candidate.relative_to(root)
        except ValueError as exc:
            raise ValidationError("path is outside the allowed directory") from exc
    return candidate.resolve()


def json_file(path: Any, base_dir: Any = None) -> Any:
    path = safe_path(path, base_dir)
    try:
        with path.open("rb") as handle:
            raw = handle.read(MAX_FILE + 1)
    except OSError as exc:
        raise ValidationError("cannot read input file") from exc
    if len(raw) > MAX_FILE:
        raise ValidationError(f"file exceeds {MAX_FILE} bytes")
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_pairs)
    except (UnicodeError, json.JSONDecodeError, ValueError) as exc:
        raise ValidationError("invalid UTF-8 JSON or duplicate object key") from exc


def _unique_pairs(pairs: list[tuple[str, Any]]) -> dict:
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError("duplicate key")
        out[key] = value
    return out
