"""Fixed lexical retrieval evaluation; semantic models are not silently mocked."""

import hashlib
import json
import math
import statistics
import time
from pathlib import Path

from mnemora import Database, MemoryService


def evaluate():
    corpus_path = Path("tests/fixtures/retrieval.json")
    raw = corpus_path.read_bytes()
    corpus = json.loads(raw)
    service = MemoryService(Database())
    ids = {}
    for document in corpus["documents"]:
        ids[document["id"]] = service.append(document["text"])["memory_id"]
    reverse = {value: key for key, value in ids.items()}
    rows = []
    for query in corpus["queries"]:
        start = time.perf_counter()
        result = service.search(query["query"], limit_value=5)
        elapsed = (time.perf_counter() - start) * 1000
        ranked = [reverse[item["memory_id"]] for item in result["items"]]
        relevant = set(query["relevant"])
        hits = [index for index, item in enumerate(ranked, 1) if item in relevant]
        recall = len(set(ranked) & relevant) / len(relevant)
        rr = 1 / hits[0] if hits else 0
        dcg = sum(1 / math.log2(index + 1) for index in hits)
        ideal = sum(1 / math.log2(index + 1) for index in range(1, min(len(relevant), 5) + 1))
        rows.append(
            {
                "query": query["query"],
                "ranked": ranked,
                "relevant": query["relevant"],
                "recall_at_5": recall,
                "reciprocal_rank": rr,
                "ndcg_at_5": dcg / ideal if ideal else 0,
                "latency_ms": round(elapsed, 3),
            }
        )
    return {
        "corpus_sha256": hashlib.sha256(raw).hexdigest(),
        "channel": "lexical",
        "semantic": "blocked: no pinned MiniLM artifact provisioned",
        "recall_at_5": statistics.mean(row["recall_at_5"] for row in rows),
        "mrr": statistics.mean(row["reciprocal_rank"] for row in rows),
        "ndcg_at_5": statistics.mean(row["ndcg_at_5"] for row in rows),
        "rows": rows,
    }


def main():
    result = evaluate()
    output = Path("docs/benchmarks/retrieval-baseline.json")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
