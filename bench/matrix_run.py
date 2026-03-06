import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Dict, List


def parse_csv_str(value: str) -> List[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


def parse_csv_int(value: str) -> List[int]:
    return [int(item.strip()) for item in value.split(",") if item.strip()]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", required=True)
    parser.add_argument("--num-prompts", type=int, default=200)
    parser.add_argument("--concurrency", default="4,16,32")
    parser.add_argument("--reuse", default="low,mid,high")
    parser.add_argument("--policies", default="rr,least-load,cache-aware")
    parser.add_argument("--repeats", type=int, default=7)
    parser.add_argument("--seed-base", type=int, default=20260212)
    parser.add_argument("--background-repeat", type=int, default=16)
    parser.add_argument("--max-tokens", type=int, default=96)
    parser.add_argument("--timeout", type=float, default=300.0)
    parser.add_argument("--ttft-slo-ms", type=float, default=250.0)
    parser.add_argument("--rr-url", default="http://127.0.0.1:18088/v1")
    parser.add_argument("--least-url", default="http://127.0.0.1:18089/v1")
    parser.add_argument("--cacheaware-url", default="http://127.0.0.1:18090/v1")
    parser.add_argument("--adaptive-url", default="http://127.0.0.1:18091/v1")
    parser.add_argument("--output-dir", default="results/matrix")
    parser.add_argument("--experiment-tag", default="")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--skip-existing", action="store_true")
    parser.add_argument("--run-stats", action="store_true")
    return parser.parse_args()


def policy_to_url(args: argparse.Namespace) -> Dict[str, str]:
    return {
        "rr": args.rr_url,
        "least-load": args.least_url,
        "cache-aware": args.cacheaware_url,
        "adaptive": args.adaptive_url,
    }


def safe_policy_name(policy: str) -> str:
    return policy.replace("-", "")


def run_command(cmd: List[str], workdir: Path) -> None:
    subprocess.run(cmd, cwd=str(workdir), check=True)


def load_existing_manifest(manifest_path: Path) -> Dict[str, dict]:
    rows_by_stem: Dict[str, dict] = {}
    if not manifest_path.exists():
        return rows_by_stem
    with manifest_path.open("r", encoding="utf-8") as f:
        for line in f:
            row = json.loads(line)
            report_path = Path(str(row.get("report_path", "")))
            stem = report_path.name.replace("_report.json", "") if report_path.name else ""
            if stem:
                rows_by_stem[stem] = row
    return rows_by_stem


def main() -> None:
    args = parse_args()
    repo_root = Path(__file__).resolve().parents[1]
    out_root = (repo_root / args.output_dir).resolve()
    raw_dir = out_root / "raw"
    report_dir = out_root / "reports"
    raw_dir.mkdir(parents=True, exist_ok=True)
    report_dir.mkdir(parents=True, exist_ok=True)

    run_py = repo_root / "bench" / "run.py"
    report_py = repo_root / "bench" / "report.py"
    stats_py = repo_root / "bench" / "stats.py"

    reuse_levels = parse_csv_str(args.reuse)
    conc_levels = parse_csv_int(args.concurrency)
    policies = parse_csv_str(args.policies)
    policy_urls = policy_to_url(args)

    manifest_path = out_root / "manifest.jsonl"
    existing_rows = load_existing_manifest(manifest_path) if args.resume else {}
    rows: Dict[str, dict] = dict(existing_rows)

    def upsert_row(stem: str, row: dict) -> None:
        rows[stem] = row

    if manifest_path.exists() and args.resume:
        manifest_mode = "a"
    else:
        manifest_mode = "w"
    manifest_file = manifest_path.open(manifest_mode, encoding="utf-8")

    for policy in policies:
        if policy not in policy_urls:
            raise ValueError(f"Unsupported policy in matrix: {policy}")
        base_url = policy_urls[policy]

        for reuse in reuse_levels:
            for concurrency in conc_levels:
                for rep in range(1, args.repeats + 1):
                    seed = args.seed_base + rep
                    policy_tag = safe_policy_name(policy)
                    stem = f"{policy_tag}_{reuse}_c{concurrency}_r{rep}"
                    jsonl_path = raw_dir / f"{stem}.jsonl"
                    report_path = report_dir / f"{stem}_report.json"

                    if args.skip_existing and jsonl_path.exists() and report_path.exists():
                        report_data = json.loads(report_path.read_text(encoding="utf-8"))
                        row = {
                            "policy": policy,
                            "reuse": reuse,
                            "concurrency": concurrency,
                            "repeat_idx": rep,
                            "seed": seed,
                            "experiment_tag": args.experiment_tag,
                            "jsonl_path": str(jsonl_path),
                            "report_path": str(report_path),
                            **report_data,
                        }
                        if stem not in rows:
                            manifest_file.write(json.dumps(row) + "\n")
                            manifest_file.flush()
                        upsert_row(stem, row)
                        continue

                    run_cmd = [
                        sys.executable,
                        str(run_py),
                        "--base-url",
                        base_url,
                        "--model",
                        args.model,
                        "--workload",
                        reuse,
                        "--num-prompts",
                        str(args.num_prompts),
                        "--concurrency",
                        str(concurrency),
                        "--background-repeat",
                        str(args.background_repeat),
                        "--max-tokens",
                        str(args.max_tokens),
                        "--seed",
                        str(seed),
                        "--timeout",
                        str(args.timeout),
                        "--output",
                        str(jsonl_path),
                    ]
                    run_command(run_cmd, repo_root)

                    report_cmd = [
                        sys.executable,
                        str(report_py),
                        "--input",
                        str(jsonl_path),
                        "--output",
                        str(report_path),
                        "--ttft-slo-ms",
                        str(args.ttft_slo_ms),
                    ]
                    run_command(report_cmd, repo_root)

                    report_data = json.loads(report_path.read_text(encoding="utf-8"))
                    row = {
                        "policy": policy,
                        "reuse": reuse,
                        "concurrency": concurrency,
                        "repeat_idx": rep,
                        "seed": seed,
                        "experiment_tag": args.experiment_tag,
                        "jsonl_path": str(jsonl_path),
                        "report_path": str(report_path),
                        **report_data,
                    }
                    manifest_file.write(json.dumps(row) + "\n")
                    manifest_file.flush()
                    upsert_row(stem, row)

    manifest_file.close()

    if len(rows) > 0:
        with manifest_path.open("w", encoding="utf-8") as f:
            ordered_rows = sorted(
                rows.values(),
                key=lambda r: (
                    str(r.get("policy", "")),
                    str(r.get("reuse", "")),
                    int(r.get("concurrency", 0)),
                    int(r.get("repeat_idx", 0)),
                ),
            )
            for row in ordered_rows:
                f.write(json.dumps(row) + "\n")

    summary_path = out_root / "summary.json"
    summary_path.write_text(
        json.dumps(
            {
                "rows": len(rows),
                "policies": policies,
                "reuse": reuse_levels,
                "concurrency": conc_levels,
                "repeats": args.repeats,
                "manifest": str(manifest_path),
                "experiment_tag": args.experiment_tag,
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    if args.run_stats:
        stats_cmd = [
            sys.executable,
            str(stats_py),
            "--manifest",
            str(manifest_path),
            "--output-json",
            str(out_root / "stats_summary.json"),
            "--output-csv",
            str(out_root / "stats_summary.csv"),
        ]
        run_command(stats_cmd, repo_root)

    print(f"matrix manifest: {manifest_path}")
    print(f"matrix summary:  {summary_path}")


if __name__ == "__main__":
    main()
