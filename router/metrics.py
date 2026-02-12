import threading
import time
from dataclasses import dataclass, field
from typing import Dict, Optional


@dataclass
class WorkerMetrics:
    requests: int = 0
    errors: int = 0
    in_flight: int = 0
    total_latency_ms: float = 0.0

    def record(self, latency_ms: float, ok: bool) -> None:
        self.requests += 1
        if not ok:
            self.errors += 1
        self.total_latency_ms += latency_ms

    def avg_latency_ms(self) -> float:
        if self.requests == 0:
            return 0.0
        return self.total_latency_ms / self.requests


@dataclass
class RouterMetrics:
    start_time: float = field(default_factory=time.time)
    total_requests: int = 0
    total_errors: int = 0
    workers: Dict[str, WorkerMetrics] = field(default_factory=dict)
    lock: threading.Lock = field(default_factory=threading.Lock)

    def ensure_worker(self, name: str) -> WorkerMetrics:
        if name not in self.workers:
            self.workers[name] = WorkerMetrics()
        return self.workers[name]

    def record_request(self, worker: str, latency_ms: float, ok: bool) -> None:
        with self.lock:
            self.total_requests += 1
            if not ok:
                self.total_errors += 1
            metrics = self.ensure_worker(worker)
            metrics.record(latency_ms, ok)

    def set_in_flight(self, worker: str, count: int) -> None:
        with self.lock:
            metrics = self.ensure_worker(worker)
            metrics.in_flight = count

    def snapshot(self) -> Dict[str, object]:
        with self.lock:
            return {
                "uptime_sec": round(time.time() - self.start_time, 3),
                "total_requests": self.total_requests,
                "total_errors": self.total_errors,
                "workers": {
                    name: {
                        "requests": metrics.requests,
                        "errors": metrics.errors,
                        "in_flight": metrics.in_flight,
                        "avg_latency_ms": round(metrics.avg_latency_ms(), 3),
                    }
                    for name, metrics in self.workers.items()
                },
            }
