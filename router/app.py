import argparse
import asyncio
import time
from dataclasses import dataclass
from typing import Any, AsyncIterator, Dict, List, Optional

import httpx
import yaml
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse

from metrics import RouterMetrics
from policy import CacheTracker, build_policy, fingerprint_prompt


@dataclass
class WorkerState:
    name: str
    base_url: str
    in_flight: int
    healthy: bool
    cache_tracker: CacheTracker


def extract_prompt(payload: Dict[str, Any]) -> str:
    if "messages" in payload:
        parts = []
        for msg in payload.get("messages", []):
            role = msg.get("role", "")
            content = msg.get("content", "")
            parts.append(f"{role}:{content}")
        return "\n".join(parts)
    return payload.get("prompt", "") or ""


def load_workers(config_path: str, cache_entries: int) -> List[WorkerState]:
    with open(config_path, "r", encoding="utf-8") as f:
        raw = yaml.safe_load(f) or {}
    workers = []
    for item in raw.get("workers", []):
        name = item.get("name") or item["base_url"]
        workers.append(
            WorkerState(
                name=name,
                base_url=item["base_url"].rstrip("/"),
                in_flight=0,
                healthy=True,
                cache_tracker=CacheTracker(cache_entries),
            )
        )
    if not workers:
        raise ValueError("No workers found in config")
    return workers


def parse_csv_int(value: str) -> List[int]:
    return [int(item.strip()) for item in value.split(",") if item.strip()]


def parse_csv_float(value: str) -> List[float]:
    return [float(item.strip()) for item in value.split(",") if item.strip()]


def build_adaptive_prefix_weights(args: argparse.Namespace) -> Dict[int, float]:
    candidates = parse_csv_int(args.prefix_chars_candidates) if args.prefix_chars_candidates else [args.prefix_chars]
    candidates = sorted({c for c in candidates if c > 0})
    if not candidates:
        candidates = [args.prefix_chars]

    if args.adaptive_prefix_weights:
        raw_weights = parse_csv_float(args.adaptive_prefix_weights)
        if len(raw_weights) != len(candidates):
            raise ValueError("adaptive-prefix-weights length must match prefix-chars-candidates length")
        return {c: w for c, w in zip(candidates, raw_weights)}

    max_prefix = float(max(candidates))
    return {c: (float(c) / max_prefix) for c in candidates}


def create_app(args: argparse.Namespace) -> FastAPI:
    app = FastAPI()
    workers = load_workers(args.config, args.cache_entries)
    prefix_weights = build_adaptive_prefix_weights(args)
    prefix_candidates = sorted(prefix_weights.keys())
    policy = build_policy(
        args.policy,
        cache_load_tolerance=args.cache_load_tolerance,
        adaptive_load_penalty=args.adaptive_load_penalty,
        adaptive_min_cache_score=args.adaptive_min_cache_score,
        adaptive_prefix_weights=prefix_weights,
    )
    metrics = RouterMetrics()
    semaphore = asyncio.Semaphore(args.max_in_flight)

    app.state.workers = workers
    app.state.policy = policy
    app.state.metrics = metrics
    app.state.semaphore = semaphore
    app.state.args = args
    app.state.prefix_candidates = prefix_candidates
    app.state.prefix_weights = prefix_weights
    app.state.client = httpx.AsyncClient(timeout=args.timeout)

    async def healthcheck_loop() -> None:
        while True:
            await asyncio.sleep(args.health_interval)
            for worker in workers:
                try:
                    resp = await app.state.client.get(f"{worker.base_url}/health")
                    worker.healthy = resp.status_code == 200
                except httpx.HTTPError:
                    worker.healthy = False

    @app.on_event("startup")
    async def _startup() -> None:
        asyncio.create_task(healthcheck_loop())

    @app.on_event("shutdown")
    async def _shutdown() -> None:
        await app.state.client.aclose()

    @app.get("/health")
    async def health() -> Dict[str, str]:
        return {"status": "ok"}

    @app.get("/metrics")
    async def router_metrics() -> Dict[str, object]:
        return metrics.snapshot()

    def choose_worker(fingerprint: Optional[str], dynamic_fingerprints: Optional[Dict[int, str]]) -> WorkerState:
        healthy = [w for w in workers if w.healthy]
        if not healthy:
            healthy = workers
        return policy.select(healthy, fingerprint, dynamic_fingerprints=dynamic_fingerprints)

    def route_reason(worker: WorkerState, fingerprint: Optional[str]) -> str:
        if args.policy != "cache-aware":
            return args.policy
        if not fingerprint:
            return "cache-aware:missing-prefix"
        score = worker.cache_tracker.score(fingerprint)
        return "cache-aware:hit" if score > 0 else "cache-aware:miss"

    @app.post("/v1/chat/completions")
    async def chat_completions(request: Request) -> Any:
        payload = await request.json()
        prompt = extract_prompt(payload)
        fingerprint = fingerprint_prompt(prompt, args.prefix_chars) if prompt else None
        dynamic_fingerprints = (
            {prefix_chars: fingerprint_prompt(prompt, prefix_chars) for prefix_chars in app.state.prefix_candidates}
            if prompt
            else None
        )
        record_fingerprints = list((dynamic_fingerprints or {}).values()) if dynamic_fingerprints else []
        if fingerprint and fingerprint not in record_fingerprints:
            record_fingerprints.append(fingerprint)

        async with semaphore:
            worker = choose_worker(fingerprint, dynamic_fingerprints)
            worker.in_flight += 1
            metrics.set_in_flight(worker.name, worker.in_flight)

            async def finalize(latency_ms: float, ok: bool) -> None:
                worker.in_flight -= 1
                metrics.set_in_flight(worker.name, worker.in_flight)
                metrics.record_request(worker.name, latency_ms, ok)
                if ok:
                    for fp in record_fingerprints:
                        worker.cache_tracker.record(fp)

            for attempt in range(args.max_retries + 1):
                start = time.time()
                try:
                    url = f"{worker.base_url}/v1/chat/completions"
                    if payload.get("stream"):
                        req = app.state.client.build_request("POST", url, json=payload)
                        stream = await app.state.client.send(req, stream=True)
                        ok = stream.status_code < 400

                        async def streamer() -> AsyncIterator[bytes]:
                            try:
                                async for chunk in stream.aiter_bytes():
                                    yield chunk
                            finally:
                                latency_ms = (time.time() - start) * 1000
                                await finalize(latency_ms, ok)
                                await stream.aclose()

                        headers = {
                            "x-router-worker": worker.name,
                            "x-router-reason": route_reason(worker, fingerprint),
                            "x-router-cache-hit-pred": str(worker.cache_tracker.score(fingerprint) if fingerprint else 0),
                        }
                        return StreamingResponse(streamer(), headers=headers, status_code=stream.status_code)

                    resp = await app.state.client.post(url, json=payload)
                    ok = resp.status_code < 400
                    latency_ms = (time.time() - start) * 1000
                    await finalize(latency_ms, ok)

                    headers = {
                        "x-router-worker": worker.name,
                        "x-router-reason": route_reason(worker, fingerprint),
                        "x-router-cache-hit-pred": str(worker.cache_tracker.score(fingerprint) if fingerprint else 0),
                    }
                    return JSONResponse(resp.json(), status_code=resp.status_code, headers=headers)
                except httpx.HTTPError as exc:
                    if attempt >= args.max_retries:
                        latency_ms = (time.time() - start) * 1000
                        await finalize(latency_ms, False)
                        raise HTTPException(status_code=502, detail=str(exc))
                    await asyncio.sleep(args.retry_backoff)

    return app


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True, help="Path to configs/cluster.yaml")
    parser.add_argument("--policy", default="rr", choices=["rr", "least-load", "cache-aware", "adaptive"])
    parser.add_argument("--max-in-flight", type=int, default=64)
    parser.add_argument("--max-retries", type=int, default=1)
    parser.add_argument("--retry-backoff", type=float, default=0.1)
    parser.add_argument("--prefix-chars", type=int, default=512)
    parser.add_argument("--prefix-chars-candidates", default="256,512,1024,2048")
    parser.add_argument("--cache-entries", type=int, default=2048)
    parser.add_argument("--cache-load-tolerance", type=int, default=1)
    parser.add_argument("--adaptive-load-penalty", type=float, default=1.0)
    parser.add_argument("--adaptive-min-cache-score", type=float, default=1.0)
    parser.add_argument("--adaptive-prefix-weights", default="")
    parser.add_argument("--health-interval", type=float, default=5.0)
    parser.add_argument("--timeout", type=float, default=60.0)
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8088)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    app = create_app(args)
    import uvicorn

    uvicorn.run(app, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
