# sglang-multigpu-router-bench

面向“对齐推理优化岗”的 5 天执行计划实现版。

## 目录结构

- `router/`: 入口路由（RR / least-load / cache-aware）
- `workers/`: Worker 启动脚本
- `clients/`: OpenAI-compatible client demo
- `bench/`: workload + 跑分脚本 + 报告
- `configs/`: 集群配置示例
- `results/`: 输出与图表

## Day 1：多卡 serving 跑通（TP / DP）

目标：一条命令多卡启动，并用 OpenAI-compatible client 调通。

示例（按实际模型与显卡配置修改）：

```bash
python -m sglang.launch_server \
  --model-path <MODEL> \
  --tp-size 2 \
  --dp-size 1 \
  --host 0.0.0.0 \
  --port 30000
```

并发验证：

```bash
python clients/openai_client_demo.py --base-url http://127.0.0.1:30000/v1 --concurrency 8
```

记录：显存占用、最大并发 OOM 情况、启动耗时。

## Day 2：Router baseline（RR / least-load）+ worker 管理

目标：一个入口 + 多个 worker；路由转发 `/v1/chat/completions`。

要点：

- 同机多 worker（不同端口）
- 健康检查
- 并发限流（semaphore）
- 失败重试（可选）

## Day 3：Cache-Aware Routing

思路：

- 对请求 prompt 生成 prefix 指纹
- Router 维护 worker 最近指纹集合/计数
- 命中度最高优先
- 输出 metrics：`cache_hit_pred`、`route_reason`、`worker_selected`

## Day 4：Benchmark

Workload：

- A 高复用：固定 system prompt + 固定长背景
- B 低复用：随机背景

指标：

- TTFT（p50 / p95）
- 生成吞吐 tokens/s
- 路由预测命中率 vs 实际收益
- Worker 利用率

## Day 5：面试故事线

三张图：

- 架构图：Client → Router → Workers → Metrics
- A/B workload 的 TTFT / throughput
- 命中率与收益相关性

五个常见追问（参考）：

- 为什么高复用收益大
- TP / DP 如何选
- 多节点怎么做
- 长上下文怎么扩
- 为什么 benchmark 公平

## 运行顺序建议

1. 启动多卡 server
2. 启动多 worker（本机多个端口）
3. 启动 router
4. 跑 client 并发验证
5. 跑 benchmark 输出结果

## 依赖

- Python 3.9+
- `pip install fastapi uvicorn httpx pyyaml`

## 快速启动

1) 启动多个 worker（同机多端口）：

```bash
MODEL_PATH=meta-llama/Meta-Llama-3-8B-Instruct \
TP_SIZE=2 DP_SIZE=1 NUM_WORKERS=2 GPU_IDS=0,1,2,3 \
bash workers/start_workers.sh
```

2) 启动 router：

```bash
python router/app.py --config configs/cluster.yaml --policy rr --port 8088
```

3) 并发验证：

```bash
python clients/openai_client_demo.py --base-url http://127.0.0.1:8088/v1 --concurrency 8
```

## Cache-Aware Routing

```bash
python router/app.py \
  --config configs/cluster.yaml \
  --policy cache-aware \
  --prefix-chars 512 \
  --cache-entries 4096
```

## Benchmark

高复用（A）：

```bash
python bench/run.py --workload high --output results/bench_high.jsonl
python bench/report.py --input results/bench_high.jsonl --output results/bench_high_report.json
```

低复用（B）：

```bash
python bench/run.py --workload low --output results/bench_low.jsonl
python bench/report.py --input results/bench_low.jsonl --output results/bench_low_report.json
```

## 需要保留的材料

- 启动命令（含 `--tp-size` / `--dp-size`）
- `nvidia-smi` 截图
- server log（含 tp/dp 配置）
- 并发验证输出
- benchmark 的 JSONL + report
