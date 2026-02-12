#!/usr/bin/env bash
set -euo pipefail

MODEL_PATH=${MODEL_PATH:-"meta-llama/Meta-Llama-3-8B-Instruct"}
TP_SIZE=${TP_SIZE:-1}
DP_SIZE=${DP_SIZE:-1}
NUM_WORKERS=${NUM_WORKERS:-2}
BASE_PORT=${BASE_PORT:-30000}
HOST=${HOST:-"0.0.0.0"}
GPU_IDS=${GPU_IDS:-"0,1,2,3"}
LOG_DIR=${LOG_DIR:-"./results/worker_logs"}
SERVER_EXTRA_ARGS=${SERVER_EXTRA_ARGS:-""}

mkdir -p "${LOG_DIR}"

IFS=',' read -r -a GPU_ARRAY <<< "${GPU_IDS}"
TOTAL_GPUS=${#GPU_ARRAY[@]}

EXTRA_ARGS=()
if [[ -n "${SERVER_EXTRA_ARGS}" ]]; then
  read -r -a EXTRA_ARGS <<< "${SERVER_EXTRA_ARGS}"
fi

if (( TP_SIZE < 1 )); then
  echo "TP_SIZE must be >= 1"
  exit 1
fi

for ((i=0; i<NUM_WORKERS; i++)); do
  start=$((i * TP_SIZE))
  end=$((start + TP_SIZE - 1))
  if (( end >= TOTAL_GPUS )); then
    echo "Not enough GPUs for worker ${i}. Need ${TP_SIZE} GPUs per worker."
    exit 1
  fi

  GPU_SLICE=$(IFS=','; echo "${GPU_ARRAY[*]:start:TP_SIZE}")
  PORT=$((BASE_PORT + i))
  LOG_FILE="${LOG_DIR}/worker_${i}.log"

  echo "Starting worker ${i} on GPUs [${GPU_SLICE}] port ${PORT}"
  CUDA_VISIBLE_DEVICES="${GPU_SLICE}" \
    python -m sglang.launch_server \
      --model-path "${MODEL_PATH}" \
      --tp-size "${TP_SIZE}" \
      --dp-size "${DP_SIZE}" \
      --host "${HOST}" \
      --port "${PORT}" \
      "${EXTRA_ARGS[@]}" \
      >"${LOG_FILE}" 2>&1 &
done

echo "Launched ${NUM_WORKERS} workers. Logs in ${LOG_DIR}" 
