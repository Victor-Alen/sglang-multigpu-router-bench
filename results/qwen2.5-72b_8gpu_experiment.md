# Qwen2.5-72B-Instruct 8-GPU Experiment

## Model Resource

- Hugging Face: https://huggingface.co/Qwen/Qwen2.5-72B-Instruct

## Download Command (corrected path)

说明：此前将 `--local-dir` 指到了 `~/.cache/huggingface/...`，会造成 cache 目录嵌套。已修正为独立模型目录。

```bash
huggingface-cli download Qwen/Qwen2.5-72B-Instruct \
  --local-dir /home/thjiang/models/Qwen2.5-72B-Instruct \
  --resume-download
```

## Launch Commands

Worker (TP=8, 8 GPUs):

```bash
MODEL_PATH=Qwen/Qwen2.5-72B-Instruct \
TP_SIZE=8 DP_SIZE=1 NUM_WORKERS=1 GPU_IDS=0,1,2,3,4,5,6,7 \
LOG_DIR=sglang-multigpu-router-bench/results/worker_logs \
bash sglang-multigpu-router-bench/workers/start_workers.sh
```

Router:

```bash
python sglang-multigpu-router-bench/router/app.py \
  --config sglang-multigpu-router-bench/configs/cluster_8gpu.yaml \
  --policy rr \
  --port 8088
```

## Status

- Worker log: `sglang-multigpu-router-bench/results/worker_logs/worker_0.log`
- Download status: completed (37/37 `safetensors` shards)
- Worker startup time to ready: 1321s (22m01s)
- Inference validation: completed (8 并发验证通过)

## NVIDIA-SMI (before launch)

```text
Wed Feb 11 21:03:54 2026
| GPU  Name                 | Memory-Usage |
|   0  NVIDIA RTX A6000     | 25MiB / 49140MiB |
|   1  NVIDIA RTX A6000     | 13MiB / 49140MiB |
|   2  NVIDIA RTX A6000     | 13MiB / 49140MiB |
|   3  NVIDIA RTX A6000     | 13MiB / 49140MiB |
|   4  NVIDIA RTX A6000     | 13MiB / 49140MiB |
|   5  NVIDIA RTX A6000     | 13MiB / 49140MiB |
|   6  NVIDIA RTX A6000     | 13MiB / 49140MiB |
|   7  NVIDIA RTX A6000     | 13MiB / 49140MiB |
```

## NVIDIA-SMI (after worker launch)

```text
Wed Feb 11 21:12:13 2026
| GPU  Name                 | Memory-Usage |
|   0  NVIDIA RTX A6000     | 17855MiB / 49140MiB |
|   1  NVIDIA RTX A6000     | 17843MiB / 49140MiB |
|   2  NVIDIA RTX A6000     | 17843MiB / 49140MiB |
|   3  NVIDIA RTX A6000     | 17843MiB / 49140MiB |
|   4  NVIDIA RTX A6000     | 17843MiB / 49140MiB |
|   5  NVIDIA RTX A6000     | 17843MiB / 49140MiB |
|   6  NVIDIA RTX A6000     | 17843MiB / 49140MiB |
|   7  NVIDIA RTX A6000     | 17843MiB / 49140MiB |
```

## NVIDIA-SMI (ready + inference run)

```text
 Thu Feb 12 03:27:42 2026
| GPU  Name                 | Memory-Usage |
|   0  NVIDIA RTX A6000     | 43185MiB / 49140MiB |
|   1  NVIDIA RTX A6000     | 43173MiB / 49140MiB |
|   2  NVIDIA RTX A6000     | 43173MiB / 49140MiB |
|   3  NVIDIA RTX A6000     | 43173MiB / 49140MiB |
|   4  NVIDIA RTX A6000     | 43173MiB / 49140MiB |
|   5  NVIDIA RTX A6000     | 43173MiB / 49140MiB |
|   6  NVIDIA RTX A6000     | 43173MiB / 49140MiB |
|   7  NVIDIA RTX A6000     | 43173MiB / 49140MiB |
```

## Worker Log Snapshot

```text
[2026-02-11 21:27:26] server_args=ServerArgs(model_path='Qwen/Qwen2.5-72B-Instruct', ... tp_size=8, ...)
[2026-02-11 21:27:44 TP0] Load weight begin. avail mem=47.10 GB
[2026-02-11 21:27:44 TP1] Load weight begin. avail mem=47.11 GB
[2026-02-11 21:27:44 TP2] Load weight begin. avail mem=47.11 GB
[2026-02-11 21:27:44 TP3] Load weight begin. avail mem=47.11 GB
[2026-02-11 21:27:44 TP4] Load weight begin. avail mem=47.11 GB
[2026-02-11 21:27:44 TP5] Load weight begin. avail mem=47.11 GB
[2026-02-11 21:27:44 TP6] Load weight begin. avail mem=47.11 GB
[2026-02-11 21:27:44 TP7] Load weight begin. avail mem=47.11 GB
[2026-02-11 21:27:45 TP6] Loading weights took 0.34 seconds
```

## Client 并发验证（完成）

```text
python sglang-multigpu-router-bench/clients/openai_client_demo.py --base-url http://127.0.0.1:8088/v1 --concurrency 8 --requests 32
 total=32 ok=32 p50_ms=5523.96 p95_ms=5957.96
```

结论：8 卡 TP serving 与 router 链路已跑通，8 并发验证通过。

## 备注

- 下载过程中出现 6 个分片长时间卡住，已通过定向补下缺失分片（`model-00002/00006/00010/00012/00015/00025`）修复。

## Day 4 Benchmark（A/B + RR vs Cache-Aware）

测试配置：

- 模型：`Qwen/Qwen2.5-72B-Instruct`
- GPU：8 x RTX A6000（TP=8）
- prompts：每个 workload 80 条
- 并发：8
- Router policy：`rr` 与 `cache-aware`

结果摘要：

| Workload | Policy | TTFT p50 (ms) | TTFT p95 (ms) | TPS p50 | TPS p95 |
|---|---:|---:|---:|---:|---:|
| High reuse | RR | 127.89 | 218.88 | 15.83 | 16.41 |
| High reuse | Cache-aware | 122.06 | 211.32 | 15.87 | 16.78 |
| Low reuse | RR | 119.61 | 265.74 | 18.82 | 19.96 |
| Low reuse | Cache-aware | 118.67 | 201.81 | 18.75 | 20.07 |

RR -> Cache-aware 变化：

- High reuse：TTFT p50 `-4.56%`，TTFT p95 `-3.45%`，TPS p50 `+0.25%`，TPS p95 `+2.25%`
- Low reuse：TTFT p50 `-0.79%`，TTFT p95 `-24.06%`，TPS p50 `-0.37%`，TPS p95 `+0.55%`

解释：

- 当前仅 1 个 worker（`worker-0`），`cache-aware` 的主要价值（跨 worker 选择最优 cache）被弱化。
- 现有结果更多体现为策略开销近似可忽略，性能波动主要来自单机运行时抖动与样本分布。
- 若要充分验证 cache-aware 的收益，建议至少 2 个 worker（例如 `TP=4 x 2 workers` 或 `TP=2 x 4 workers`）后重跑同一套 workload。

结果文件：

- `sglang-multigpu-router-bench/results/bench_high_rr_report.json`
- `sglang-multigpu-router-bench/results/bench_low_rr_report.json`
- `sglang-multigpu-router-bench/results/bench_high_cache_report.json`
- `sglang-multigpu-router-bench/results/bench_low_cache_report.json`

## Scale-out 对比（2 worker / 4 worker）

### 2 worker（TP=4 x 2）

部署：

```bash
MODEL_PATH=/home/thjiang/models/Qwen2.5-72B-Instruct \
TP_SIZE=4 DP_SIZE=1 NUM_WORKERS=2 GPU_IDS=0,1,2,3,4,5,6,7 \
LOG_DIR=sglang-multigpu-router-bench/results/worker_logs_2w_tp4 \
bash sglang-multigpu-router-bench/workers/start_workers.sh
```

RR 结果（80 prompts, concurrency=8）：

| Workload | TTFT p50 (ms) | TTFT p95 (ms) | TPS p50 | TPS p95 | worker 分布 |
|---|---:|---:|---:|---:|---|
| High reuse | 192.93 | 217.13 | 10.26 | 10.81 | 40 / 40 |
| Low reuse | 190.50 | 197.42 | 11.65 | 12.55 | 40 / 40 |

Cache-aware 结果：

| Workload | TTFT p50 (ms) | TTFT p95 (ms) | TPS p50 | TPS p95 | worker 分布 |
|---|---:|---:|---:|---:|---|
| High reuse | 192.01 | 215.03 | 9.61 | 10.49 | 75 / 5 |
| Low reuse | 190.91 | 195.14 | 11.75 | 12.60 | 41 / 39 |

2 worker 下 RR -> Cache-aware 变化：

- High reuse：TTFT p50 `-0.48%`，TTFT p95 `-0.97%`，TPS p50 `-6.34%`，TPS p95 `-2.96%`
- Low reuse：TTFT p50 `+0.22%`，TTFT p95 `-1.15%`，TPS p50 `+0.86%`，TPS p95 `+0.40%`

### 4 worker（TP=2 x 4）

部署尝试：

```bash
MODEL_PATH=/home/thjiang/models/Qwen2.5-72B-Instruct \
TP_SIZE=2 DP_SIZE=1 NUM_WORKERS=4 GPU_IDS=0,1,2,3,4,5,6,7 \
LOG_DIR=sglang-multigpu-router-bench/results/worker_logs_4w_tp2 \
bash sglang-multigpu-router-bench/workers/start_workers.sh
```

结果：失败（OOM，全部 worker 未 ready）

- 4 个 worker 均在建模阶段触发 `torch.OutOfMemoryError`
- 典型报错：`Tried to allocate 80.00 MiB ... GPU 0/1 ... 47.44 GiB memory in use`
- 对应日志：
  - `sglang-multigpu-router-bench/results/worker_logs_4w_tp2/worker_0.log`
  - `sglang-multigpu-router-bench/results/worker_logs_4w_tp2/worker_1.log`
  - `sglang-multigpu-router-bench/results/worker_logs_4w_tp2/worker_2.log`
  - `sglang-multigpu-router-bench/results/worker_logs_4w_tp2/worker_3.log`

结论：在 8 x 48GB 级别显存上，`Qwen2.5-72B-Instruct` 无法以 `TP=2` 的多副本方式落地（单卡权重分摊过大）。
