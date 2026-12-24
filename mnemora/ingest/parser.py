"""Small, language-scoped rules. Unmatched input remains an observation."""

import re
import unicodedata
from dataclasses import asdict, dataclass, field
from typing import Any, Protocol

from mnemora.core.validation import iso_date

PARSER_VERSION = "builtin-1.0"


@dataclass
class Extraction:
    kind: str
    value: Any
    rule_id: str
    parser_version: str
    start: int
    end: int
    evidence: str
    locale: str
    confidence: float | None = None
    confidence_semantics: str = "heuristic"

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class ParseResult:
    extractions: list[Extraction] = field(default_factory=list)
    unresolved: list[str] = field(default_factory=list)
    method: str = PARSER_VERSION

    def to_dict(self) -> dict:
        return {
            "extractions": [e.to_dict() for e in self.extractions],
            "unresolved": self.unresolved,
            "method": self.method,
        }


class Parser(Protocol):
    def parse(self, text: str, locale: str | None = None) -> ParseResult: ...
    def health(self) -> dict: ...


def _digits(value: str) -> str:
    return "".join(str(unicodedata.decimal(c)) if c.isdecimal() else c for c in value)


def _number(value: str) -> int | float:
    value = _digits(value).replace(",", "")
    return float(value) if "." in value else int(value)


def _match(pattern: str, text: str, flags: int = 0):
    return re.finditer(pattern, text, flags)


class BuiltinParser:
    def health(self) -> dict:
        return {
            "available": True,
            "id": PARSER_VERSION,
            "locales": ["en", "fa"],
            "dimensions": ["date", "number", "quantity", "duration", "relation", "entity"],
        }

    def parse(self, text: str, locale: str | None = None) -> ParseResult:
        if locale:
            locale = locale.lower().split("-")[0].split("_")[0]
        result = ParseResult()
        for match in _match(r"\b\d{4}-\d{2}-\d{2}\b", text):
            value = _digits(match.group())
            if iso_date(value):
                result.extractions.append(
                    self._item("date", value, "builtin.date.iso.v1", match, text, "iso")
                )
            else:
                result.unresolved.append("invalid_iso_date")
        for match in _match(
            r"\b(?:amount|number|count)\s*[:=]\s*([-+]?\d[\d,]*(?:\.\d+)?)", text, re.I
        ):
            result.extractions.append(
                self._item(
                    "number", _number(match.group(1)), "en.number.explicit.v1", match, text, "en"
                )
            )
        for match in _match(
            r"\b(\d[\d,]*(?:\.\d+)?)\s*(kg|g|km|m|days?|hours?|minutes?|seconds?|روز|ساعت|دقیقه|ثانیه|کیلوگرم)\b",
            text,
            re.I,
        ):
            raw_unit = match.group(2).lower()
            unit = {
                "days": "day",
                "hours": "hour",
                "minutes": "minute",
                "seconds": "second",
                "روز": "day",
                "ساعت": "hour",
                "دقیقه": "minute",
                "ثانیه": "second",
                "کیلوگرم": "kg",
            }.get(raw_unit, raw_unit)
            if unit in {"day", "hour", "minute", "second"}:
                kind = "duration"
            else:
                kind = "quantity"
            result.extractions.append(
                self._item(
                    kind,
                    {"value": _number(match.group(1)), "unit": unit},
                    "builtin.quantity.v1",
                    match,
                    text,
                    "en" if raw_unit.isascii() else "fa",
                )
            )
        for match in _match(r"(?:مقدار|تعداد|عدد)\s*[:：]\s*([-+]?\d[\d,]*(?:\.\d+)?)", text):
            result.extractions.append(
                self._item(
                    "number", _number(match.group(1)), "fa.number.explicit.v1", match, text, "fa"
                )
            )
        if locale in (None, "en"):
            for pattern, relation in [
                (
                    r"\b([A-Z][\w'-]*(?:\s+[A-Z][\w'-]*){0,2})\s+works\s+at\s+([A-Z][\w'-]*(?:\s+[A-Z][\w'-]*){0,2})\b",
                    "works_at",
                ),
                (
                    r"\b([A-Z][\w'-]*(?:\s+[A-Z][\w'-]*){0,2})\s+knows\s+([A-Z][\w'-]*(?:\s+[A-Z][\w'-]*){0,2})\b",
                    "knows",
                ),
                (
                    r"\b([A-Z][\w'-]*(?:\s+[A-Z][\w'-]*){0,2})\s+lives\s+in\s+([A-Z][\w'-]*(?:\s+[A-Z][\w'-]*){0,2})\b",
                    "lives_in",
                ),
            ]:
                for match in _match(pattern, text):
                    result.extractions.append(
                        self._relation(match, text, relation, "en.relation.v1", "en")
                    )
            for match in _match(r"\bentity\s*:\s*([A-Za-z][\w '-]{0,80})", text, re.I):
                result.extractions.append(
                    self._item(
                        "entity",
                        {"label": match.group(1).strip(), "entity_type": "unknown"},
                        "en.entity.explicit.v1",
                        match,
                        text,
                        "en",
                    )
                )
        if locale in (None, "fa"):
            for match in _match(
                r"([^.!?\n]{1,50}?)\s+در\s+([^.!?\n]{1,50}?)\s+زندگی\s+می[‌\s]?کند", text
            ):
                result.extractions.append(
                    self._relation(match, text, "lives_in", "fa.relation.v1", "fa")
                )
            for match in _match(r"(?:نام|موجودیت)\s*[:：]\s*([^.!?\n]{1,80})", text):
                result.extractions.append(
                    self._item(
                        "entity",
                        {"label": match.group(1).strip(), "entity_type": "unknown"},
                        "fa.entity.explicit.v1",
                        match,
                        text,
                        "fa",
                    )
                )
        if not result.extractions:
            result.unresolved.append("no_supported_pattern")
        return result

    @staticmethod
    def _item(
        kind: str, value: Any, rule_id: str, match: re.Match, text: str, locale: str
    ) -> Extraction:
        return Extraction(
            kind,
            value,
            rule_id,
            PARSER_VERSION,
            match.start(),
            match.end(),
            text[match.start() : match.end()],
            locale,
        )

    @staticmethod
    def _relation(
        match: re.Match, text: str, relation: str, rule_id: str, locale: str
    ) -> Extraction:
        return Extraction(
            "relation",
            {
                "source": match.group(1).strip(),
                "target": match.group(2).strip(),
                "relation_type": relation,
            },
            rule_id,
            PARSER_VERSION,
            match.start(),
            match.end(),
            text[match.start() : match.end()],
            locale,
            0.8,
        )
