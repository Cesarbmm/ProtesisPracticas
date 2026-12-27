"""Time-aware exponential smoothing with explicit reset on loss."""

import math


class Smoother:
    def __init__(self, mode="ema", tau_s=0.065, reset_gap_s=0.3):
        if mode not in ("ema", "off") or tau_s <= 0 or reset_gap_s <= 0:
            raise ValueError("Configuración de suavizado inválida")
        self.mode, self.tau_s, self.reset_gap_s = mode, tau_s, reset_gap_s
        self.reset()

    def reset(self):
        self.last = self.timestamp = None

    def update(self, values, timestamp_ns):
        if values is None:
            self.reset()
            return None
        elapsed = (timestamp_ns - self.timestamp) / 1e9 if self.timestamp is not None else math.inf
        if self.mode == "off" or not 0 < elapsed <= self.reset_gap_s:
            self.last = dict(values)
        else:
            alpha = -math.expm1(-elapsed / self.tau_s)
            self.last = {digit: old + alpha * (values[digit] - old) for digit, old in self.last.items()}
        self.timestamp = timestamp_ns
        return dict(self.last)
