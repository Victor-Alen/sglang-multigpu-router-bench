import argparse
import asyncio
import time
from typing import Any, Dict, List

import httpx


def build_payload(model: str, prompt: str) -> Dict[str, Any]:
    return {
        "model": model,
        "messages": [
            {"role": "system", "content": "You are a concise assistant."},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.2,
        "max_tokens": 128,
    }


async def one_request(
    client: httpx.AsyncClient,
    base_url: str,
    payload: Dict[str, Any],
    sem: asyncio.Semaphore,
    idx: int,
) -> Dict[str, Any]:
    async with sem:
        start = time.time()
        resp = await client.post(f"{base_url}/chat/completions", json=payload)
        latency_ms = (time.time() - start) * 1000
        return {
            "idx": idx,
            "ok": resp.status_code < 400,
            "status": resp.status_code,
            "latency_ms": round(latency_ms, 2),
            "text": resp.json().get("choices", [{}])[0].get("message", {}).get("content", ""),
        }


async def run(args: argparse.Namespace) -> None:
    sem = asyncio.Semaphore(args.concurrency)
    payload = build_payload(args.model, args.prompt)
    async with httpx.AsyncClient(timeout=args.timeout) as client:
        tasks = [
            one_request(client, args.base_url, payload, sem, idx)
            for idx in range(args.requests)
        ]
        results = await asyncio.gather(*tasks, return_exceptions=False)

    ok = [r for r in results if r["ok"]]
    latencies = [r["latency_ms"] for r in ok]
    p50 = sorted(latencies)[len(latencies) // 2] if latencies else 0
    p95 = sorted(latencies)[int(len(latencies) * 0.95) - 1] if latencies else 0

    print(f"total={len(results)} ok={len(ok)} p50_ms={p50} p95_ms={p95}")
    if ok:
        print(f"sample: {ok[0]['text'][:200]}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:30000/v1")
    parser.add_argument("--model", default="meta-llama/Meta-Llama-3-8B-Instruct")
    parser.add_argument("--prompt", default="Explain quantum computing in simple terms.")
    parser.add_argument("--concurrency", type=int, default=8)
    parser.add_argument("--requests", type=int, default=32)
    parser.add_argument("--timeout", type=float, default=60.0)
    return parser.parse_args()


if __name__ == "__main__":
    asyncio.run(run(parse_args()))
