import hashlib
import itertools
from collections import deque
from dataclasses import dataclass
from typing import Deque, Dict, Optional, Protocol, Sequence, TypeVar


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

    def select(self, workers: Sequence[TWorker], fingerprint: Optional[str]) -> TWorker:
        raise NotImplementedError


class RoundRobinPolicy(BasePolicy):
    name = "rr"

    def __init__(self) -> None:
        self._counter = itertools.count()

    def select(self, workers: Sequence[TWorker], fingerprint: Optional[str]) -> TWorker:
        idx = next(self._counter) % len(workers)
        return workers[idx]


class LeastLoadPolicy(BasePolicy):
    name = "least-load"

    def select(self, workers: Sequence[TWorker], fingerprint: Optional[str]) -> TWorker:
        return min(workers, key=lambda w: w.in_flight)


class CacheAwarePolicy(BasePolicy):
    name = "cache-aware"

    def __init__(self, cache_load_tolerance: int = 1) -> None:
        self.cache_load_tolerance = max(0, cache_load_tolerance)

    def select(self, workers: Sequence[TWorker], fingerprint: Optional[str]) -> TWorker:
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


def build_policy(name: str, cache_load_tolerance: int = 1) -> BasePolicy:
    if name == RoundRobinPolicy.name:
        return RoundRobinPolicy()
    if name == LeastLoadPolicy.name:
        return LeastLoadPolicy()
    if name == CacheAwarePolicy.name:
        return CacheAwarePolicy(cache_load_tolerance=cache_load_tolerance)
    raise ValueError(f"Unknown policy: {name}")
