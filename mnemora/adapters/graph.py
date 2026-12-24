"""Read-only NetworkX projection. The canonical database remains SQLite."""


def to_networkx(graph: dict):
    try:
        import networkx as nx
    except ImportError as exc:
        raise RuntimeError("install mnemora[graph] for NetworkX visualization") from exc
    result = nx.DiGraph()
    for node in graph.get("nodes", []):
        result.add_node(node["entity_id"], **{k: v for k, v in node.items() if k != "entity_id"})
    for edge in graph.get("edges", []):
        result.add_edge(
            edge["source_id"],
            edge["target_id"],
            **{k: v for k, v in edge.items() if k not in {"source_id", "target_id"}},
        )
    return result
