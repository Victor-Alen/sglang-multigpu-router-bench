# SGLang Multi-GPU Router Benchmark

Benchmark and reference implementation for evaluating request routing strategies across SGLang workers. The project focuses on reproducible measurements of latency, throughput, cache locality, and load balance for multi-GPU serving deployments.

## Capabilities

- OpenAI-compatible request routing to multiple SGLang workers.
- Round-robin, least-load, and cache-aware routing policies.
- Configurable worker health checks, concurrency limits, and request workloads.
- High-reuse and low-reuse workloads for measuring prefix-cache effects.
- JSONL benchmark traces and machine-readable summary reports.
- Support for tensor-parallel and data-parallel SGLang serving layouts.

## Architecture

```text
Client → Router → SGLang Workers → Metrics and Benchmark Reports
```

The router selects a worker for each request, forwards the OpenAI-compatible API call, and records routing decisions and serving metrics. Cache-aware routing uses a deterministic prefix fingerprint and can fall back to load-based selection when reuse is insufficient.

## Repository layout

| Path | Purpose |
| --- | --- |
| `router/` | Router service and policy implementations |
| `workers/` | Multi-worker launch and lifecycle scripts |
| `clients/` | OpenAI-compatible client examples |
| `bench/` | Workload generation, execution, and reporting |
| `configs/` | Deployment and benchmark configurations |
| `results/` | Local benchmark outputs (not source-controlled) |

## Requirements

- Linux with Python 3.9 or newer
- NVIDIA driver and CUDA-compatible SGLang installation for live serving
- Python packages: `fastapi`, `uvicorn`, `httpx`, and `pyyaml`

Install the Python dependencies:

```bash
python -m pip install fastapi uvicorn httpx pyyaml
```

## Quick start

Start an SGLang server with the desired tensor/data parallel layout:

```bash
python -m sglang.launch_server \
  --model-path /path/to/model \
  --tp-size 2 \
  --dp-size 1 \
  --host 0.0.0.0 \
  --port 30000
```

Launch multiple workers on assigned GPUs using the provided worker script:

```bash
MODEL_PATH=/path/to/model \
TP_SIZE=2 DP_SIZE=1 NUM_WORKERS=2 GPU_IDS=0,1,2,3 \
bash workers/start_workers.sh
```

Start the router:

```bash
python router/app.py \
  --config configs/cluster.yaml \
  --policy least-load \
  --port 8088
```

Validate the endpoint with the client example:

```bash
python clients/openai_client_demo.py \
  --base-url http://127.0.0.1:8088/v1 \
  --concurrency 8
```

## Routing policies

Round-robin provides a deterministic baseline. Least-load prioritizes workers with lower active request and token load. Cache-aware routing ranks workers by prefix locality and can be configured with a load-based fallback:

```bash
python router/app.py \
  --config configs/cluster.yaml \
  --policy cache-aware \
  --prefix-chars 512 \
  --cache-entries 4096
```

Inspect `/metrics` to compare route decisions, cache predictions, fallback behavior, latency, and worker balance.

## Benchmark protocol

Run a high-reuse workload:

```bash
python bench/run.py --workload high --output results/bench_high.jsonl
python bench/report.py --input results/bench_high.jsonl \
  --output results/bench_high_report.json
```

Run a low-reuse workload:

```bash
python bench/run.py --workload low --output results/bench_low.jsonl
python bench/report.py --input results/bench_low.jsonl \
  --output results/bench_low_report.json
```

Record the model revision, TP/DP configuration, GPU assignment, concurrency, workload seed, and software versions with every run. Compare policies using the same request trace and report:

- TTFT and end-to-end latency (p50/p95/p99)
- Decode and aggregate throughput
- Prefix-cache prediction and realized reuse
- Worker utilization and load-balance spread
- Router decision overhead and error/retry rates

Do not commit generated logs, checkpoints, or benchmark results; keep them in the local `results/` directory or external artifact storage.

## Reproducibility and operations

Use fixed workload seeds and preserve the complete command line for each experiment. Before a GPU-backed run, verify ownership and availability with `nvidia-smi`. For shared hosts, isolate worker ports and cleanly stop all processes after the run.

## Related work

The RL rollout control-plane extensions built on this serving benchmark are maintained in the companion repository: [sglang-multigpu-router-rl-infra](https://github.com/Victor-Alen/sglang-multigpu-router-rl-infra).

## License

See [LICENSE](LICENSE) for distribution terms.
