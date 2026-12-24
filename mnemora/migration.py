"""CortexKG node-link and native Mnemora interchange; no NetworkX dependency."""

import hashlib
import json
from typing import Any
from uuid import NAMESPACE_URL, uuid5

from .core.errors import ValidationError
from .core.models import SCHEMA_VERSION, utc_now
from .core.validation import (
    MAX_FILE,
    identifier,
    kind,
    legacy_identifier,
    metadata,
    safe_path,
    status,
    text,
    timestamp,
)
from .storage.sqlite import decode, encode

LEGACY_STATUS = {
    "unreviewed": "pending",
    "confirmed": "accepted",
    "pending": "pending",
    "accepted": "accepted",
    "rejected": "rejected",
    "superseded": "superseded",
    "archived": "archived",
}


def _unique(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError("duplicate key")
        out[key] = value
    return out


def read_source(path, base_dir=None):
    path = safe_path(path, base_dir)
    try:
        with path.open("rb") as handle:
            raw = handle.read(MAX_FILE + 1)
    except OSError as exc:
        raise ValidationError("cannot read import source") from exc
    if len(raw) > MAX_FILE:
        raise ValidationError(f"import source exceeds {MAX_FILE} bytes")
    try:
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
    except (UnicodeError, json.JSONDecodeError, ValueError) as exc:
        raise ValidationError("invalid UTF-8 JSON or duplicate object key") from exc
    return value, hashlib.sha256(raw).hexdigest(), path


def _source_time(value):
    if value is None:
        return None
    try:
        return timestamp(value, "source timestamp")
    except ValidationError:
        return None


def inspect(data: Any, *, source_sha256: str, namespace_id="default", batch_id=None) -> dict:
    if not isinstance(data, dict):
        raise ValidationError("import root must be an object")
    namespace_id = identifier(namespace_id, "namespace ID")
    batch_id = identifier(batch_id, "batch ID") if batch_id else source_sha256
    if data.get("format") == "mnemora.memory":
        if data.get("schema_version") != SCHEMA_VERSION:
            raise ValidationError("unsupported Mnemora export schema")
        return {
            "format": "mnemora",
            "schema_version": SCHEMA_VERSION,
            "batch_id": batch_id,
            "source_sha256": source_sha256,
            "namespace_id": namespace_id,
            "data": data,
            "report": {
                "imported": [],
                "skipped": [],
                "transformed": [],
                "rejected": [],
                "loss_report": [],
            },
        }
    if not isinstance(data.get("nodes"), list):
        raise ValidationError("CortexKG graph must contain a nodes array")
    edges = data.get("links", data.get("edges", []))
    if not isinstance(edges, list):
        raise ValidationError("CortexKG graph links/edges must be an array")
    nodes = []
    parsed_edges = []
    seen = set()
    report: dict[str, Any] = {
        "imported": [],
        "skipped": [],
        "transformed": [],
        "rejected": [],
        "loss_report": [],
    }
    for index, node in enumerate(data["nodes"]):
        if not isinstance(node, dict) or "id" not in node:
            report["rejected"].append(
                {"type": "node", "index": index, "reason": "node must have an id"}
            )
            continue
        try:
            node_id = legacy_identifier(node["id"])
        except ValidationError:
            report["rejected"].append({"type": "node", "index": index, "reason": "invalid node ID"})
            continue
        if node_id in seen:
            report["rejected"].append(
                {"type": "node", "index": index, "id": node_id, "reason": "duplicate node ID"}
            )
            continue
        seen.add(node_id)
        raw_status = node.get("status", "unreviewed")
        mapped_status = (
            LEGACY_STATUS.get(raw_status, "pending") if isinstance(raw_status, str) else "pending"
        )
        if not isinstance(raw_status, str) or raw_status not in LEGACY_STATUS:
            report["transformed"].append(
                {
                    "type": "node",
                    "id": node_id,
                    "field": "status",
                    "reason": "unknown status preserved in legacy metadata",
                }
            )
        created = _source_time(node.get("created_at"))
        updated = _source_time(node.get("updated_at"))
        if node.get("created_at") is not None and created is None:
            report["transformed"].append(
                {
                    "type": "node",
                    "id": node_id,
                    "field": "created_at",
                    "reason": "invalid source timestamp preserved in legacy metadata",
                }
            )
        if node.get("updated_at") is not None and updated is None:
            report["transformed"].append(
                {
                    "type": "node",
                    "id": node_id,
                    "field": "updated_at",
                    "reason": "invalid source timestamp preserved in legacy metadata",
                }
            )
        label = node.get("label", node_id)
        if not isinstance(label, str):
            label = str(label)
        label = text(label, "node label", maximum=65536)
        entity_type = node.get("entity_type", node.get("type", "unknown"))
        if not isinstance(entity_type, str):
            entity_type = str(entity_type)
        entity_type = text(entity_type, "entity type", maximum=128)
        mention = node.get("mention_count", 1)
        if isinstance(mention, bool) or not isinstance(mention, int) or mention < 0:
            mention = 1
            report["transformed"].append(
                {
                    "type": "node",
                    "id": node_id,
                    "field": "mention_count",
                    "reason": "invalid count preserved in legacy metadata",
                }
            )
        aliases = node.get("aliases", [])
        if not isinstance(aliases, list):
            aliases = []
            report["transformed"].append(
                {
                    "type": "node",
                    "id": node_id,
                    "field": "aliases",
                    "reason": "invalid aliases preserved in legacy metadata",
                }
            )
        elif any(
            not isinstance(alias, str)
            or not alias.strip()
            or len(alias.encode("utf-8", errors="replace")) > 256
            for alias in aliases
        ):
            aliases = [
                alias
                for alias in aliases
                if isinstance(alias, str)
                and alias.strip()
                and len(alias.encode("utf-8", errors="replace")) <= 256
            ]
            report["transformed"].append(
                {
                    "type": "node",
                    "id": node_id,
                    "field": "aliases",
                    "reason": "invalid alias values preserved in legacy metadata",
                }
            )
        try:
            meta = metadata(
                {
                    "legacy": node,
                    "legacy_id": node_id,
                    "legacy_id_type": type(node["id"]).__name__,
                    "mention_count": mention,
                }
            )
        except ValidationError:
            report["rejected"].append(
                {"type": "node", "id": node_id, "reason": "metadata exceeds safe bounds"}
            )
            continue
        nodes.append(
            {
                "id": node_id,
                "label": label,
                "entity_type": entity_type,
                "aliases": aliases,
                "status": mapped_status,
                "created_at": created,
                "updated_at": updated,
                "mention_count": mention,
                "metadata": meta,
            }
        )
    for index, edge in enumerate(edges):
        if not isinstance(edge, dict) or "source" not in edge or "target" not in edge:
            report["rejected"].append(
                {"type": "edge", "index": index, "reason": "edge must have source and target"}
            )
            continue
        try:
            source = legacy_identifier(edge["source"])
            target = legacy_identifier(edge["target"])
        except ValidationError:
            report["rejected"].append(
                {"type": "edge", "index": index, "reason": "invalid endpoint"}
            )
            continue
        if source not in seen or target not in seen:
            report["rejected"].append(
                {
                    "type": "edge",
                    "index": index,
                    "source": source,
                    "target": target,
                    "reason": "dangling endpoint",
                }
            )
            continue
        relation = edge.get("label", edge.get("relation", edge.get("type", "related_to")))
        if not isinstance(relation, str):
            relation = str(relation)
        relation = text(relation, "edge label", maximum=128)
        edge_id = edge.get("id", edge.get("key"))
        if edge_id is not None:
            edge_id = legacy_identifier(edge_id)
        try:
            edge_meta = metadata({"legacy": edge, "legacy_edge_index": index})
        except ValidationError:
            report["rejected"].append(
                {"type": "edge", "index": index, "reason": "metadata exceeds safe bounds"}
            )
            continue
        raw_edge_status = edge.get("status")
        parsed_edges.append(
            {
                "index": index,
                "id": edge_id,
                "source": source,
                "target": target,
                "relation": relation,
                "status": LEGACY_STATUS.get(raw_edge_status, "pending")
                if isinstance(raw_edge_status, str)
                else "pending",
                "created_at": _source_time(edge.get("created_at")),
                "updated_at": _source_time(edge.get("updated_at")),
                "metadata": edge_meta,
            }
        )
    if data.get("graph"):
        report["graph_metadata"] = metadata(data["graph"])
    report["loss_report"] = [dict(item) for item in report["rejected"]]
    return {
        "format": "cortexkg",
        "schema_version": SCHEMA_VERSION,
        "batch_id": batch_id,
        "source_sha256": source_sha256,
        "namespace_id": namespace_id,
        "nodes": nodes,
        "edges": parsed_edges,
        "graph": data.get("graph", {}),
        "report": report,
    }


def apply(service, conn, plan, *, dry_run=False, source_ref=None) -> dict:
    report = plan["report"]
    if plan["format"] == "mnemora":
        return _apply_native(service, conn, plan, dry_run=dry_run, source_ref=source_ref)
    if dry_run:
        report["imported"] = [{"type": "node", "id": n["id"]} for n in plan["nodes"]] + [
            {"type": "edge", "index": e["index"]} for e in plan["edges"]
        ]
        return report
    namespace = plan["namespace_id"]
    for node in plan["nodes"]:
        memory_id = str(
            uuid5(NAMESPACE_URL, f"mnemora:legacy:{plan['batch_id']}:{namespace}:{node['id']}")
        )
        existing = conn.execute("SELECT 1 FROM memories WHERE memory_id=?", (memory_id,)).fetchone()
        if existing:
            report["skipped"].append(
                {"type": "node", "id": node["id"], "reason": "already imported"}
            )
            continue
        now = utc_now()
        provenance = {
            "source_type": "legacy_cortexkg",
            "source_ref": source_ref,
            "adapter": "cortexkg-import-1",
            "parser_version": "cortexkg-import-1",
            "ingested_at": now,
            "source_created_at": node["created_at"],
            "source_updated_at": node["updated_at"],
            "import_batch_id": plan["batch_id"],
            "original_actor": node["metadata"]["legacy"].get("actor_id"),
        }
        conn.execute(
            "INSERT INTO memories(memory_id,namespace_id,kind,content,normalized_content,status,confidence,source_type,source_ref,actor_id,created_at,updated_at,valid_time,metadata,dedupe_key,provenance,mention_count,source_created_at,source_updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                memory_id,
                namespace,
                "entity",
                node["label"],
                node["label"].casefold(),
                node["status"],
                None,
                "legacy_cortexkg",
                source_ref,
                service.actor.principal_id,
                now,
                now,
                None,
                encode(node["metadata"]),
                f"legacy:{plan['batch_id']}:{node['id']}",
                encode(provenance),
                node["mention_count"],
                node["created_at"],
                node["updated_at"],
            ),
        )
        service._entity_create(
            conn,
            namespace,
            memory_id,
            node["label"],
            node["entity_type"],
            node["aliases"],
            provenance,
            node["status"],
            entity_id=node["id"],
        )
        service._sync_fts(
            conn,
            memory_id,
            namespace,
            node["label"],
            node["label"].casefold(),
            [node["id"], node["label"], *node["aliases"]],
        )
        report["imported"].append({"type": "node", "id": node["id"], "memory_id": memory_id})
    for edge in plan["edges"]:
        relation_id = str(
            uuid5(
                NAMESPACE_URL,
                f"mnemora:legacy-edge:{plan['batch_id']}:{namespace}:{edge['index']}:{edge['id']}",
            )
        )
        if conn.execute("SELECT 1 FROM relations WHERE relation_id=?", (relation_id,)).fetchone():
            report["skipped"].append(
                {"type": "edge", "index": edge["index"], "reason": "already imported"}
            )
            continue
        provenance = {
            "source_type": "legacy_cortexkg",
            "source_ref": source_ref,
            "adapter": "cortexkg-import-1",
            "import_batch_id": plan["batch_id"],
            "source_created_at": edge["created_at"],
            "source_updated_at": edge["updated_at"],
            "legacy": edge["metadata"],
        }
        service._relation_create(
            conn,
            namespace,
            edge["source"],
            edge["target"],
            edge["relation"],
            None,
            provenance,
            edge["status"],
            relation_id=relation_id,
            legacy_id=edge["id"],
        )
        report["imported"].append(
            {"type": "edge", "index": edge["index"], "relation_id": relation_id}
        )
    return report


def _apply_native(service, conn, plan, *, dry_run, source_ref):
    data = plan["data"]
    report = plan["report"]
    for key in ("memories", "entities", "relations", "proposals", "imports"):
        if key in data and not isinstance(data[key], list):
            raise ValidationError(f"native {key} must be an array")
    for item in data.get("memories", []):
        if not isinstance(item, dict) or item.get("namespace_id") != plan["namespace_id"]:
            report["rejected"].append(
                {"type": "memory", "reason": "namespace mismatch or malformed record"}
            )
            continue
        memory_id = identifier(item.get("memory_id"), "memory ID")
        content = text(item.get("content"), "content", maximum=65536)
        kind(item.get("kind"))
        status(item.get("status"))
        meta = metadata(item.get("metadata", {}))
        provenance = metadata(item.get("provenance", {}))
        if dry_run:
            report["imported"].append({"type": "memory", "id": memory_id})
            continue
        existing = conn.execute("SELECT * FROM memories WHERE memory_id=?", (memory_id,)).fetchone()
        if existing:
            if existing["content"] == content and existing["namespace_id"] == plan["namespace_id"]:
                report["skipped"].append(
                    {"type": "memory", "id": memory_id, "reason": "already present"}
                )
            else:
                report["rejected"].append(
                    {
                        "type": "memory",
                        "id": memory_id,
                        "reason": "ID conflicts with existing content",
                    }
                )
            continue
        now = utc_now()
        provenance = {
            **provenance,
            "import_batch_id": plan["batch_id"],
            "source_ref": source_ref or provenance.get("source_ref"),
            "original_actor": item.get("actor_id", provenance.get("original_actor")),
        }
        conn.execute(
            "INSERT INTO memories(memory_id,namespace_id,kind,content,normalized_content,status,confidence,source_type,source_ref,actor_id,created_at,updated_at,valid_time,metadata,dedupe_key,provenance,mention_count,source_created_at,source_updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                memory_id,
                plan["namespace_id"],
                item["kind"],
                content,
                item.get("normalized_content", content.casefold()),
                item["status"],
                item.get("confidence"),
                item.get("source_type", "import"),
                item.get("source_ref"),
                service.actor.principal_id,
                item.get("created_at", now),
                item.get("updated_at", now),
                item.get("valid_time"),
                encode(meta),
                item.get("dedupe_key"),
                encode(provenance),
                item.get("mention_count", 1),
                item.get("source_created_at"),
                item.get("source_updated_at"),
            ),
        )
        service._sync_fts(
            conn,
            memory_id,
            plan["namespace_id"],
            content,
            item.get("normalized_content", content.casefold()),
            [],
        )
        report["imported"].append({"type": "memory", "id": memory_id})
    for item in data.get("entities", []):
        if not isinstance(item, dict) or item.get("namespace_id") != plan["namespace_id"]:
            report["rejected"].append(
                {"type": "entity", "reason": "namespace mismatch or malformed record"}
            )
            continue
        entity_id = legacy_identifier(item.get("entity_id"))
        if dry_run:
            report["imported"].append({"type": "entity", "id": entity_id})
            continue
        existing = conn.execute(
            "SELECT 1 FROM entities WHERE namespace_id=? AND entity_id=?",
            (plan["namespace_id"], entity_id),
        ).fetchone()
        if existing:
            report["skipped"].append(
                {"type": "entity", "id": entity_id, "reason": "already present"}
            )
            continue
        service._entity_create(
            conn,
            plan["namespace_id"],
            item.get("memory_id"),
            item.get("label", entity_id),
            item.get("entity_type", "unknown"),
            item.get("aliases", []),
            metadata(item.get("provenance", {})),
            item.get("status", "pending"),
            entity_id=entity_id,
        )
        report["imported"].append({"type": "entity", "id": entity_id})
    for item in data.get("relations", []):
        if not isinstance(item, dict) or item.get("namespace_id") != plan["namespace_id"]:
            report["rejected"].append(
                {"type": "relation", "reason": "namespace mismatch or malformed record"}
            )
            continue
        relation_id = identifier(item.get("relation_id"), "relation ID")
        if dry_run:
            report["imported"].append({"type": "relation", "id": relation_id})
            continue
        if conn.execute("SELECT 1 FROM relations WHERE relation_id=?", (relation_id,)).fetchone():
            report["skipped"].append(
                {"type": "relation", "id": relation_id, "reason": "already present"}
            )
            continue
        service._relation_create(
            conn,
            plan["namespace_id"],
            item.get("source_id"),
            item.get("target_id"),
            item.get("relation_type"),
            item.get("memory_id"),
            metadata(item.get("provenance", {})),
            item.get("status", "pending"),
            item.get("confidence"),
            relation_id=relation_id,
            legacy_id=item.get("legacy_id"),
        )
        report["imported"].append({"type": "relation", "id": relation_id})
    for item in data.get("proposals", []):
        if not isinstance(item, dict) or item.get("namespace_id") != plan["namespace_id"]:
            report["rejected"].append(
                {"type": "proposal", "reason": "namespace mismatch or malformed record"}
            )
            continue
        proposal_id = identifier(item.get("proposal_id"), "proposal ID")
        if dry_run:
            report["imported"].append({"type": "proposal", "id": proposal_id})
            continue
        if conn.execute("SELECT 1 FROM proposals WHERE proposal_id=?", (proposal_id,)).fetchone():
            report["skipped"].append(
                {"type": "proposal", "id": proposal_id, "reason": "already present"}
            )
            continue
        conn.execute(
            "INSERT INTO proposals(proposal_id,namespace_id,kind,left_id,right_id,relation_id,actor_id,status,evidence,created_at,resolved_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (
                proposal_id,
                plan["namespace_id"],
                item.get("kind", "extraction"),
                item.get("left_id"),
                item.get("right_id"),
                item.get("relation_id"),
                service.actor.principal_id,
                item.get("status", "pending"),
                encode(metadata(item.get("evidence", {}))),
                item.get("created_at", utc_now()),
                item.get("resolved_at"),
            ),
        )
        report["imported"].append({"type": "proposal", "id": proposal_id})
    for item in data.get("imports", []):
        if not isinstance(item, dict) or item.get("namespace_id") != plan["namespace_id"]:
            continue
        batch_id = identifier(item.get("batch_id"), "batch ID")
        if dry_run:
            continue
        if conn.execute("SELECT 1 FROM imports WHERE batch_id=?", (batch_id,)).fetchone():
            continue
        conn.execute(
            "INSERT INTO imports(batch_id,namespace_id,source_sha256,format,report,applied_at,actor_id) VALUES (?,?,?,?,?,?,?)",
            (
                batch_id,
                plan["namespace_id"],
                item.get("source_sha256", "unknown"),
                item.get("format", "legacy"),
                encode(metadata(item.get("report", {}))),
                item.get("applied_at", utc_now()),
                service.actor.principal_id,
            ),
        )
    report["loss_report"] = [dict(item) for item in report["rejected"]]
    return report


def export_data(service, conn, namespace_ids, *, format="mnemora", include_audit=False):
    if format not in {"mnemora", "cortexkg"}:
        raise ValidationError("export format must be mnemora or cortexkg")
    namespaces = [
        {
            **dict(row),
            "trusted_ingestion": bool(row["trusted_ingestion"]),
            "curator_archive": bool(row["curator_archive"]),
        }
        for row in conn.execute("SELECT * FROM namespaces ORDER BY namespace_id")
        if row["namespace_id"] in namespace_ids
    ]
    memories = [
        service._memory(row)
        for row in conn.execute("SELECT * FROM memories ORDER BY namespace_id,created_at,memory_id")
        if row["namespace_id"] in namespace_ids
    ]
    entities = [
        service._entity(row)
        for row in conn.execute("SELECT * FROM entities ORDER BY namespace_id,entity_id")
        if row["namespace_id"] in namespace_ids
    ]
    relations = [
        service._relation(row)
        for row in conn.execute("SELECT * FROM relations ORDER BY namespace_id,relation_id")
        if row["namespace_id"] in namespace_ids
    ]
    proposals = [
        service._proposal(row)
        for row in conn.execute(
            "SELECT * FROM proposals ORDER BY namespace_id,created_at,proposal_id"
        )
        if row["namespace_id"] in namespace_ids
    ]
    if format == "cortexkg":
        nodes = []
        for entity in entities:
            legacy = (
                entity["provenance"].get("legacy", {})
                if isinstance(entity["provenance"], dict)
                else {}
            )
            if entity.get("memory_id"):
                row = conn.execute(
                    "SELECT metadata FROM memories WHERE memory_id=?", (entity["memory_id"],)
                ).fetchone()
                if row:
                    legacy = {**decode(row["metadata"], {}).get("legacy", {}), **legacy}
            node = {
                **legacy,
                "id": entity["entity_id"],
                "label": entity["label"],
                "entity_type": entity["entity_type"],
                "status": legacy.get("status", entity["status"]),
            }
            if entity["provenance"].get("source_type") == "legacy_cortexkg":
                for key in ("created_at", "updated_at"):
                    if key in legacy:
                        node[key] = legacy[key]
                    else:
                        node.pop(key, None)
            else:
                node.update(created_at=entity["created_at"], updated_at=entity["updated_at"])
            if entity["aliases"]:
                node["aliases"] = entity["aliases"]
            nodes.append(node)
        links = []
        for relation in relations:
            wrapper = (
                relation["provenance"].get("legacy", {})
                if isinstance(relation["provenance"], dict)
                else {}
            )
            legacy = wrapper.get("legacy", wrapper) if isinstance(wrapper, dict) else {}
            edge = {
                **legacy,
                "source": relation["source_id"],
                "target": relation["target_id"],
                "label": relation["relation_type"],
                "status": legacy.get("status", relation["status"]),
            }
            if relation["provenance"].get("source_type") == "legacy_cortexkg":
                for key in ("created_at", "updated_at"):
                    if key in legacy:
                        edge[key] = legacy[key]
                    else:
                        edge.pop(key, None)
            else:
                edge.update(created_at=relation["created_at"], updated_at=relation["updated_at"])
            if relation["legacy_id"] is not None:
                edge["id"] = relation["legacy_id"]
            links.append(edge)
        graph = {}
        for row in conn.execute(
            "SELECT report FROM imports WHERE namespace_id IN ("
            + ",".join("?" for _ in namespace_ids)
            + ") ORDER BY applied_at",
            namespace_ids,
        ):
            graph.update(decode(row["report"], {}).get("graph_metadata", {}))
        return {
            "directed": True,
            "multigraph": False,
            "graph": graph,
            "nodes": nodes,
            "links": links,
        }
    out = {
        "format": "mnemora.memory",
        "schema_version": SCHEMA_VERSION,
        "exported_at": utc_now(),
        "namespaces": namespaces,
        "memories": memories,
        "entities": entities,
        "relations": relations,
        "proposals": proposals,
        "imports": [
            {**dict(row), "report": decode(row["report"], {})}
            for row in conn.execute("SELECT * FROM imports ORDER BY applied_at,batch_id")
            if row["namespace_id"] in namespace_ids
        ],
    }
    if include_audit:
        out["audit"] = [
            dict(row)
            for row in conn.execute("SELECT * FROM audit ORDER BY timestamp,audit_id")
            if row["namespace_id"] in namespace_ids or row["namespace_id"] is None
        ]
    return out
