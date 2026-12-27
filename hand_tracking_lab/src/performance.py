from collections import deque
import time

import numpy as np
import psutil


class Performance:
    def __init__(self):
        self.capture = deque(maxlen=300)
        self.result = deque(maxlen=300)
        self.display = deque(maxlen=300)
        self.latencies = deque(maxlen=300)
        self.dropped = self.losses = self.recoveries = 0
        self.process = psutil.Process()
        self.process.cpu_percent()
        self.snapshot = {}
        self.sample_at = 0

    @staticmethod
    def fps(values):
        values = tuple(values)
        return (len(values)-1) * 1e9 / (values[-1]-values[0]) if len(values) > 1 and values[-1] > values[0] else 0.0

    def status(self):
        now = time.perf_counter_ns()
        if now - self.sample_at > 500_000_000:
            self.sample_at = now
            latency = tuple(self.latencies)
            self.snapshot = dict(capture_fps=self.fps(self.capture), inference_fps=self.fps(self.result),
                                 display_fps=self.fps(self.display),
                                 p50_ms=float(np.median(latency)) if latency else None,
                                 p95_ms=float(np.percentile(latency, 95)) if latency else None,
                                 p99_ms=float(np.percentile(latency, 99)) if latency else None,
                                 dropped=self.dropped, losses=self.losses, recoveries=self.recoveries,
                                 cpu_pct=self.process.cpu_percent(), rss_bytes=self.process.memory_info().rss)
        return dict(self.snapshot)
