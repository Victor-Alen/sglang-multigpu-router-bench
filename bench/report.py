import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Dict, List, Optional


def percentile(values: List[float], p: float) -> Optional[float]:
    if not values:
        return None
    values = sorted(values)
    idx = int(round((p / 100.0) * (len(values) - 1)))
    return values[idx]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", default="results/bench_results.jsonl")
    parser.add_argument("--output", default="results/bench_report.json")
    parser.add_argument("--ttft-slo-ms", type=float, default=250.0)
    return parser.parse_args()


def parse_cache_hit_pred(value: object) -> int:
    if value is None:
        return 0
    if isinstance(value, (int, float)):
        return int(value)
    if isinstance(value, str):
        try:
            return int(float(value))
        except ValueError:
            return 0
    return 0


def parse_float(value: object) -> Optional[float]:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value)
        except ValueError:
            return None
    return None


def compute_makespan_sec(rows: List[Dict[str, object]]) -> Optional[float]:
    starts = [v for r in rows if (v := parse_float(r.get("request_started_at"))) is not None]
    ends = [v for r in rows if (v := parse_float(r.get("request_ended_at"))) is not None]
    if not starts or not ends:
        return None
    span = max(ends) - min(starts)
    return max(span, 1e-6)


def main() -> None:
    args = parse_args()
    path = Path(args.input)
    rows = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            rows.append(json.loads(line))

    ok_rows = [r for r in rows if r.get("ok")]
    ttft = [r["ttft_ms"] for r in ok_rows if r.get("ttft_ms") is not None]
    tps = [r["throughput_tps_est"] for r in ok_rows if r.get("throughput_tps_est")]
    output_tokens = [int(r.get("output_tokens_est", 0)) for r in ok_rows]

    makespan_sec = compute_makespan_sec(rows)
    total_output_tokens = sum(output_tokens)
    cluster_tps_est = (total_output_tokens / makespan_sec) if makespan_sec else None

    ttft_slo_ok = [r for r in ok_rows if r.get("ttft_ms") is not None and float(r["ttft_ms"]) <= args.ttft_slo_ms]
    ttft_slo_ok_count = len(ttft_slo_ok)
    ttft_slo_goodput_rps = (ttft_slo_ok_count / makespan_sec) if makespan_sec else None
    ttft_slo_goodput_tps = (
        sum(int(r.get("output_tokens_est", 0)) for r in ttft_slo_ok) / makespan_sec if makespan_sec else None
    )

    cache_hit_preds = [parse_cache_hit_pred(r.get("cache_hit_pred")) for r in ok_rows]
    cache_hit_pred_ratio = (
        sum(1 for v in cache_hit_preds if v > 0) / len(cache_hit_preds) if cache_hit_preds else None
    )

    worker_counts = Counter(r.get("router_worker") for r in ok_rows if r.get("router_worker"))
    max_worker = max(worker_counts.values()) if worker_counts else 0
    worker_skew_ratio = (max_worker / len(ok_rows)) if ok_rows else None

    report = {
        "total": len(rows),
        "ok": len(ok_rows),
        "ttft_ms_p50": percentile(ttft, 50),
        "ttft_ms_p95": percentile(ttft, 95),
        "ttft_ms_p99": percentile(ttft, 99),
        "throughput_tps_p50": percentile(tps, 50),
        "throughput_tps_p95": percentile(tps, 95),
        "throughput_tps_p99": percentile(tps, 99),
        "total_output_tokens_est": total_output_tokens,
        "makespan_sec": round(makespan_sec, 6) if makespan_sec else None,
        "cluster_tps_est": round(cluster_tps_est, 3) if cluster_tps_est is not None else None,
        "ttft_slo_ms": args.ttft_slo_ms,
        "ttft_slo_ok": ttft_slo_ok_count,
        "ttft_slo_goodput_rps": round(ttft_slo_goodput_rps, 3) if ttft_slo_goodput_rps is not None else None,
        "ttft_slo_goodput_tps": round(ttft_slo_goodput_tps, 3) if ttft_slo_goodput_tps is not None else None,
        "cache_hit_pred_ratio": round(cache_hit_pred_ratio, 4) if cache_hit_pred_ratio is not None else None,
        "worker_counts": dict(worker_counts),
        "worker_skew_ratio": round(worker_skew_ratio, 4) if worker_skew_ratio is not None else None,
    }

    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
