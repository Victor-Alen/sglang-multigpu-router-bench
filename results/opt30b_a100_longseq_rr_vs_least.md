# OPT-30B Long-Seq Benchmark: RR vs Least-Load

## Setup

- Model: `/home/thjiang/flash-llm/end2end_inference/models/opt-30b`
- Hardware: A100 on GPU1 + GPU2
- Serving topology: 2 workers, `TP=1`, one worker per GPU
- Worker ports: `31000`, `31001`
- Router policies compared:
  - RR: `--policy rr` on port `18088`
  - Least-load: `--policy least-load` on port `18089`

## Long-seq benchmark parameters

- workload: `high`
- `background_repeat=16` (increased seq length)
- `max_tokens=96`
- `num_prompts=60`
- `concurrency=6`
- `timeout=300`

Command pattern used (only `base-url` changes between RR/least):

```bash
python bench/run.py \
  --base-url http://127.0.0.1:<router_port>/v1 \
  --model /home/thjiang/flash-llm/end2end_inference/models/opt-30b \
  --workload high \
  --background-repeat 16 \
  --max-tokens 96 \
  --num-prompts 60 \
  --concurrency 6 \
  --timeout 300 \
  --output results/<output>.jsonl
```

## Results

### RR

Source: `results/bench_high_rr_2w_tp1_a100_longseq_report.json`

- total: `60`
- ok: `60`
- TTFT p50: `130.06 ms`
- TTFT p95: `443.72 ms`
- throughput p50: `10.69 tokens/s`
- throughput p95: `15.26 tokens/s`
- worker split: `30 / 30`

### Least-load

Source: `results/bench_high_least_2w_tp1_a100_longseq_report.json`

- total: `60`
- ok: `60`
- TTFT p50: `129.68 ms`
- TTFT p95: `147.60 ms`
- throughput p50: `11.55 tokens/s`
- throughput p95: `17.32 tokens/s`
- worker split: `31 / 29`

## Comparison (least-load vs RR)

- TTFT p50: `-0.29%` (slightly better)
- TTFT p95: `-66.74%` (significantly better tail latency)
- throughput p50: `+8.04%`
- throughput p95: `+13.50%`

## Conclusion

Under increased seq-length load (`background_repeat=16`, `max_tokens=96`), `least-load` outperformed `RR`, with the largest gain on p95 TTFT (tail latency).
