import argparse
import csv
import json
import math
import random
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Optional, Tuple


def parse_csv_str(value: str) -> List[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", default="results/matrix/manifest.jsonl")
    parser.add_argument("--output-json", default="results/matrix/stats_summary.json")
    parser.add_argument("--output-csv", default="results/matrix/stats_summary.csv")
    parser.add_argument(
        "--metrics",
        default=(
            "ttft_ms_p95,ttft_ms_p99,cluster_tps_est,"
            "ttft_slo_goodput_rps,ttft_slo_goodput_tps,"
            "cache_hit_pred_ratio,worker_skew_ratio"
        ),
    )
    parser.add_argument("--bootstrap-samples", type=int, default=2000)
    parser.add_argument("--ci-level", type=float, default=0.95)
    parser.add_argument("--seed", type=int, default=42)
    return parser.parse_args()


def mean(values: List[float]) -> float:
    return sum(values) / len(values)


def stddev(values: List[float]) -> float:
    if len(values) < 2:
        return 0.0
    mu = mean(values)
    var = sum((x - mu) ** 2 for x in values) / (len(values) - 1)
    return math.sqrt(var)


def bootstrap_ci(
    values: List[float],
    samples: int,
    ci_level: float,
    seed: int,
) -> Tuple[float, float]:
    rng = random.Random(seed)
    boots = []
    n = len(values)
    for _ in range(samples):
        sample = [values[rng.randrange(0, n)] for _ in range(n)]
        boots.append(mean(sample))
    boots.sort()
    alpha = (1.0 - ci_level) / 2.0
    lo_idx = max(0, int(alpha * (samples - 1)))
    hi_idx = min(samples - 1, int((1.0 - alpha) * (samples - 1)))
    return boots[lo_idx], boots[hi_idx]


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


def main() -> None:
    args = parse_args()
    metric_names = parse_csv_str(args.metrics)

    manifest_path = Path(args.manifest)
    rows = []
    with manifest_path.open("r", encoding="utf-8") as f:
        for line in f:
            rows.append(json.loads(line))

    groups: Dict[Tuple[str, str, int], List[dict]] = defaultdict(list)
    for row in rows:
        groups[(row["policy"], row["reuse"], int(row["concurrency"]))].append(row)

    summary = {
        "manifest": str(manifest_path),
        "groups": [],
        "metrics": metric_names,
        "ci_level": args.ci_level,
        "bootstrap_samples": args.bootstrap_samples,
    }

    csv_rows = []
    for (policy, reuse, concurrency), group_rows in sorted(groups.items()):
        group_out = {
            "policy": policy,
            "reuse": reuse,
            "concurrency": concurrency,
            "repeats": len(group_rows),
            "metrics": {},
        }
        for metric in metric_names:
            values = []
            for row in group_rows:
                val = parse_float(row.get(metric))
                if val is not None:
                    values.append(val)
            if not values:
                continue

            metric_mean = mean(values)
            metric_std = stddev(values)
            ci_low, ci_high = bootstrap_ci(
                values,
                samples=args.bootstrap_samples,
                ci_level=args.ci_level,
                seed=args.seed + hash((policy, reuse, concurrency, metric)) % 100000,
            )
            metric_out = {
                "n": len(values),
                "mean": round(metric_mean, 6),
                "std": round(metric_std, 6),
                "ci_low": round(ci_low, 6),
                "ci_high": round(ci_high, 6),
                "raw": values,
            }
            group_out["metrics"][metric] = metric_out

            csv_rows.append(
                {
                    "policy": policy,
                    "reuse": reuse,
                    "concurrency": concurrency,
                    "metric": metric,
                    "n": len(values),
                    "mean": metric_out["mean"],
                    "std": metric_out["std"],
                    "ci_low": metric_out["ci_low"],
                    "ci_high": metric_out["ci_high"],
                }
            )

        summary["groups"].append(group_out)

    output_json = Path(args.output_json)
    output_json.parent.mkdir(parents=True, exist_ok=True)
    output_json.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    output_csv = Path(args.output_csv)
    output_csv.parent.mkdir(parents=True, exist_ok=True)
    with output_csv.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["policy", "reuse", "concurrency", "metric", "n", "mean", "std", "ci_low", "ci_high"],
        )
        writer.writeheader()
        writer.writerows(csv_rows)

    print(f"stats json: {output_json}")
    print(f"stats csv:  {output_csv}")


if __name__ == "__main__":
    main()
