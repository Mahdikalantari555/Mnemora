"""Command-line entry point; all mutations route through MemoryService."""

import argparse
import importlib.util
import json
import os
import sys
from pathlib import Path

from . import Database, MemoryService, __version__
from .core.errors import MnemoraError


def default_db():
    return Path(
        os.environ.get(
            "MNEMORA_DB", Path.home() / ".local" / "share" / "mnemora" / "memory.sqlite3"
        )
    )


def service(args):
    db = Database(args.db)
    result = MemoryService(db)
    token = getattr(args, "credential", None) or os.environ.get("MNEMORA_CREDENTIAL")
    if token:
        result = result.for_actor(result.authenticate(token))
    if os.environ.get("MNEMORA_DUCKLING_URL"):
        from .adapters.duckling import DucklingParser

        result.parser = DucklingParser(
            os.environ["MNEMORA_DUCKLING_URL"],
            timeout=float(os.environ.get("MNEMORA_DUCKLING_TIMEOUT", "2")),
        )
    if os.environ.get("MNEMORA_LLM_URL") and os.environ.get("MNEMORA_LLM_MODEL"):
        from .adapters.llm import LLMExtractor

        result.extractor = LLMExtractor(
            os.environ["MNEMORA_LLM_URL"],
            os.environ["MNEMORA_LLM_MODEL"],
            api_key=os.environ.get("MNEMORA_LLM_API_KEY"),
        )
    if os.environ.get("MNEMORA_MODEL_ID") and os.environ.get("MNEMORA_MODEL_REVISION"):
        from .adapters.onnx import ONNXEmbedding

        result.embedding = ONNXEmbedding(
            os.environ.get("MNEMORA_MODEL_CACHE", Path.home() / ".cache" / "mnemora" / "models"),
            os.environ["MNEMORA_MODEL_ID"],
            os.environ["MNEMORA_MODEL_REVISION"],
        )
    return result


def add_common(parser, suppress=False):
    parser.add_argument(
        "--db",
        default=argparse.SUPPRESS if suppress else default_db(),
        help="SQLite database path (or MNEMORA_DB)",
    )
    parser.add_argument(
        "--credential",
        default=argparse.SUPPRESS if suppress else None,
        help="agent credential (prefer MNEMORA_CREDENTIAL)",
    )


def build_parser():
    parser = argparse.ArgumentParser(prog="mnemora", description="Offline-first agent memory")
    parser.add_argument("--version", action="version", version=__version__)
    add_common(parser)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("init", help="initialize SQLite and the local owner")
    sub.add_parser("status", help="report core and optional capability health")
    sub.add_parser("integrity", help="run SQLite integrity and foreign-key checks")
    serve = sub.add_parser("serve", help="serve MCP over stdio")
    serve.add_argument("--transport", choices=["stdio"], default="stdio")
    append = sub.add_parser("append", help="append a memory")
    append.add_argument("content")
    append.add_argument("--namespace", default="default")
    append.add_argument("--kind", default="observation")
    append.add_argument("--source-type", default="agent")
    append.add_argument("--source-ref")
    append.add_argument("--metadata", help="JSON object")
    append.add_argument("--dedupe-key")
    append.add_argument("--locale")
    read = sub.add_parser("read", help="read a memory")
    read.add_argument("memory_id")
    search = sub.add_parser("search", help="search lexical memory")
    search.add_argument("query")
    search.add_argument("--namespace", default="default")
    search.add_argument("--limit", type=int, default=20)
    search.add_argument("--mode", choices=["lexical", "hybrid"], default="lexical")
    listing = sub.add_parser("list", help="list recent memories")
    listing.add_argument("--namespace", default="default")
    listing.add_argument("--limit", type=int, default=20)
    inspect = sub.add_parser("inspect", help="read-only CortexKG import inspection")
    inspect.add_argument("path")
    inspect.add_argument("--namespace", default="default")
    inspect.add_argument("--batch-id")
    inspect.add_argument("--import-root", default=".")
    imp = sub.add_parser("import", help="import CortexKG or native Mnemora JSON")
    imp.add_argument("path")
    imp.add_argument("--namespace", default="default")
    imp.add_argument("--batch-id")
    imp.add_argument("--dry-run", action="store_true")
    imp.add_argument("--import-root", default=".")
    export = sub.add_parser("export", help="export authorized namespaces")
    export.add_argument("path")
    export.add_argument("--namespace")
    export.add_argument("--format", choices=["mnemora", "cortexkg"], default="mnemora")
    export.add_argument("--force", action="store_true")
    export.add_argument("--export-root", default=".")
    backup = sub.add_parser("backup", help="create a consistent SQLite backup")
    backup.add_argument("path")
    restore = sub.add_parser("restore", help="restore a verified SQLite backup")
    restore.add_argument("path")
    restore.add_argument("--backup", help="save current database before restore")
    agent = sub.add_parser("agent", help="manage server-owned agent identities")
    agent_sub = agent.add_subparsers(dest="agent_command", required=True)
    agent_sub.add_parser("list")
    create = agent_sub.add_parser("create")
    create.add_argument("name")
    create.add_argument(
        "--role", choices=["reader", "writer", "curator", "owner"], default="reader"
    )
    create.add_argument("--namespace")
    create.add_argument("--expires-at")
    revoke = agent_sub.add_parser("revoke")
    revoke.add_argument("agent_id")
    grant = agent_sub.add_parser("grant")
    grant.add_argument("agent_id")
    grant.add_argument("namespace_id")
    grant.add_argument("--role", choices=["reader", "writer", "curator"], default="reader")
    grant.add_argument("--permission", action="append", default=[])
    credential = agent_sub.add_parser("credential")
    credential_sub = credential.add_subparsers(dest="credential_command", required=True)
    cred_create = credential_sub.add_parser("create")
    cred_create.add_argument("agent_id")
    cred_create.add_argument("--label", default="")
    cred_create.add_argument("--expires-at")
    cred_revoke = credential_sub.add_parser("revoke")
    cred_revoke.add_argument("credential_id")
    cred_rotate = credential_sub.add_parser("rotate")
    cred_rotate.add_argument("credential_id")
    cred_rotate.add_argument("--expires-at")
    namespace = sub.add_parser("namespace", help="manage namespaces")
    ns_sub = namespace.add_subparsers(dest="namespace_command", required=True)
    ns_sub.add_parser("list")
    ns_create = ns_sub.add_parser("create")
    ns_create.add_argument("namespace_id")
    ns_create.add_argument("--description", default="")
    ns_create.add_argument("--trusted-ingestion", action="store_true")
    ns_create.add_argument("--curator-archive", action="store_true")
    model = sub.add_parser("model", help="explicit optional model operations")
    model_sub = model.add_subparsers(dest="model_command", required=True)
    install = model_sub.add_parser("install")
    install.add_argument("--model", required=True)
    install.add_argument("--tokenizer", required=True)
    install.add_argument("--manifest", required=True)
    install.add_argument("--cache", default=Path.home() / ".cache" / "mnemora" / "models")
    model_sub.add_parser("status")
    reindex = model_sub.add_parser("reindex")
    reindex.add_argument("--namespace", default="default")
    sub.add_parser("ui", help="launch optional Streamlit management UI")

    def add_recursive(parent):
        for action in parent._actions:
            if isinstance(action, argparse._SubParsersAction):
                for child in action.choices.values():
                    add_common(child, suppress=True)
                    add_recursive(child)

    add_recursive(parser)
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "model" and args.model_command == "install":
            from .adapters.onnx import install_model

            result = install_model(args.model, args.tokenizer, args.manifest, args.cache)
        elif args.command == "ui":
            if importlib.util.find_spec("streamlit") is None:
                raise RuntimeError("install mnemora[ui] to launch the management interface")
            from streamlit.web import cli as stcli

            os.environ["MNEMORA_DB"] = str(args.db)
            if args.credential:
                os.environ["MNEMORA_CREDENTIAL"] = args.credential

            sys.argv = [
                "streamlit",
                "run",
                str(Path(__file__).resolve().parent / "ui.py"),
                "--server.address=127.0.0.1",
                "--server.headless=true",
            ]
            return stcli.main()
        else:
            svc = service(args)
            if args.command == "init":
                result = {"database": str(svc.db.path or ":memory:"), **svc.status()}
            elif args.command == "status":
                result = svc.status()
            elif args.command == "integrity":
                result = svc.db.integrity()
            elif args.command == "serve":
                from .mcp.server import run

                run(svc)
                return 0
            elif args.command == "append":
                result = svc.append(
                    args.content,
                    namespace_id=args.namespace,
                    kind_value=args.kind,
                    source_type=args.source_type,
                    source_ref=args.source_ref,
                    metadata_value=json.loads(args.metadata) if args.metadata else None,
                    dedupe_key=args.dedupe_key,
                    locale=args.locale,
                )
            elif args.command == "read":
                result = svc.read(args.memory_id)
            elif args.command == "search":
                result = svc.search(
                    args.query, namespace_id=args.namespace, limit_value=args.limit, mode=args.mode
                )
            elif args.command == "list":
                result = svc.list_recent(args.namespace, limit_value=args.limit)
            elif args.command == "inspect":
                result = svc.inspect_import(
                    args.path,
                    namespace_id=args.namespace,
                    batch_id=args.batch_id,
                    base_dir=args.import_root,
                )
            elif args.command == "import":
                result = svc.import_file(
                    args.path,
                    namespace_id=args.namespace,
                    batch_id=args.batch_id,
                    dry_run=args.dry_run,
                    base_dir=args.import_root,
                )
            elif args.command == "export":
                result = svc.export_file(
                    args.path,
                    namespace_id=args.namespace,
                    format=args.format,
                    base_dir=args.export_root,
                    force=args.force,
                )
            elif args.command == "backup":
                result = svc.backup(args.path)
            elif args.command == "restore":
                result = svc.restore(args.path, backup=args.backup)
            elif args.command == "agent":
                if args.agent_command == "list":
                    result = svc.agent_list()
                elif args.agent_command == "create":
                    result = svc.agent_create(
                        args.name,
                        role_name=args.role,
                        namespace_id=args.namespace,
                        expires_at=args.expires_at,
                    )
                elif args.agent_command == "revoke":
                    result = svc.agent_revoke(args.agent_id)
                elif args.agent_command == "grant":
                    result = svc.grant_set(
                        args.agent_id,
                        args.namespace_id,
                        role_name=args.role,
                        permissions_list=args.permission,
                    )
                elif args.agent_command == "credential":
                    if args.credential_command == "create":
                        result = svc.credential_create(
                            args.agent_id, label=args.label, expires_at=args.expires_at
                        )
                    elif args.credential_command == "revoke":
                        result = svc.credential_revoke(args.credential_id)
                    else:
                        result = svc.credential_rotate(
                            args.credential_id, expires_at=args.expires_at
                        )
            elif args.command == "namespace":
                if args.namespace_command == "list":
                    result = svc.namespace_list()
                else:
                    result = svc.namespace_create(
                        args.namespace_id,
                        args.description,
                        trusted_ingestion=args.trusted_ingestion,
                        curator_archive=args.curator_archive,
                    )
            elif args.command == "model":
                if args.model_command == "status":
                    result = svc.status()["semantic"]
                else:
                    result = svc.reindex_embeddings(args.namespace)
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
        return 0
    except (MnemoraError, RuntimeError, json.JSONDecodeError) as exc:
        print(
            json.dumps(
                {"error": getattr(exc, "code", "error"), "message": str(exc)}, ensure_ascii=False
            ),
            file=sys.stderr,
        )
        return 1
