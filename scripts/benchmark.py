"""Reproducible core-only benchmark; no network or optional dependencies."""

import argparse
import csv
import hashlib
import json
import math
import platform
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

from mnemora import Database, MemoryService, __version__


def rss_mb():
    try:
        import resource
    except ImportError:
        return None
    value = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return value / (1024 * 1024 if sys.platform == "darwin" else 1024)


def percentile(values, q):
    return sorted(values)[max(0, math.ceil(q * len(values)) - 1)]


def cpu():
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or platform.machine()


def run(sizes, iterations):
    digest = hashlib.sha256()
    results = []
    with tempfile.TemporaryDirectory(prefix="mnemora-benchmark-") as temp:
        path = Path(temp) / "memory.sqlite3"
        start = time.perf_counter()
        db = Database(path)
        service = MemoryService(db)
        startup = (time.perf_counter() - start) * 1000
        count = 0
        for size in sizes:
            write_start = time.perf_counter()
            for index in range(count, size):
                content = f"record {index} group{index % 100} key{index} alpha beta"
                digest.update((content + "\n").encode())
                service.append(content)
            write_ms = (time.perf_counter() - write_start) * 1000
            with db.connect() as conn:
                conn.execute("PRAGMA wal_checkpoint(FULL)")
            queries = ["group17", "record", f"key{size // 2}", "missing-token"]
            timings = []
            for index in range(iterations):
                query = queries[index % len(queries)]
                start = time.perf_counter()
                service.search(query, limit_value=10)
                timings.append((time.perf_counter() - start) * 1000)
            start = time.perf_counter()
            reopened = Database(path)
            MemoryService(reopened).status()
            restart_ms = (time.perf_counter() - start) * 1000
            reopened.close()
            peak = rss_mb()
            results.append(
                {
                    "records": size,
                    "writes": size - count,
                    "write_ms": round(write_ms, 3),
                    "writes_per_second": round((size - count) / (write_ms / 1000), 2),
                    "search_p50_ms": round(percentile(timings, 0.5), 3),
                    "search_p95_ms": round(percentile(timings, 0.95), 3),
                    "search_max_ms": round(max(timings), 3),
                    "startup_ms": round(startup if count == 0 else restart_ms, 3),
                    "rss_mb": round(peak, 2) if peak is not None else None,
                    "db_bytes": path.stat().st_size,
                    "dataset_sha256": digest.hexdigest(),
                }
            )
            print(f"completed {size} records", file=sys.stderr, flush=True)
            count = size
        db.close()
    return {
        "environment": {
            "platform": platform.platform(),
            "machine": platform.machine(),
            "cpu": cpu(),
            "python": sys.version.split()[0],
            "sqlite": sqlite3.sqlite_version,
            "mnemora": __version__,
            "fts5": db.fts_available,
            "model": None,
            "iterations": iterations,
        },
        "results": results,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sizes", default="1000,10000,100000")
    parser.add_argument("--iterations", type=int, default=100)
    parser.add_argument("--output", default="docs/benchmarks/offline-core.json")
    parser.add_argument(
        "--gate-records", type=int, default=None, help="record count for the p95 gate"
    )
    parser.add_argument(
        "--gate-p95-ms", type=float, default=None, help="maximum lexical search p95 in milliseconds"
    )
    args = parser.parse_args()
    sizes = sorted(set(int(value) for value in args.sizes.split(",")))
    if not sizes or sizes[0] <= 0 or args.iterations <= 0:
        parser.error("sizes and iterations must be positive")
    if (args.gate_records is None) != (args.gate_p95_ms is None):
        parser.error("gate-records and gate-p95-ms must be supplied together")
    if args.gate_records is not None and (args.gate_records not in sizes or args.gate_p95_ms <= 0):
        parser.error("gate-records must be in sizes and gate-p95-ms must be positive")
    result = run(sizes, args.iterations)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    csv_path = output.with_suffix(".csv")
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(result["results"][0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(result["results"])
    print(json.dumps(result, indent=2))
    if args.gate_records is not None:
        measured = next(
            row["search_p95_ms"] for row in result["results"] if row["records"] == args.gate_records
        )
        if measured >= args.gate_p95_ms:
            print(
                f"performance gate failed: {measured} ms p95 at {args.gate_records} records (target < {args.gate_p95_ms} ms)",
                file=sys.stderr,
            )
            return 1
        print(
            f"performance gate passed: {measured} ms p95 at {args.gate_records} records (target < {args.gate_p95_ms} ms)",
            file=sys.stderr,
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
