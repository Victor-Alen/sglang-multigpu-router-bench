import argparse
import subprocess
import sys
import time
from pathlib import Path
from typing import List

import requests


def parse_csv_int(value: str) -> List[int]:
    return [int(item.strip()) for item in value.split(",") if item.strip()]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", required=True)
    parser.add_argument("--config", default="configs/cluster_2worker_tp1_a100.yaml")
    parser.add_argument("--num-prompts", type=int, default=200)
    parser.add_argument("--concurrency", default="4,16,32")
    parser.add_argument("--reuse", default="low,mid,high")
    parser.add_argument("--repeats", type=int, default=7)
    parser.add_argument("--background-repeat", type=int, default=16)
    parser.add_argument("--max-tokens", type=int, default=96)
    parser.add_argument("--timeout", type=float, default=300.0)
    parser.add_argument("--ttft-slo-ms", type=float, default=250.0)
    parser.add_argument("--prefix-chars-list", default="256,512,1024,2048")
    parser.add_argument("--cache-entries-list", default="1024,4096,8192")
    parser.add_argument("--cache-load-tolerance-list", default="0,1,2,3")
    parser.add_argument("--policy", default="adaptive", choices=["cache-aware", "adaptive"])
    parser.add_argument("--adaptive-load-penalty", type=float, default=1.0)
    parser.add_argument("--adaptive-min-cache-score", type=float, default=1.0)
    parser.add_argument("--adaptive-prefix-weights", default="")
    parser.add_argument("--router-port-base", type=int, default=19090)
    parser.add_argument("--output-root", default="results/ablation_cacheaware")
    parser.add_argument("--rr-url", default="http://127.0.0.1:18088/v1")
    parser.add_argument("--least-url", default="http://127.0.0.1:18089/v1")
    parser.add_argument("--run-baseline", action="store_true")
    parser.add_argument("--skip-existing", action="store_true")
    return parser.parse_args()


def wait_health(port: int, timeout_sec: float = 60.0) -> None:
    deadline = time.time() + timeout_sec
    url = f"http://127.0.0.1:{port}/health"
    while time.time() < deadline:
        try:
            resp = requests.get(url, timeout=2)
            if resp.status_code == 200:
                return
        except requests.RequestException:
            pass
        time.sleep(1)
    raise RuntimeError(f"Router did not become healthy on port {port}")


def run_command(cmd: List[str], workdir: Path) -> None:
    subprocess.run(cmd, cwd=str(workdir), check=True)


def main() -> None:
    args = parse_args()
    repo_root = Path(__file__).resolve().parents[1]
    matrix_py = repo_root / "bench" / "matrix_run.py"
    router_py = repo_root / "router" / "app.py"

    prefix_chars_list = parse_csv_int(args.prefix_chars_list)
    cache_entries_list = parse_csv_int(args.cache_entries_list)
    cache_load_tolerance_list = parse_csv_int(args.cache_load_tolerance_list)

    if args.run_baseline:
        baseline_dir = Path(args.output_root) / "baseline_rr_least"
        baseline_cmd = [
            sys.executable,
            str(matrix_py),
            "--model",
            args.model,
            "--num-prompts",
            str(args.num_prompts),
            "--concurrency",
            args.concurrency,
            "--reuse",
            args.reuse,
            "--policies",
            "rr,least-load",
            "--repeats",
            str(args.repeats),
            "--background-repeat",
            str(args.background_repeat),
            "--max-tokens",
            str(args.max_tokens),
            "--timeout",
            str(args.timeout),
            "--ttft-slo-ms",
            str(args.ttft_slo_ms),
            "--rr-url",
            args.rr_url,
            "--least-url",
            args.least_url,
            "--output-dir",
            str(baseline_dir),
            "--experiment-tag",
            "baseline_rr_least",
            "--run-stats",
        ]
        run_command(baseline_cmd, repo_root)

    combo_idx = 0
    for prefix_chars in prefix_chars_list:
        for cache_entries in cache_entries_list:
            for cache_load_tolerance in cache_load_tolerance_list:
                combo_idx += 1
                port = args.router_port_base + combo_idx
                combo_tag = (
                    f"{args.policy.replace('-', '')}_p{prefix_chars}_e{cache_entries}_l{cache_load_tolerance}"
                )
                combo_dir = Path(args.output_root) / combo_tag
                combo_dir.mkdir(parents=True, exist_ok=True)

                summary_json = combo_dir / "summary.json"
                if args.skip_existing and summary_json.exists():
                    continue

                router_log = combo_dir / "router_cacheaware.log"
                with router_log.open("w", encoding="utf-8") as logf:
                    router_cmd = [
                        sys.executable,
                        str(router_py),
                        "--config",
                        args.config,
                        "--policy",
                        args.policy,
                        "--prefix-chars",
                        str(prefix_chars),
                        "--cache-entries",
                        str(cache_entries),
                        "--cache-load-tolerance",
                        str(cache_load_tolerance),
                        "--port",
                        str(port),
                    ]
                    if args.policy == "adaptive":
                        router_cmd.extend(
                            [
                                "--prefix-chars-candidates",
                                args.prefix_chars_list,
                                "--adaptive-load-penalty",
                                str(args.adaptive_load_penalty),
                                "--adaptive-min-cache-score",
                                str(args.adaptive_min_cache_score),
                            ]
                        )
                        if args.adaptive_prefix_weights:
                            router_cmd.extend(["--adaptive-prefix-weights", args.adaptive_prefix_weights])
                    router_proc = subprocess.Popen(
                        router_cmd,
                        cwd=str(repo_root),
                        stdout=logf,
                        stderr=logf,
                    )

                try:
                    wait_health(port)
                    matrix_cmd = [
                        sys.executable,
                        str(matrix_py),
                        "--model",
                        args.model,
                        "--num-prompts",
                        str(args.num_prompts),
                        "--concurrency",
                        args.concurrency,
                        "--reuse",
                        args.reuse,
                        "--policies",
                        args.policy,
                        "--repeats",
                        str(args.repeats),
                        "--background-repeat",
                        str(args.background_repeat),
                        "--max-tokens",
                        str(args.max_tokens),
                        "--timeout",
                        str(args.timeout),
                        "--ttft-slo-ms",
                        str(args.ttft_slo_ms),
                        "--adaptive-url" if args.policy == "adaptive" else "--cacheaware-url",
                        f"http://127.0.0.1:{port}/v1",
                        "--output-dir",
                        str(combo_dir),
                        "--experiment-tag",
                        combo_tag,
                        "--run-stats",
                    ]
                    run_command(matrix_cmd, repo_root)
                finally:
                    router_proc.terminate()
                    try:
                        router_proc.wait(timeout=15)
                    except subprocess.TimeoutExpired:
                        router_proc.kill()
                        router_proc.wait(timeout=15)

    print(f"ablation output root: {Path(args.output_root).resolve()}")


if __name__ == "__main__":
    main()
