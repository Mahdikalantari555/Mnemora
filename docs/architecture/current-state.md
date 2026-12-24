# Current Repository Baseline (2026-12-24)

This inventory describes the repository snapshot inspected before implementation of the offline-first Mnemora architecture. It is not a code-quality certification.

## Repository identity

- Repository: Mahdikalantari555/Mnemora
- Default branch: main
- Inspected baseline commit: 4a2b229bad2a9a2fe5da3d6de31c7a2026675ccb
- Origin: fork of pooyaphoenix/CortexKG
- License file: inherited MIT license; verify all future dependencies and model licenses independently.

## Current structure observed

| Path | Current responsibility |
|---|---|
| main.py | Launches the Streamlit application |
| app/app.py | Streamlit UI and application orchestration |
| app/llm_service.py | LangChain provider factory, chat streaming, structured LLM knowledge extraction |
| app/graph_service.py | NetworkX directed graph creation, node/edge updates, status, filtering, statistics |
| app/storage_service.py | JSON node-link graph persistence and import/export |
| app/database_service.py | Optional Neo4j connection, load, and sync |
| app/config_manager.py | Application configuration |
| app/time_service.py | Temporal utility functions |
| app/ui_components.py | Streamlit UI components |
| benchmarks/ | Existing benchmark scripts and result snapshots |
| .github/workflows/ci.yml | Current CI checks |

## Current dependency declaration

The root requirements.txt currently declares these as unconditional dependencies:

- ollama
- networkx
- pyvis
- pydantic
- streamlit
- langchain
- langchain-openai
- langchain-google-genai
- langchain-ollama
- neo4j

This is not a suitable dependency boundary for the target core. In particular, UI, LLM provider SDKs, Ollama, graph visualization, and Neo4j should not be required for a basic memory store or MCP client.

## Current behavior and limitations confirmed by source inspection

1. Knowledge extraction in app/llm_service.py constructs a LangChain chat model and calls structured output to produce nodes and edges. This makes automatic structured extraction model-dependent.
2. Chat generation and knowledge extraction are coupled in the same service module.
3. app/graph_service.py uses an in-memory NetworkX DiGraph as the main graph representation. It exposes direct node mutation and deletion operations.
4. app/storage_service.py serializes the graph as NetworkX node-link JSON to a relative graph_memory.json path. Persistence is not a transactional multi-agent database.
5. app/database_service.py provides optional Neo4j connectivity and graph synchronization; this is not a substitute for an embedded transactional core.
6. The current UI is Streamlit-first. There is no separate MCP server or server-managed agent identity/permission layer in the inspected tree.
7. requirements.txt makes the UI, model-provider integrations, Ollama, NetworkX, and Neo4j unconditional dependencies.
8. The inspected tree has no project-level Python packaging metadata such as pyproject.toml and no dedicated tests/ directory.
9. The current CI workflow installs requirements, runs compileall, and imports main. It does not currently run a dedicated unit, security, migration, concurrency, or offline test suite.
10. The Dockerfile uses Python 3.11 while the inspected CI workflow configures Python 3.12. This version policy should be unified during packaging work.

## RecaMem inspection notes

The sibling repository Mahdikalantari555/recamem is a separate, substantially larger research and runtime project.

- Its README describes a core engine with PyTorch, NumPy, safetensors, and psutil, while ONNX MiniLM, GGUF, web, and UI functionality are optional extras.
- Its memory engine imports PyTorch, the ONNX MiniLM anchor, byte-RTU backend, episodic store, plasticity, and consolidation modules. Importing the complete engine would violate Mnemora's intended minimal core boundary.
- Its episodic store combines SQLite/FTS5 with dense-vector functionality. This is a useful architectural reference, but not a drop-in lightweight dependency.
- Its two-channel retrieval separates verbatim episodic evidence from a plastic-memory prior. The concept is worth testing, but the implementation depends on vector/model state and must be independently adapted and benchmarked.
- Its RTU documentation describes a trainable recurrent neural memory/language-model component with persistent trace buffers and custom gradient behavior. This is explicitly outside Mnemora's default core.
- Its documentation distinguishes offline tests from real-model tests and treats missing weights as unavailable rather than a pass. Mnemora should adopt this evidence discipline, not its full runtime stack.

## Baseline decisions

- Keep the existing UI and graph export as migration sources until a tested replacement exists.
- Do not incrementally patch the current LLM service into the new core; define clean domain/application interfaces first.
- Replace JSON as the canonical mutable store with SQLite; retain JSON as an interchange format.
- Make the core dependency set independent from the current requirements.txt.
- Build the direct Python API and storage services before MCP, UI, or model adapters.
- Add a dedicated test suite before claiming reliability.
- Keep RecaMem as a candidate source for isolated algorithmic ideas, not a runtime dependency.

## Verification status

This document was prepared by remote source inspection of the repository files and Git tree. No local checkout, Python environment, OpenSpec CLI, or test runner was executed in this planning-only step. Therefore no runtime tests or OpenSpec validation are claimed.
