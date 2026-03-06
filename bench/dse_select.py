import argparse
import csv
import json
from pathlib import Path
from typing import Dict, List, Tuple


def load_stats_csv(path: Path) -> Dict[Tuple[str, str, int, str], float]:
    table: Dict[Tuple[str, str, int, str], float] = {}
    with path.open("r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            key = (row["policy"], row["reuse"], int(row["concurrency"]), row["metric"])
            table[key] = float(row["mean"])
    return table


def mean(values: List[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def parse_csv_str(value: str) -> List[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


def parse_csv_int(value: str) -> List[int]:
    return [int(item.strip()) for item in value.split(",") if item.strip()]


def evaluate_candidate(
    baseline: Dict[Tuple[str, str, int, str], float],
    candidate: Dict[Tuple[str, str, int, str], float],
    policy_name: str,
    reuse_levels: List[str],
    conc_levels: List[int],
) -> Dict[str, float]:
    if "high" not in reuse_levels or "low" not in reuse_levels:
        raise ValueError("reuse levels must include both high and low for DSE scoring")

    high_improve_ttft = []
    low_degrade_ttft = []
    low_degrade_tps = []
    skew_mid_high = []

    for c in conc_levels:
        rr_high_ttft = baseline[("rr", "high", c, "ttft_ms_p95")]
        cand_high_ttft = candidate[(policy_name, "high", c, "ttft_ms_p95")]
        high_improve_ttft.append((rr_high_ttft - cand_high_ttft) / rr_high_ttft)

        rr_low_ttft = baseline[("rr", "low", c, "ttft_ms_p95")]
        cand_low_ttft = candidate[(policy_name, "low", c, "ttft_ms_p95")]
        low_degrade_ttft.append((cand_low_ttft - rr_low_ttft) / rr_low_ttft)

        rr_low_tps = baseline[("rr", "low", c, "cluster_tps_est")]
        cand_low_tps = candidate[(policy_name, "low", c, "cluster_tps_est")]
        low_degrade_tps.append((rr_low_tps - cand_low_tps) / rr_low_tps)

        if "mid" in reuse_levels:
            skew_mid_high.append(candidate[(policy_name, "mid", c, "worker_skew_ratio")])
        skew_mid_high.append(candidate[(policy_name, "high", c, "worker_skew_ratio")])

    high_improve = mean(high_improve_ttft)
    low_ttft_penalty = max(0.0, mean(low_degrade_ttft) - 0.05)
    low_tps_penalty = max(0.0, mean(low_degrade_tps) - 0.05)
    skew_penalty = max(0.0, mean(skew_mid_high) - 0.75)

    score = (
        100.0 * high_improve
        - 50.0 * low_ttft_penalty
        - 40.0 * low_tps_penalty
        - 20.0 * skew_penalty
    )
    return {
        "score": score,
        "high_reuse_ttft_p95_improve_vs_rr": high_improve,
        "low_reuse_ttft_p95_degrade_vs_rr": mean(low_degrade_ttft),
        "low_reuse_cluster_tps_degrade_vs_rr": mean(low_degrade_tps),
        "mid_high_skew_ratio": mean(skew_mid_high),
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--baseline-stats-csv",
        default="results/matrix_full_a100_opt30b/stats_summary.csv",
    )
    parser.add_argument(
        "--ablation-root",
        default="results/ablation_cacheaware_stage1",
    )
    parser.add_argument("--policy", default="adaptive")
    parser.add_argument("--reuse", default="low,high")
    parser.add_argument("--concurrency", default="16,32")
    parser.add_argument("--output-json", default="results/ablation_cacheaware_stage1/dse_rank.json")
    parser.add_argument("--output-csv", default="results/ablation_cacheaware_stage1/dse_rank.csv")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    reuse_levels = parse_csv_str(args.reuse)
    conc_levels = parse_csv_int(args.concurrency)
    baseline_path = Path(args.baseline_stats_csv)
    baseline = load_stats_csv(baseline_path)

    ablation_root = Path(args.ablation_root)
    candidates = []
    for child in sorted(ablation_root.iterdir()):
        if not child.is_dir():
            continue
        stats_csv = child / "stats_summary.csv"
        if not stats_csv.exists():
            continue
        table = load_stats_csv(stats_csv)
        try:
            eval_res = evaluate_candidate(
                baseline,
                table,
                args.policy,
                reuse_levels=reuse_levels,
                conc_levels=conc_levels,
            )
        except (KeyError, ValueError):
            continue
        candidates.append({
            "combo": child.name,
            "stats_csv": str(stats_csv),
            **eval_res,
        })

    candidates.sort(key=lambda x: x["score"], reverse=True)

    output_json = Path(args.output_json)
    output_json.parent.mkdir(parents=True, exist_ok=True)
    output_json.write_text(json.dumps(candidates, indent=2), encoding="utf-8")

    output_csv = Path(args.output_csv)
    with output_csv.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "combo",
                "score",
                "high_reuse_ttft_p95_improve_vs_rr",
                "low_reuse_ttft_p95_degrade_vs_rr",
                "low_reuse_cluster_tps_degrade_vs_rr",
                "mid_high_skew_ratio",
                "stats_csv",
            ],
        )
        writer.writeheader()
        writer.writerows(candidates)

    if candidates:
        print("best combo:", candidates[0]["combo"])
        print("score:", round(candidates[0]["score"], 4))
    else:
        print("no completed ablation candidates found")


if __name__ == "__main__":
    main()
