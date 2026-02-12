import argparse
import csv
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Tuple

import matplotlib.pyplot as plt


REUSE_ORDER = ["low", "mid", "high"]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--stats-csv", default="results/matrix/stats_summary.csv")
    parser.add_argument("--concurrency", type=int, default=16)
    parser.add_argument("--output-dir", default="results/matrix/plots")
    return parser.parse_args()


def load_metric_table(stats_csv: Path) -> Dict[Tuple[str, str, int, str], float]:
    table: Dict[Tuple[str, str, int, str], float] = {}
    with stats_csv.open("r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            table[(row["policy"], row["reuse"], int(row["concurrency"]), row["metric"])] = float(row["mean"])
    return table


def plot_ttft_p95_vs_reuse(table: Dict[Tuple[str, str, int, str], float], concurrency: int, output_dir: Path) -> None:
    policies = sorted({k[0] for k in table.keys()})
    x = list(range(len(REUSE_ORDER)))

    plt.figure(figsize=(8, 5))
    for policy in policies:
        y = []
        for reuse in REUSE_ORDER:
            key = (policy, reuse, concurrency, "ttft_ms_p95")
            if key in table:
                y.append(table[key])
            else:
                y.append(float("nan"))
        plt.plot(x, y, marker="o", label=policy)

    plt.xticks(x, REUSE_ORDER)
    plt.ylabel("TTFT p95 (ms)")
    plt.xlabel("Reuse level")
    plt.title(f"TTFT p95 vs reuse (concurrency={concurrency})")
    plt.legend()
    plt.grid(alpha=0.2)
    plt.tight_layout()
    plt.savefig(output_dir / f"ttft_p95_vs_reuse_c{concurrency}.png", dpi=160)
    plt.close()


def plot_pareto(table: Dict[Tuple[str, str, int, str], float], concurrency: int, output_dir: Path) -> None:
    points = []
    for policy in sorted({k[0] for k in table.keys()}):
        for reuse in REUSE_ORDER:
            x_key = (policy, reuse, concurrency, "ttft_ms_p95")
            y_key = (policy, reuse, concurrency, "cluster_tps_est")
            if x_key in table and y_key in table:
                points.append((policy, reuse, table[x_key], table[y_key]))

    plt.figure(figsize=(8, 5))
    for policy, reuse, x, y in points:
        plt.scatter(x, y, s=80)
        plt.text(x, y, f"{policy}:{reuse}", fontsize=8)

    plt.xlabel("TTFT p95 (ms)")
    plt.ylabel("Cluster TPS est")
    plt.title(f"Throughput-Latency Pareto (concurrency={concurrency})")
    plt.grid(alpha=0.2)
    plt.tight_layout()
    plt.savefig(output_dir / f"pareto_c{concurrency}.png", dpi=160)
    plt.close()


def plot_cachehit_vs_skew(table: Dict[Tuple[str, str, int, str], float], concurrency: int, output_dir: Path) -> None:
    points = []
    for policy in sorted({k[0] for k in table.keys()}):
        for reuse in REUSE_ORDER:
            x_key = (policy, reuse, concurrency, "cache_hit_pred_ratio")
            y_key = (policy, reuse, concurrency, "worker_skew_ratio")
            if x_key in table and y_key in table:
                points.append((policy, reuse, table[x_key], table[y_key]))

    plt.figure(figsize=(8, 5))
    for policy, reuse, x, y in points:
        plt.scatter(x, y, s=80)
        plt.text(x, y, f"{policy}:{reuse}", fontsize=8)

    plt.xlabel("cache_hit_pred_ratio")
    plt.ylabel("worker_skew_ratio")
    plt.title(f"Cache hit vs load skew (concurrency={concurrency})")
    plt.grid(alpha=0.2)
    plt.tight_layout()
    plt.savefig(output_dir / f"cachehit_vs_skew_c{concurrency}.png", dpi=160)
    plt.close()


def main() -> None:
    args = parse_args()
    stats_csv = Path(args.stats_csv)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    table = load_metric_table(stats_csv)
    plot_ttft_p95_vs_reuse(table, args.concurrency, output_dir)
    plot_pareto(table, args.concurrency, output_dir)
    plot_cachehit_vs_skew(table, args.concurrency, output_dir)
    print(f"plots written to: {output_dir}")


if __name__ == "__main__":
    main()
