import hashlib
import itertools
from collections import deque
from dataclasses import dataclass
from typing import Deque, Dict, Mapping, Optional, Protocol, Sequence, TypeVar


@dataclass
class CacheTracker:
    max_entries: int
    _queue: Deque[str]
    _counts: Dict[str, int]

    def __init__(self, max_entries: int) -> None:
        self.max_entries = max_entries
        self._queue = deque()
        self._counts = {}

    def record(self, fingerprint: str) -> None:
        if fingerprint in self._counts:
            self._counts[fingerprint] += 1
            self._queue.append(fingerprint)
            return
        self._counts[fingerprint] = 1
        self._queue.append(fingerprint)
        self._evict_if_needed()

    def score(self, fingerprint: str) -> int:
        return self._counts.get(fingerprint, 0)

    def _evict_if_needed(self) -> None:
        while len(self._queue) > self.max_entries:
            old = self._queue.popleft()
            count = self._counts.get(old, 0)
            if count <= 1:
                self._counts.pop(old, None)
            else:
                self._counts[old] = count - 1


def fingerprint_prompt(text: str, prefix_chars: int) -> str:
    prefix = text[:prefix_chars] if text else ""
    return hashlib.sha1(prefix.encode("utf-8")).hexdigest()


class WorkerLike(Protocol):
    in_flight: int
    cache_tracker: CacheTracker


TWorker = TypeVar("TWorker", bound=WorkerLike)


class BasePolicy:
    name = "base"

    def select(
        self,
        workers: Sequence[TWorker],
        fingerprint: Optional[str],
        dynamic_fingerprints: Optional[Mapping[int, str]] = None,
    ) -> TWorker:
        raise NotImplementedError


class RoundRobinPolicy(BasePolicy):
    name = "rr"

    def __init__(self) -> None:
        self._counter = itertools.count()

    def select(
        self,
        workers: Sequence[TWorker],
        fingerprint: Optional[str],
        dynamic_fingerprints: Optional[Mapping[int, str]] = None,
    ) -> TWorker:
        idx = next(self._counter) % len(workers)
        return workers[idx]


class LeastLoadPolicy(BasePolicy):
    name = "least-load"

    def select(
        self,
        workers: Sequence[TWorker],
        fingerprint: Optional[str],
        dynamic_fingerprints: Optional[Mapping[int, str]] = None,
    ) -> TWorker:
        return min(workers, key=lambda w: w.in_flight)


class CacheAwarePolicy(BasePolicy):
    name = "cache-aware"

    def __init__(self, cache_load_tolerance: int = 1) -> None:
        self.cache_load_tolerance = max(0, cache_load_tolerance)

    def select(
        self,
        workers: Sequence[TWorker],
        fingerprint: Optional[str],
        dynamic_fingerprints: Optional[Mapping[int, str]] = None,
    ) -> TWorker:
        if not fingerprint:
            return min(workers, key=lambda w: w.in_flight)

        least_loaded = min(workers, key=lambda w: w.in_flight)
        scored = []
        for worker in workers:
            score = worker.cache_tracker.score(fingerprint)
            scored.append((score, -worker.in_flight, worker))
        scored.sort(reverse=True, key=lambda item: (item[0], item[1]))
        best_score, _, best_worker = scored[0]

        if best_score <= 0:
            return least_loaded

        load_gap = best_worker.in_flight - least_loaded.in_flight
        if load_gap > self.cache_load_tolerance:
            return least_loaded

        return best_worker


class AdaptivePolicy(BasePolicy):
    name = "adaptive"

    def __init__(
        self,
        cache_load_tolerance: int = 1,
        load_penalty: float = 1.0,
        min_cache_score: float = 1.0,
        prefix_weights: Optional[Mapping[int, float]] = None,
    ) -> None:
        self.cache_load_tolerance = max(0, cache_load_tolerance)
        self.load_penalty = max(0.0, load_penalty)
        self.min_cache_score = max(0.0, min_cache_score)
        self.prefix_weights = dict(prefix_weights or {})

    def _cache_score(
        self,
        worker: TWorker,
        fingerprint: Optional[str],
        dynamic_fingerprints: Optional[Mapping[int, str]],
    ) -> float:
        if dynamic_fingerprints:
            score = 0.0
            for prefix_chars, fp in dynamic_fingerprints.items():
                weight = self.prefix_weights.get(prefix_chars, 1.0)
                score += weight * worker.cache_tracker.score(fp)
            return score
        if fingerprint:
            return float(worker.cache_tracker.score(fingerprint))
        return 0.0

    def select(
        self,
        workers: Sequence[TWorker],
        fingerprint: Optional[str],
        dynamic_fingerprints: Optional[Mapping[int, str]] = None,
    ) -> TWorker:
        least_loaded = min(workers, key=lambda w: w.in_flight)

        scored = []
        for worker in workers:
            cache_score = self._cache_score(worker, fingerprint, dynamic_fingerprints)
            final_score = cache_score - self.load_penalty * float(worker.in_flight)
            scored.append((cache_score, final_score, -worker.in_flight, worker))
        scored.sort(reverse=True, key=lambda item: (item[1], item[0], item[2]))

        best_cache_score, _, _, best_worker = scored[0]
        if best_cache_score < self.min_cache_score:
            return least_loaded

        load_gap = best_worker.in_flight - least_loaded.in_flight
        if load_gap > self.cache_load_tolerance:
            return least_loaded

        return best_worker


def build_policy(
    name: str,
    cache_load_tolerance: int = 1,
    adaptive_load_penalty: float = 1.0,
    adaptive_min_cache_score: float = 1.0,
    adaptive_prefix_weights: Optional[Mapping[int, float]] = None,
) -> BasePolicy:
    if name == RoundRobinPolicy.name:
        return RoundRobinPolicy()
    if name == LeastLoadPolicy.name:
        return LeastLoadPolicy()
    if name == CacheAwarePolicy.name:
        return CacheAwarePolicy(cache_load_tolerance=cache_load_tolerance)
    if name == AdaptivePolicy.name:
        return AdaptivePolicy(
            cache_load_tolerance=cache_load_tolerance,
            load_penalty=adaptive_load_penalty,
            min_cache_score=adaptive_min_cache_score,
            prefix_weights=adaptive_prefix_weights,
        )
    raise ValueError(f"Unknown policy: {name}")
