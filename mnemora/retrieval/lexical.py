"""Deterministic lexical ranking and transparent hybrid fusion."""

import math
import sqlite3
from typing import Any

from mnemora.core.validation import normalize, tokens
from mnemora.storage.sqlite import decode


def _score(text: str, aliases: list[str], query: str, terms: list[str]) -> float:
    normalized = normalize(text)
    all_aliases = [normalize(a) for a in aliases]
    if normalized == normalize(query) or normalize(query) in all_aliases:
        return 100.0
    phrase = normalize(query)
    score = 10.0 if phrase and phrase in normalized else 0.0
    words = set(tokens(normalized))
    for term in terms:
        if term in words:
            score += 2.0
        if any(term in tokens(alias) for alias in all_aliases):
            score += 1.5
    return score


def fts_query(query: str) -> str:
    return " OR ".join('"' + term.replace('"', '""') + '"' for term in tokens(query))


def language_limitation(query: str, languages: list[str]) -> str | None:
    specific = any(character in "پچژگکیۀ" for character in query)
    arabic_script = any(
        0x0600 <= ord(character) <= 0x06FF
        or 0x0750 <= ord(character) <= 0x077F
        or 0x08A0 <= ord(character) <= 0x08FF
        or 0xFB50 <= ord(character) <= 0xFDFF
        or 0xFE70 <= ord(character) <= 0xFEFF
        for character in query
    )
    supported = {str(language).lower().split("-")[0] for language in languages}
    if (
        specific or (arabic_script and not supported.intersection({"ar", "ara"}))
    ) and not supported.intersection({"fa", "per", "fas"}):
        return "model has no validated Persian coverage; lexical search remains available"
    return None


def aliases_for(conn: sqlite3.Connection, memory_id: str) -> list[str]:
    rows = conn.execute(
        "SELECT label,aliases FROM entities WHERE memory_id=?", (memory_id,)
    ).fetchall()
    out = []
    for row in rows:
        out.append(row["label"])
        out.extend(decode(row["aliases"], []))
    return out


def search(
    conn: sqlite3.Connection, *, namespace_id: str, query: str, filters: dict, fts: bool, limit: int
) -> list[dict]:
    terms = tokens(query)
    phrase = normalize(query)
    if not terms and not phrase:
        return []
    fts_scores = {}
    if fts and terms:
        q = fts_query(query)
        if q:
            try:
                for row in conn.execute(
                    "SELECT memory_id, bm25(memory_fts, 0, 0, 8, 2, 4) AS rank FROM memory_fts WHERE memory_fts MATCH ? AND namespace_id=? ORDER BY rank LIMIT ?",
                    (q, namespace_id, min(900, max(limit * 20, 200))),
                ):
                    fts_scores[row["memory_id"]] = float(-row["rank"])
            except sqlite3.OperationalError:
                fts_scores = {}
    where = ["m.namespace_id=?"]
    params: list = [namespace_id]
    if filters.get("status"):
        where.append("m.status=?")
        params.append(filters["status"])
    if filters.get("kind"):
        where.append("m.kind=?")
        params.append(filters["kind"])
    if filters.get("source_type"):
        where.append("m.source_type=?")
        params.append(filters["source_type"])
    if filters.get("source_ref"):
        where.append("m.source_ref=?")
        params.append(filters["source_ref"])
    if filters.get("actor_id"):
        where.append("m.actor_id=?")
        params.append(filters["actor_id"])
    if filters.get("since"):
        where.append("COALESCE(m.valid_time,m.created_at)>=?")
        params.append(filters["since"])
    if filters.get("until"):
        where.append("COALESCE(m.valid_time,m.created_at)<=?")
        params.append(filters["until"])
    if not filters.get("include_archived") and not filters.get("status"):
        where.append("m.status NOT IN ('rejected','archived')")
    candidates = set(fts_scores)
    exact = conn.execute(
        "SELECT memory_id FROM memories WHERE namespace_id=? AND memory_id=?", (namespace_id, query)
    ).fetchone()
    if exact:
        candidates.add(exact["memory_id"])
    for row in conn.execute(
        "SELECT memory_id,label,aliases FROM entities WHERE namespace_id=? AND memory_id IS NOT NULL",
        (namespace_id,),
    ):
        if normalize(row["label"]) == phrase or any(
            normalize(alias) == phrase for alias in decode(row["aliases"], [])
        ):
            candidates.add(row["memory_id"])
    if fts and not candidates and "\u200c" not in query and "\u200d" not in query:
        return []
    if fts and candidates:
        where.append("m.memory_id IN (" + ",".join("?" for _ in candidates) + ")")
        params.extend(sorted(candidates))
    sql = "SELECT m.* FROM memories m WHERE " + " AND ".join(where)
    rows = conn.execute(sql, params).fetchall()
    rows_by_id = {row["memory_id"]: row for row in rows}
    aliases: dict[str, list[str]] = {}
    if rows:
        for row in conn.execute(
            "SELECT memory_id,label,aliases FROM entities WHERE namespace_id=? AND memory_id IS NOT NULL",
            (namespace_id,),
        ):
            if row["memory_id"] in rows_by_id:
                aliases.setdefault(row["memory_id"], []).extend(
                    [row["label"], *decode(row["aliases"], [])]
                )
    results = []
    for memory_id, row in rows_by_id.items():
        exact = memory_id == query or normalize(query) in [
            normalize(a) for a in aliases.get(memory_id, [])
        ]
        fallback = _score(row["normalized_content"], aliases.get(memory_id, []), query, terms)
        if not exact and not fallback and memory_id not in fts_scores:
            continue
        lexical = (1000.0 if exact else 0.0) + fallback
        if memory_id in fts_scores:
            lexical += max(0.0, fts_scores[memory_id])
        results.append(
            {"row": row, "lexical": lexical, "exact": exact, "fts": memory_id in fts_scores}
        )
    results.sort(key=lambda x: (-x["lexical"], x["row"]["created_at"], x["row"]["memory_id"]))
    return results[:limit]


def fuse(lexical: list[dict], semantic: list[dict], *, limit: int, k: int = 60) -> list[dict]:
    ranks: dict[str, dict[str, Any]] = {}
    for channel, items in (("lexical", lexical), ("semantic", semantic)):
        for rank, item in enumerate(items, 1):
            key = item["memory_id"]
            value = ranks.setdefault(
                key,
                {
                    "memory_id": key,
                    "lexical": None,
                    "semantic": None,
                    "rrf": 0.0,
                    "row": item.get("row"),
                },
            )
            value[channel] = item.get("score", item.get("lexical"))
            value["rrf"] += 1 / (k + rank)
            if item.get("row") is not None:
                value["row"] = item["row"]
    return sorted(ranks.values(), key=lambda x: (-x["rrf"], x["memory_id"]))[:limit]


def cosine(left: list[float], right: list[float]) -> float:
    if len(left) != len(right) or not left:
        return 0.0
    a = sum(x * y for x, y in zip(left, right))
    b = math.sqrt(sum(x * x for x in left)) * math.sqrt(sum(y * y for y in right))
    return a / b if b else 0.0
