#!/usr/bin/env bash
set -euo pipefail

ROOT="/home/thjiang/sglang/sglang-multigpu-router-bench"
MODEL="/home/thjiang/flash-llm/end2end_inference/models/opt-30b"

cd "$ROOT"

echo "[pipeline] waiting baseline matrix to finish..."
while pgrep -f "python bench/matrix_run.py --model ${MODEL}" >/dev/null; do
  sleep 120
done

echo "[pipeline] baseline done, starting cache-aware stage1 ablation..."
mkdir -p "results/ablation_cacheaware_stage1"
python bench/ablation_run.py \
  --model "$MODEL" \
  --config configs/cluster_2worker_tp1_a100.yaml \
  --num-prompts 80 \
  --concurrency 4,16,32 \
  --reuse low,mid,high \
  --repeats 3 \
  --background-repeat 16 \
  --max-tokens 96 \
  --timeout 300 \
  --ttft-slo-ms 250 \
  --prefix-chars-list 256,512,1024,2048 \
  --cache-entries-list 1024,4096,8192 \
  --cache-load-tolerance-list 0,1,2,3 \
  --router-port-base 19090 \
  --output-root results/ablation_cacheaware_stage1 \
  --skip-existing

echo "[pipeline] stage1 ablation completed."
