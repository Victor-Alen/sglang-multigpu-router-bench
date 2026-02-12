# OPT-30B Long-Seq Ladder: RR vs Least-Load

## Test matrix

- Workers: 2 (`GPU1`,`GPU2`), `TP=1`
- Model: `/home/thjiang/flash-llm/end2end_inference/models/opt-30b`
- Workload: `high`
- `max_tokens=96`, `num_prompts=40`, `concurrency=4`
- Seq-length ladder via `background_repeat`: `16`, `24`, `32`

Routers:

- RR: `http://127.0.0.1:18088/v1`
- Least-load: `http://127.0.0.1:18089/v1`

## Raw metrics

| repeat | policy | ok/total | TTFT p50 (ms) | TTFT p95 (ms) | TPS p50 | TPS p95 |
|---|---|---:|---:|---:|---:|---:|
| 16 | RR | 40/40 | 119.66 | 134.91 | 11.25 | 16.20 |
| 16 | least-load | 40/40 | 130.32 | 131.51 | 10.53 | 16.08 |
| 24 | RR | 40/40 | 131.57 | 304.35 | 11.42 | 14.51 |
| 24 | least-load | 40/40 | 133.58 | 214.44 | 12.06 | 15.13 |
| 32 | RR | 40/40 | 132.99 | 210.33 | 10.78 | 15.98 |
| 32 | least-load | 40/40 | 166.75 | 291.16 | 7.79 | 15.33 |

## Delta (least-load vs RR)

Negative TTFT delta means least-load is faster. Positive TPS delta means least-load has higher throughput.

| repeat | TTFT p50 delta | TTFT p95 delta | TPS p50 delta | TPS p95 delta |
|---|---:|---:|---:|---:|
| 16 | +8.91% (worse) | -2.52% (better) | -6.40% (worse) | -0.74% (worse) |
| 24 | +1.53% (worse) | -29.54% (better) | +5.60% (better) | +4.27% (better) |
| 32 | +25.39% (worse) | +38.43% (worse) | -27.74% (worse) | -4.07% (worse) |

## Takeaways

- At medium-long context (`repeat=24`), `least-load` is clearly better on tail latency and throughput.
- At shorter setting in this ladder (`repeat=16`), RR is slightly better overall except p95 TTFT.
- At longer setting (`repeat=32`), RR is substantially more stable and faster.
- So for this A100 + OPT-30B setup, `least-load` is not uniformly better; it helps in a middle region but degrades at the longest tested setting.

## Artifacts

- RR reports:
  - `results/bench_high_rr_2w_tp1_a100_longseq_r16_report.json`
  - `results/bench_high_rr_2w_tp1_a100_longseq_r24_report.json`
  - `results/bench_high_rr_2w_tp1_a100_longseq_r32_report.json`
- Least-load reports:
  - `results/bench_high_least_2w_tp1_a100_longseq_r16_report.json`
  - `results/bench_high_least_2w_tp1_a100_longseq_r24_report.json`
  - `results/bench_high_least_2w_tp1_a100_longseq_r32_report.json`
