import random
from typing import Dict, List


DEFAULT_SYSTEM = "You are a precise and concise assistant."


def _long_background(repeat: int = 8) -> str:
    base = (
        "SGLang is a high-performance serving framework for large language models. "
        "It supports tensor parallelism, data parallelism, and cache-aware scheduling. "
        "Prefix reuse can reduce prefill cost and improve time to first token."
    )
    return "\n".join([base] * repeat)


def high_reuse_prompts(n: int, background_repeat: int = 8, max_tokens: int = 64) -> List[Dict[str, object]]:
    background = _long_background(background_repeat)
    prompts = []
    for i in range(n):
        prompts.append(
            {
                "messages": [
                    {"role": "system", "content": DEFAULT_SYSTEM},
                    {"role": "user", "content": background},
                    {"role": "user", "content": f"Question {i + 1}: summarize key points."},
                ],
                "max_tokens": max_tokens,
            }
        )
    return prompts


def mid_reuse_prompts(n: int, background_repeat: int = 8, max_tokens: int = 64) -> List[Dict[str, object]]:
    backgrounds = [
        _long_background(max(2, background_repeat - 3)),
        _long_background(max(2, background_repeat - 2)),
        _long_background(max(2, background_repeat - 1)),
        _long_background(background_repeat),
    ]
    prompts = []
    for i in range(n):
        background = backgrounds[i % len(backgrounds)]
        prompts.append(
            {
                "messages": [
                    {"role": "system", "content": DEFAULT_SYSTEM},
                    {"role": "user", "content": background},
                    {
                        "role": "user",
                        "content": f"Question {i + 1}: list two serving tradeoffs and one mitigation.",
                    },
                ],
                "max_tokens": max_tokens,
            }
        )
    return prompts


def low_reuse_prompts(n: int, max_tokens: int = 64) -> List[Dict[str, object]]:
    seeds = [
        "Explain the tradeoff between latency and throughput in LLM serving.",
        "Describe how radix attention helps prefix caching.",
        "What are the main differences between TP and DP?",
        "Summarize a process for load balancing in distributed systems.",
        "Explain backpressure and queueing in a router.",
    ]
    prompts = []
    for i in range(n):
        prompt = random.choice(seeds) + f" (variant {i + 1})"
        prompts.append(
            {
                "messages": [
                    {"role": "system", "content": DEFAULT_SYSTEM},
                    {"role": "user", "content": prompt},
                ],
                "max_tokens": max_tokens,
            }
        )
    return prompts


def build_workload(
    kind: str,
    n: int,
    background_repeat: int = 8,
    max_tokens: int = 64,
    seed: int = 42,
) -> List[Dict[str, object]]:
    random.seed(seed)
    if kind == "high":
        return high_reuse_prompts(n, background_repeat=background_repeat, max_tokens=max_tokens)
    if kind == "mid":
        return mid_reuse_prompts(n, background_repeat=background_repeat, max_tokens=max_tokens)
    if kind == "low":
        return low_reuse_prompts(n, max_tokens=max_tokens)
    raise ValueError(f"Unknown workload: {kind}")
