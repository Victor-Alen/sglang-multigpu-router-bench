# Adaptive Strategy Update

## What was implemented

- Added new router policy: `adaptive`.
- `adaptive` uses cache-aware scoring first, then auto-falls back toward least-load when overload risk is detected.
- Added dynamic multi-prefix scoring (instead of a single fixed `prefix_chars` key):
  - Candidate prefix lengths: `--prefix-chars-candidates` (default `256,512,1024,2048`)
  - Optional explicit weights: `--adaptive-prefix-weights`
  - Otherwise weights are auto-normalized by prefix length.

### New/updated router knobs

- `--policy adaptive`
- `--cache-load-tolerance` (already present, now used by adaptive too)
- `--prefix-chars-candidates`
- `--adaptive-load-penalty`
- `--adaptive-min-cache-score`
- `--adaptive-prefix-weights`

## Code changes

- `router/policy.py`
  - Added `AdaptivePolicy`
  - Extended `BasePolicy.select()` signature to accept `dynamic_fingerprints`
  - Updated `build_policy()` to construct `adaptive`
- `router/app.py`
  - Added parsing/helpers for prefix candidate lists and weights
  - Computes multiple fingerprints per request and passes them to policy
  - Records all selected fingerprints into worker `CacheTracker`
  - Added CLI options for adaptive policy controls
- `bench/matrix_run.py`
  - Added `--adaptive-url`
- `bench/ablation_run.py`
  - Added `--policy` (`cache-aware` or `adaptive`)
  - Added adaptive-specific knobs (`--adaptive-load-penalty`, `--adaptive-min-cache-score`, `--adaptive-prefix-weights`)
  - Keeps full DSE support across `prefix_chars/cache_entries/cache_load_tolerance`
- `bench/dse_select.py`
  - New DSE ranking script for selecting balanced parameter combo vs baseline

## Smoke validation (4-policy matrix)

Run output: `results/matrix_adaptive_smoke`

- Policies: `rr`, `least-load`, `cache-aware`, `adaptive`
- Reuse: `low,mid,high`
- Concurrency: `4,16,32`
- Repeats: `2`

Aggregated headline (mean across 9 reuse×concurrency buckets):

- `rr`: TTFT p95 `340.10`, cluster TPS `62.39`, skew `0.500`
- `least-load`: TTFT p95 `316.84`, cluster TPS `66.16`, skew `0.551`
- `cache-aware`: TTFT p95 `331.42`, cluster TPS `58.22`, skew `0.856`
- `adaptive`: TTFT p95 `304.36`, cluster TPS `69.42`, skew `0.652`

Interpretation:

- In this smoke matrix, `adaptive` outperforms all baselines on both aggregate TTFT p95 and aggregate cluster TPS.
- `adaptive` keeps useful affinity but avoids `cache-aware`'s extreme skew (`~1.0`) in many buckets.

## DSE search status (in progress)

Started DSE phase 1 for adaptive policy:

- Output root: `results/ablation_adaptive_dse_phase1`
- Sweep dimensions:
  - `cache_load_tolerance`: `0,1,2,3`
  - `prefix_chars`: `256,512,1024,2048`
  - `cache_entries`: `1024,4096,8192`
- Phase-1 workload scope:
  - reuse: `low,high`
  - concurrency: `16,32`
  - repeats: `1`
- Baseline (`rr,least-load`) under same phase-1 settings is also being generated in `results/ablation_adaptive_dse_phase1/baseline_rr_least`.

Live log:

- `results/ablation_adaptive_dse_phase1/run.log`
