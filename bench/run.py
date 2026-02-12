import argparse
import asyncio
import json
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx

from workloads import build_workload


def count_tokens_estimate(text: str) -> int:
    if not text:
        return 0
    return max(1, len(text.split()))


async def stream_chat(
    client: httpx.AsyncClient,
    url: str,
    payload: Dict[str, Any],
) -> Dict[str, Any]:
    start = time.time()
    first_token_at: Optional[float] = None
    output_text = ""

    async with client.stream("POST", url, json=payload) as resp:
        if resp.status_code >= 400:
            end = time.time()
            return {
                "ok": False,
                "status": resp.status_code,
                "request_started_at": round(start, 6),
                "request_ended_at": round(end, 6),
                "total_ms": round((end - start) * 1000, 2),
            }
        router_worker = resp.headers.get("x-router-worker")
        router_reason = resp.headers.get("x-router-reason")
        cache_hit_pred = resp.headers.get("x-router-cache-hit-pred")
        async for line in resp.aiter_lines():
            if not line or not line.startswith("data:"):
                continue
            data = line.split("data:", 1)[1].strip()
            if data == "[DONE]":
                break
            try:
                event = json.loads(data)
            except json.JSONDecodeError:
                continue
            delta = event.get("choices", [{}])[0].get("delta", {})
            content = delta.get("content", "")
            if content:
                if first_token_at is None:
                    first_token_at = time.time()
                output_text += content

    end = time.time()
    ttft_ms = (first_token_at - start) * 1000 if first_token_at else None
    total_ms = (end - start) * 1000
    out_tokens = count_tokens_estimate(output_text)
    tps = out_tokens / max(1e-6, (end - start))
    return {
        "ok": True,
        "router_worker": router_worker,
        "router_reason": router_reason,
        "cache_hit_pred": cache_hit_pred,
        "request_started_at": round(start, 6),
        "request_ended_at": round(end, 6),
        "ttft_ms": round(ttft_ms, 2) if ttft_ms is not None else None,
        "total_ms": round(total_ms, 2),
        "output_tokens_est": out_tokens,
        "throughput_tps_est": round(tps, 2),
        "output_preview": output_text[:200],
    }


async def one_request(
    client: httpx.AsyncClient,
    base_url: str,
    model: str,
    payload: Dict[str, Any],
    sem: asyncio.Semaphore,
) -> Dict[str, Any]:
    async with sem:
        started_at = time.time()
        payload = {**payload, "model": model, "stream": True}
        url = f"{base_url}/chat/completions"
        try:
            result = await stream_chat(client, url, payload)
            return result
        except httpx.HTTPError as exc:
            ended_at = time.time()
            return {
                "ok": False,
                "error": str(exc),
                "request_started_at": round(started_at, 6),
                "request_ended_at": round(ended_at, 6),
                "total_ms": round((ended_at - started_at) * 1000, 2),
            }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8088/v1")
    parser.add_argument("--model", default="meta-llama/Meta-Llama-3-8B-Instruct")
    parser.add_argument("--workload", choices=["high", "mid", "low"], default="high")
    parser.add_argument("--num-prompts", type=int, default=200)
    parser.add_argument("--concurrency", type=int, default=16)
    parser.add_argument("--background-repeat", type=int, default=8)
    parser.add_argument("--max-tokens", type=int, default=64)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--output", default="results/bench_results.jsonl")
    parser.add_argument("--timeout", type=float, default=120.0)
    return parser.parse_args()


async def main() -> None:
    args = parse_args()
    sem = asyncio.Semaphore(args.concurrency)
    workload = build_workload(
        args.workload,
        args.num_prompts,
        background_repeat=args.background_repeat,
        max_tokens=args.max_tokens,
        seed=args.seed,
    )

    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    async with httpx.AsyncClient(timeout=args.timeout) as client:
        tasks = [
            one_request(client, args.base_url, args.model, payload, sem)
            for payload in workload
        ]
        results = await asyncio.gather(*tasks)

    with out_path.open("w", encoding="utf-8") as f:
        for result in results:
            f.write(json.dumps(result) + "\n")

    ok_count = sum(1 for r in results if r.get("ok"))
    print(f"workload={args.workload} total={len(results)} ok={ok_count}")
    print(f"output={out_path}")


if __name__ == "__main__":
    asyncio.run(main())
