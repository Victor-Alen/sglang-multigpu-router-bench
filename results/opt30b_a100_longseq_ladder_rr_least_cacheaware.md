# OPT-30B Long-Seq Ladder: RR vs Least-Load vs Cache-Aware

## Setup

- Workers: 2 (`GPU1`,`GPU2`), `TP=1`
- Model: `/home/thjiang/flash-llm/end2end_inference/models/opt-30b`
- Workload: `high` (high prefix reuse)
- `max_tokens=96`, `num_prompts=40`, `concurrency=4`
- Seq-length ladder (`background_repeat`): `16`, `24`, `32`

Policies:

- RR (`:18088`)
- least-load (`:18089`)
- cache-aware (`:18090`, `--prefix-chars 1024 --cache-entries 4096`)

## Metrics table

| repeat | policy | TTFT p50 (ms) | TTFT p95 (ms) | TPS p50 | TPS p95 | worker_counts |
|---|---|---:|---:|---:|---:|---|
| 16 | RR | 119.66 | 134.91 | 11.25 | 16.20 | 20/20 |
| 16 | least-load | 130.32 | 131.51 | 10.53 | 16.08 | 16/24 |
| 16 | cache-aware | 128.69 | 131.47 | 11.10 | 17.92 | 31/9 |
| 24 | RR | 131.57 | 304.35 | 11.42 | 14.51 | 20/20 |
| 24 | least-load | 133.58 | 214.44 | 12.06 | 15.13 | 16/24 |
| 24 | cache-aware | 130.92 | 133.76 | 12.53 | 17.28 | 40/0 |
| 32 | RR | 132.99 | 210.33 | 10.78 | 15.98 | 20/20 |
| 32 | least-load | 166.75 | 291.16 | 7.79 | 15.33 | 16/24 |
| 32 | cache-aware | 132.85 | 135.21 | 11.31 | 14.44 | 40/0 |

## Best per repeat

| repeat | best TTFT p50 | best TTFT p95 | best TPS p50 | best TPS p95 |
|---|---|---|---|---|
| 16 | RR | cache-aware | RR | cache-aware |
| 24 | cache-aware | cache-aware | cache-aware | cache-aware |
| 32 | cache-aware | cache-aware | cache-aware | RR |

## Cache-aware relative gain

### vs RR

| repeat | TTFT p50 | TTFT p95 | TPS p50 | TPS p95 |
|---|---:|---:|---:|---:|
| 16 | -7.55% | +2.55% | -1.33% | +10.62% |
| 24 | +0.49% | +56.05% | +9.72% | +19.09% |
| 32 | +0.11% | +35.72% | +4.92% | -9.64% |

### vs least-load

| repeat | TTFT p50 | TTFT p95 | TPS p50 | TPS p95 |
|---|---:|---:|---:|---:|
| 16 | +1.25% | +0.03% | +5.41% | +11.44% |
| 24 | +1.99% | +37.62% | +3.90% | +14.21% |
| 32 | +20.33% | +53.56% | +45.19% | -5.81% |

Notes:

- Positive TTFT means lower latency (better), positive TPS means higher throughput (better).
- This is a high-reuse workload, so cache-aware intentionally concentrates traffic to improve prefix reuse. That is why `worker_counts` becomes skewed (e.g. `40/0`).

## Conclusion

- For this high-reuse long-seq ladder, `cache-aware` is strongest overall, especially on p95 TTFT at `repeat=24/32`.
- At `repeat=16`, RR still has the best p50 latency and p50 throughput, but cache-aware wins p95 throughput and marginally wins p95 latency.
- If your optimization target is tail latency under high prefix reuse, choose `cache-aware`.
