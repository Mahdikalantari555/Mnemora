"""MCP stdio server using the official Python SDK; stdout is protocol-only."""

import asyncio
import json
import logging
from typing import Any

from mnemora.core.errors import MnemoraError
from mnemora.service import MemoryService

TOOLS: dict[str, tuple[str, dict[str, Any], list[str]]] = {
    "memory_search": (
        "Search memories lexically or with explicitly configured semantic retrieval.",
        {
            "query": {"type": "string"},
            "namespace_id": {"type": "string", "default": "default"},
            "limit": {"type": "integer", "minimum": 1, "maximum": 100},
            "status": {"type": "string"},
            "kind": {"type": "string"},
            "source_type": {"type": "string"},
            "source_ref": {"type": "string"},
            "actor_id": {"type": "string"},
            "include_archived": {"type": "boolean"},
            "since": {"type": "string"},
            "until": {"type": "string"},
            "mode": {"type": "string", "enum": ["lexical", "hybrid"]},
        },
        ["query"],
    ),
    "memory_read": (
        "Read a memory and its provenance.",
        {"memory_id": {"type": "string"}},
        ["memory_id"],
    ),
    "memory_append": (
        "Append an observation; actor identity is derived from the session.",
        {
            "namespace_id": {"type": "string", "default": "default"},
            "content": {"type": "string"},
            "kind": {
                "type": "string",
                "enum": [
                    "observation",
                    "fact",
                    "entity",
                    "relation",
                    "preference",
                    "event",
                    "note",
                ],
            },
            "source_type": {"type": "string"},
            "source_ref": {"type": "string"},
            "metadata": {"type": "object"},
            "dedupe_key": {"type": "string"},
            "valid_time": {"type": "string"},
            "confidence": {"type": "number", "minimum": 0, "maximum": 1},
            "locale": {"type": "string"},
        },
        ["content"],
    ),
    "memory_propose_relation": (
        "Propose a relation between existing entities; does not promote it.",
        {
            "namespace_id": {"type": "string"},
            "source_id": {"type": "string"},
            "target_id": {"type": "string"},
            "relation_type": {"type": "string"},
            "evidence": {"type": "object"},
        },
        ["namespace_id", "source_id", "target_id", "relation_type"],
    ),
    "memory_report_conflict": (
        "Report competing claims without overwriting either memory.",
        {
            "namespace_id": {"type": "string"},
            "left_id": {"type": "string"},
            "right_id": {"type": "string"},
            "reason": {"type": "string"},
        },
        ["namespace_id", "left_id", "right_id", "reason"],
    ),
    "memory_list_recent": (
        "List recent memories in a granted namespace.",
        {
            "namespace_id": {"type": "string", "default": "default"},
            "limit": {"type": "integer", "minimum": 1, "maximum": 100},
            "status": {"type": "string"},
            "kind": {"type": "string"},
            "include_archived": {"type": "boolean"},
        },
        [],
    ),
    "memory_get_status": ("Get storage, FTS and optional adapter capability health.", {}, []),
    "memory_get_audit": (
        "Get filtered audit records (curator/owner).",
        {
            "namespace_id": {"type": "string"},
            "limit": {"type": "integer", "minimum": 1, "maximum": 100},
        },
        [],
    ),
    "memory_review": (
        "Review a memory, relation or proposal (curator/owner).",
        {
            "target_id": {"type": "string"},
            "status": {
                "type": "string",
                "enum": ["pending", "accepted", "rejected", "superseded", "archived"],
            },
            "target_type": {"type": "string", "enum": ["memory", "relation", "proposal"]},
            "reason": {"type": "string"},
        },
        ["target_id", "status"],
    ),
    "memory_update": (
        "Owner-only update; previous content remains in provenance history.",
        {
            "memory_id": {"type": "string"},
            "content": {"type": "string"},
            "kind": {"type": "string"},
            "metadata": {"type": "object"},
            "confidence": {"type": "number"},
            "valid_time": {"type": "string"},
            "status": {"type": "string"},
        },
        ["memory_id"],
    ),
    "memory_archive": (
        "Logical retirement (owner or explicitly permitted curator).",
        {"memory_id": {"type": "string"}},
        ["memory_id"],
    ),
    "memory_delete": (
        "Owner-only physical deletion; audit history is retained.",
        {"memory_id": {"type": "string"}},
        ["memory_id"],
    ),
    "memory_export": (
        "Owner-only namespace-filtered export.",
        {
            "namespace_id": {"type": "string"},
            "format": {"type": "string", "enum": ["mnemora", "cortexkg"]},
        },
        [],
    ),
    "memory_graph": (
        "Read-only graph projection for a granted namespace.",
        {"namespace_id": {"type": "string", "default": "default"}},
        [],
    ),
    "memory_list_entities": (
        "List entities in a granted namespace.",
        {"namespace_id": {"type": "string", "default": "default"}},
        [],
    ),
    "agent_list": ("Owner-only principal list; never includes secrets.", {}, []),
    "agent_create": (
        "Owner-only agent and credential provisioning; token returned once.",
        {
            "name": {"type": "string"},
            "role": {"type": "string", "enum": ["reader", "writer", "curator", "owner"]},
            "namespace_id": {"type": "string"},
            "permissions": {"type": "array", "items": {"type": "string"}},
            "expires_at": {"type": "string"},
        },
        ["name"],
    ),
    "agent_revoke": (
        "Owner-only revocation of a principal and all credentials.",
        {"agent_id": {"type": "string"}},
        ["agent_id"],
    ),
    "grant_set": (
        "Owner-only namespace grant; ordinary agents cannot escalate.",
        {
            "agent_id": {"type": "string"},
            "namespace_id": {"type": "string"},
            "role": {"type": "string", "enum": ["reader", "writer", "curator"]},
            "permissions": {"type": "array", "items": {"type": "string"}},
        },
        ["agent_id", "namespace_id"],
    ),
}


def _dispatch(service: MemoryService, name: str, arguments: dict, correlation: str | None = None):
    if name == "memory_search":
        args = dict(arguments)
        if "limit" in args:
            args["limit_value"] = args.pop("limit")
        if "status" in args:
            args["status_value"] = args.pop("status")
        if "kind" in args:
            args["kind_value"] = args.pop("kind")
        return service.search(**args)
    if name == "memory_read":
        return service.read(**arguments)
    if name == "memory_append":
        args = dict(arguments)
        if "kind" in args:
            args["kind_value"] = args.pop("kind")
        if "metadata" in args:
            args["metadata_value"] = args.pop("metadata")
        if "confidence" in args:
            args["confidence_value"] = args.pop("confidence")
        return service.append(**args, correlation_id=correlation)
    if name == "memory_propose_relation":
        return service.propose_relation(**arguments, correlation_id=correlation)
    if name == "memory_report_conflict":
        return service.report_conflict(**arguments, correlation_id=correlation)
    if name == "memory_list_recent":
        args = dict(arguments)
        if "limit" in args:
            args["limit_value"] = args.pop("limit")
        if "status" in args:
            args["status_value"] = args.pop("status")
        if "kind" in args:
            args["kind_value"] = args.pop("kind")
        return service.list_recent(**args)
    if name == "memory_get_status":
        return service.status()
    if name == "memory_get_audit":
        args = dict(arguments)
        if "limit" in args:
            args["limit_value"] = args.pop("limit")
        return service.audit(**args)
    if name == "memory_review":
        args = dict(arguments)
        if "status" in args:
            args["target_status"] = args.pop("status")
        return service.review(**args, correlation_id=correlation)
    if name == "memory_update":
        args = dict(arguments)
        for old, new in (
            ("kind", "kind_value"),
            ("metadata", "metadata_value"),
            ("confidence", "confidence_value"),
            ("status", "target_status"),
        ):
            if old in args:
                args[new] = args.pop(old)
        return service.update(**args, correlation_id=correlation)
    if name == "memory_archive":
        return service.archive(**arguments, correlation_id=correlation)
    if name == "memory_delete":
        return service.delete(**arguments, correlation_id=correlation)
    if name == "memory_export":
        return service.export(**arguments)
    if name == "memory_graph":
        return service.graph(**arguments)
    if name == "memory_list_entities":
        return service.list_entities(**arguments)
    if name == "agent_list":
        return service.agent_list()
    if name == "agent_create":
        args = dict(arguments)
        if "role" in args:
            args["role_name"] = args.pop("role")
        if "permissions" in args:
            args["permissions_list"] = args.pop("permissions")
        return service.agent_create(**args, correlation_id=correlation)
    if name == "agent_revoke":
        return service.agent_revoke(**arguments, correlation_id=correlation)
    if name == "grant_set":
        args = dict(arguments)
        if "role" in args:
            args["role_name"] = args.pop("role")
        if "permissions" in args:
            args["permissions_list"] = args.pop("permissions")
        return service.grant_set(**args, correlation_id=correlation)
    raise ValueError("unknown tool")


def build_server(service: MemoryService):
    try:
        from mcp.server import Server
        from mcp.types import CallToolResult, TextContent, Tool
    except ImportError as exc:
        raise RuntimeError("MCP is optional; install with pip install 'mnemora[mcp]'") from exc

    server = Server("mnemora", version="0.1.0")

    @server.list_tools()
    async def list_tools():
        return [
            Tool(
                name=name,
                description=description,
                inputSchema={
                    "type": "object",
                    "properties": properties,
                    "required": required,
                    "additionalProperties": False,
                },
            )
            for name, (description, properties, required) in TOOLS.items()
        ]

    @server.call_tool()
    async def call_tool(name: str, arguments: dict):
        if name not in TOOLS:
            return CallToolResult(
                content=[TextContent(type="text", text="unknown tool")], isError=True
            )
        allowed = TOOLS[name][1]
        if not isinstance(arguments, dict) or set(arguments) - set(allowed):
            return CallToolResult(
                content=[
                    TextContent(
                        type="text",
                        text=json.dumps(
                            {"code": "validation_error", "message": "unknown or forbidden argument"}
                        ),
                    )
                ],
                isError=True,
            )
        try:
            try:
                correlation = str(server.request_context.request_id)
            except LookupError:
                correlation = None
            result = await asyncio.to_thread(_dispatch, service, name, arguments, correlation)
            return CallToolResult(
                content=[
                    TextContent(
                        type="text", text=json.dumps(result, ensure_ascii=False, allow_nan=False)
                    )
                ],
                isError=False,
            )
        except MnemoraError as exc:
            return CallToolResult(
                content=[
                    TextContent(
                        type="text",
                        text=json.dumps(
                            {"code": exc.code, "message": str(exc)}, ensure_ascii=False
                        ),
                    )
                ],
                isError=True,
            )
        except (TypeError, ValueError):
            return CallToolResult(
                content=[
                    TextContent(
                        type="text",
                        text=json.dumps(
                            {"code": "validation_error", "message": "invalid arguments"}
                        ),
                    )
                ],
                isError=True,
            )
        except Exception as exc:
            logging.error("MCP tool %s failed (%s)", name, type(exc).__name__)
            return CallToolResult(
                content=[
                    TextContent(
                        type="text",
                        text=json.dumps(
                            {"code": "internal_error", "message": "internal server error"}
                        ),
                    )
                ],
                isError=True,
            )

    return server


async def serve(service: MemoryService):
    try:
        from mcp.server.stdio import stdio_server
    except ImportError as exc:
        raise RuntimeError("MCP is optional; install with pip install 'mnemora[mcp]'") from exc
    logging.basicConfig(level=logging.WARNING, stream=__import__("sys").stderr)
    server = build_server(service)
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


def run(service: MemoryService):
    asyncio.run(serve(service))
