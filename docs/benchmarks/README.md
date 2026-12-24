# Reproducible benchmarks

## Offline core: 1k / 10k / 100k

Reference run: 2026-12-24, Linux x86-64, Intel Xeon @ 2.60 GHz, Python 3.11.2, SQLite 3.40.1, Mnemora 0.1.0, FTS5 enabled, no optional runtime or model. The machine is a sandbox, not a guarantee for other CPUs or disks. Raw output: [JSON](offline-core.json) and [CSV](offline-core.csv).

| Records | Writes/s | Search p50 | Search p95 | Search max | Startup/reopen | Peak RSS | Database bytes |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1,000 | 269.39 | 1.225 ms | 5.483 ms | 7.467 ms | 11.860 ms | 21.60 MiB | 1,863,680 |
| 10,000 | 293.09 | 1.746 ms | 26.127 ms | 32.948 ms | 3.649 ms | 22.86 MiB | 17,301,504 |
| 100,000 | 265.32 | 2.073 ms | 220.809 ms | 262.605 ms | 3.012 ms | 23.55 MiB | 174,317,568 |

- The provisional OpenSpec gate is **p95 < 50 ms at 10k**. This run passed (26.127 ms). No 100k latency target is claimed: 220.809 ms is reported, not concealed.
- The fixed query mix is `group17`, `record`, `key{size // 2}`, `missing-token`, repeated for 100 iterations per size; `record` matches every record and exercises FTS5/BM25 ranking at scale. Search timings include the service and SQLite transaction; p50/p95/max are over this mix, not per query.
- Writes use one service transaction per record, including parsing, FTS indexing and an atomic audit event. The sizes are cumulative; `writes` at 10k and 100k are the incremental counts (9k and 90k).
- Startup at 1k is a new database; later values are reopen/status in the same process after the preceding size. Peak RSS is cumulative process `ru_maxrss`. Database size is measured after `wal_checkpoint(FULL)`; no optional model is loaded.
- Dataset hashes are cumulative SHA-256 of `record {index} group{index % 100} key{index} alpha beta\n` for `index=0..size-1`. The raw files include the exact hashes.

```bash
python -m scripts.benchmark --output docs/benchmarks/offline-core.json
python -m scripts.benchmark --output benchmark.json --gate-records 10000 --gate-p95-ms 50
```

The CI benchmark job runs the second command and uploads raw JSON/CSV even when the gate fails. The JSON/CSV in this directory are the reference sandbox run; CI runner numbers can differ.

## Fixed lexical retrieval fixture

[Raw evaluation](retrieval-baseline.json) and [fixed corpus](../../tests/fixtures/retrieval.json): 12 documents and 12 queries (English, Persian and mixed), corpus SHA-256 `7ee456c7e3c052dbb96ee7f0f34b1af25c8aa9149d7b0401127065773605f00d`. Recall@5, MRR and nDCG@5 were all `1.0` for this deliberately small lexical fixture. This is not a general quality claim, a semantic benchmark or an ablation. No production MiniLM artifact is bundled; semantic quality, artifact size and latency/RSS remain explicitly blocked pending pinned weights and evaluation.

```bash
python -m scripts.evaluate_retrieval
```
