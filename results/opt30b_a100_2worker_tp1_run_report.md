# OPT-30B on A100 (2 workers, TP=1) Run Report

## 1) Project sync

- Source (remote): `/home/thjiang/sglang/sglang-multigpu-router-bench` on `thjiang@172.16.120.221`
- Destination (local): `/home/thjiang/sglang/sglang-multigpu-router-bench`
- Copied via `scp -r`.

## 2) A100-oriented runtime configuration

- Worker GPUs: `GPU1` and `GPU2` (`CUDA_VISIBLE_DEVICES=1,2` split into two workers)
- Worker count: `2`
- TP size: `1`
- Model: `/home/thjiang/flash-llm/end2end_inference/models/opt-30b`
- Worker ports: `31000`, `31001`
- Router port: `18088`

Config and code updates used for this run:

- `configs/cluster_2worker_tp1_a100.yaml`
  - worker-0 -> `http://127.0.0.1:31000`
  - worker-1 -> `http://127.0.0.1:31001`
- `workers/start_workers.sh`
  - Added `SERVER_EXTRA_ARGS` passthrough to support launch-time options.
- `bench/workloads.py`
  - Reduced long background repeat from `30` to `8`.
  - Added `"max_tokens": 64` to generated requests.

Notes for stability and compatibility:

- Because OPT-30B tokenizer has no built-in chat template, workers were launched with:
  - `--chat-template chatml`
- This avoided the prior 400 error from `/v1/chat/completions`.

## 3) Commands executed

### Start workers

```bash
MODEL_PATH="/home/thjiang/flash-llm/end2end_inference/models/opt-30b" \
TP_SIZE=1 DP_SIZE=1 NUM_WORKERS=2 BASE_PORT=31000 GPU_IDS=1,2 \
LOG_DIR="/home/thjiang/sglang/sglang-multigpu-router-bench/results/worker_logs_a100_tp1" \
SERVER_EXTRA_ARGS="--chat-template chatml" \
bash workers/start_workers.sh
```

### Start router

```bash
python router/app.py \
  --config configs/cluster_2worker_tp1_a100.yaml \
  --policy rr \
  --port 18088 \
  > results/router_2w_tp1_a100_rr.log 2>&1 &
```

### Bench (high reuse)

```bash
python bench/run.py \
  --base-url http://127.0.0.1:18088/v1 \
  --model /home/thjiang/flash-llm/end2end_inference/models/opt-30b \
  --workload high \
  --num-prompts 20 \
  --concurrency 2 \
  --timeout 300 \
  --output results/bench_high_rr_2w_tp1_a100.jsonl

python bench/report.py \
  --input results/bench_high_rr_2w_tp1_a100.jsonl \
  --output results/bench_high_rr_2w_tp1_a100_report.json
```

### Bench (low reuse)

```bash
python bench/run.py \
  --base-url http://127.0.0.1:18088/v1 \
  --model /home/thjiang/flash-llm/end2end_inference/models/opt-30b \
  --workload low \
  --num-prompts 20 \
  --concurrency 2 \
  --timeout 300 \
  --output results/bench_low_rr_2w_tp1_a100.jsonl

python bench/report.py \
  --input results/bench_low_rr_2w_tp1_a100.jsonl \
  --output results/bench_low_rr_2w_tp1_a100_report.json
```

## 4) Results

### High reuse (`results/bench_high_rr_2w_tp1_a100_report.json`)

- total: `20`
- ok: `20`
- TTFT p50: `89.34 ms`
- TTFT p95: `169.41 ms`
- throughput p50: `11.76 tokens/s`
- throughput p95: `18.86 tokens/s`
- worker distribution: `worker-0: 10`, `worker-1: 10`

### Low reuse (`results/bench_low_rr_2w_tp1_a100_report.json`)

- total: `20`
- ok: `20`
- TTFT p50: `87.34 ms`
- TTFT p95: `117.93 ms`
- throughput p50: `13.21 tokens/s`
- throughput p95: `17.23 tokens/s`
- worker distribution: `worker-0: 10`, `worker-1: 10`

## 5) GPU snapshot after run

From `nvidia-smi`:

- GPU0 (`A100 40GB`): used `12143 MiB`
- GPU1 (`A100 80GB`): used `69692 MiB`, free `11347 MiB`
- GPU2 (`A100 80GB`): used `69688 MiB`, free `11351 MiB`

This confirms worker processes were on GPU1/GPU2 and no OOM occurred under current `seq_length`-related settings (`max_tokens=64` + shorter prompt background).

## 6) Output artifacts

- Router log: `results/router_2w_tp1_a100_rr.log`
- Worker logs: `results/worker_logs_a100_tp1/worker_0.log`, `results/worker_logs_a100_tp1/worker_1.log`
- High workload raw/report:
  - `results/bench_high_rr_2w_tp1_a100.jsonl`
  - `results/bench_high_rr_2w_tp1_a100_report.json`
- Low workload raw/report:
  - `results/bench_low_rr_2w_tp1_a100.jsonl`
  - `results/bench_low_rr_2w_tp1_a100_report.json`
