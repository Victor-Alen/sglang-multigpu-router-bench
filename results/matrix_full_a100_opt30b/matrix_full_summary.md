# Matrix Full Summary (A100, OPT-30B)

## Scope

- Experiment tag: `baseline_full`
- Matrix size: `policy(3) x reuse(3) x concurrency(3) x repeats(7) = 189` cells
- Policies: `rr`, `least-load`, `cache-aware`
- Reuse: `low`, `mid`, `high`
- Concurrency: `4`, `16`, `32`
- Model: `/home/thjiang/flash-llm/end2end_inference/models/opt-30b`

## Completion status

- Raw outputs: `189` (`raw/*.jsonl`)
- Reports: `189` (`reports/*_report.json`)
- Manifest: `189` lines (`manifest.jsonl`)
- Summary/stat files present:
  - `summary.json`
  - `stats_summary.json`
  - `stats_summary.csv`

## Headline findings

- **Best overall latency policy (TTFT p95 mean across all 9 buckets)**: `least-load` (`307.997 ms`), then `rr` (`317.286 ms`), then `cache-aware` (`327.534 ms`).
- **Best overall throughput policy (cluster_tps_est mean across all 9 buckets)**: `least-load` (`82.740`), then `rr` (`75.126`), then `cache-aware` (`64.923`).
- `cache-aware` shows strongest load concentration (`worker_skew_ratio` mean `0.851` vs `0.567` least-load and `0.500` rr), consistent with prefix affinity behavior.

## Winner table by bucket

Lower is better for TTFT p95; higher is better for cluster_tps_est.

| reuse | concurrency | TTFT p95 winner | cluster_tps winner |
|---|---:|---|---|
| high | 4  | cache-aware (`311.66`) | least-load (`25.38`) |
| high | 16 | least-load (`319.02`) | rr (`76.58`) |
| high | 32 | least-load (`336.91`) | least-load (`120.28`) |
| mid  | 4  | rr (`305.81`) | least-load (`27.00`) |
| mid  | 16 | least-load (`240.79`) | least-load (`130.83`) |
| mid  | 32 | least-load (`306.84`) | least-load (`149.09`) |
| low  | 4  | rr (`249.86`) | rr (`33.15`) |
| low  | 16 | rr (`301.26`) | least-load (`75.40`) |
| low  | 32 | cache-aware (`303.96`) | cache-aware (`116.95`) |

## High-reuse submission criterion check

Target line discussed previously: in high reuse, `cache-aware` should beat RR on TTFT p95 by >=10% with 95% CI not crossing 0.

Observed `cache-aware vs rr` TTFT p95 deltas:

- `c=4`: `+0.30%` (better, but tiny)
- `c=16`: `-4.29%` (worse)
- `c=32`: `-5.21%` (worse)

95% CI ranges (mean-level bootstrap from stats pipeline):

- `high,c=4` rr `[301.76, 325.54]` vs cache-aware `[301.57, 321.50]` (strong overlap)
- `high,c=16` rr `[308.51, 338.58]` vs cache-aware `[333.25, 334.59]`
- `high,c=32` rr `[330.47, 369.37]` vs cache-aware `[340.43, 389.15]`

Conclusion for current baseline matrix: this run **does not** satisfy the high-reuse >=10% improvement target for `cache-aware` over `rr`.

## Interpretation notes

- In this full matrix, `least-load` is the strongest default policy across most buckets, especially at `mid/high` reuse with `concurrency >= 16`.
- `cache-aware` still exhibits expected prefix behavior (`cache_hit_pred_ratio` near `1.0` in mid/high and high skew), but that concentration does not translate into best aggregate TTFT p95 in most buckets here.
- Earlier smaller runs that favored cache-aware are not fully reproduced under this larger repeated matrix, so ablation tuning (`prefix_chars`, `cache_entries`, `cache_load_tolerance`) is required before final submission claims.

## Key artifact paths

- Manifest: `results/matrix_full_a100_opt30b/manifest.jsonl`
- Aggregate stats: `results/matrix_full_a100_opt30b/stats_summary.csv`
- Aggregate stats (json): `results/matrix_full_a100_opt30b/stats_summary.json`
- Run summary: `results/matrix_full_a100_opt30b/summary.json`
