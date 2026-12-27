"""Pure timeline math plus instance-local application through the Phase 1 controller."""

from dataclasses import dataclass
from math import floor, isfinite
from numbers import Real


@dataclass(frozen=True)
class Movement:
    id: str
    start: int
    end: int

    @property
    def direction(self):
        return "opening" if self.end > self.start else "closing"

    @property
    def amplitude(self):
        return abs(self.end - self.start)


MOVEMENTS = {
    **{f"opening_{n:03}": Movement(f"opening_{n:03}", 0, n) for n in (25, 50, 75, 100)},
    **{f"closing_{n:03}": Movement(f"closing_{n:03}", 100, 100 - n) for n in (25, 50, 75, 100)},
}


@dataclass(frozen=True)
class Timing:
    fps: int = 60
    timing_mode: str = "fixed_duration"
    initial_hold_s: float = 1.0
    movement_duration_s: float = 3.0
    final_hold_s: float = 1.0
    full_range_duration_s: float = 4.0
    easing: str = "smoothstep"

    def __post_init__(self):
        if type(self.fps) is not int or not 1 <= self.fps <= 240:
            raise ValueError("FPS must be an integer between 1 and 240")
        if self.timing_mode not in ("fixed_duration", "normalized_speed"):
            raise ValueError("Unknown timing mode")
        if self.easing not in ("linear", "smoothstep"):
            raise ValueError("Unknown easing profile")
        for name in ("initial_hold_s", "movement_duration_s", "final_hold_s", "full_range_duration_s"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, Real) or not isfinite(value) or value < 0:
                raise ValueError(f"{name} must be finite and nonnegative")
        if self.movement_duration_s <= 0 or self.full_range_duration_s <= 0:
            raise ValueError("Movement times must be positive")

    def requested_move_seconds(self, movement):
        if self.timing_mode == "normalized_speed":
            return self.full_range_duration_s * movement.amplitude / 100
        return self.movement_duration_s


@dataclass(frozen=True)
class Sample:
    frame: float
    time_s: float
    phase: str
    opening: float


class Timeline:
    def __init__(self, movement, timing, *, demo=False):
        self.movement = movement
        self.timing = timing
        self.demo = demo
        self.initial = self._frames(timing.initial_hold_s)
        self.motion = self._frames(timing.requested_move_seconds(movement))
        self.final = self._frames(timing.final_hold_s)
        if self.motion < 2:
            raise ValueError("Movement must quantize to at least two frames")
        self.frame_count = self.initial + self.motion + self.final + (self.motion if demo else 0)
        self.move_start = 0 if demo else self.initial
        self.move_end = self.move_start + self.motion
        # When there is no final hold, the last encoded frame owns the endpoint.
        if not demo and self.final == 0:
            self.move_end -= 1

    def _frames(self, seconds):
        return floor(seconds * self.timing.fps + 0.5)

    @property
    def duration_s(self):
        return self.frame_count / self.timing.fps

    def _travel(self, frame, first, last, start, end):
        if frame <= first:
            return float(start)
        if frame >= last:
            return float(end)
        # Using the same numerator for reversed moves gives bit-identical poses.
        k = frame - first if end > start else last - frame
        u = k / (last - first)
        s = u * u * (3 - 2 * u) if self.timing.easing == "smoothstep" else u
        return min(start, end) + abs(end - start) * s

    def sample_frame(self, frame):
        if not isfinite(frame) or not 0 <= frame <= self.frame_count:
            raise ValueError("Frame is outside the timeline")
        start, end = self.movement.start, self.movement.end
        if frame < self.move_start:
            phase, opening = "initial_hold", float(start)
        elif frame < self.move_end or (not self.demo and self.final == 0 and frame == self.move_end):
            phase = "movement"
            opening = self._travel(frame, self.move_start, self.move_end, start, end)
        elif not self.demo or frame < self.motion + self.final:
            phase, opening = "final_hold", float(end)
        else:
            first = self.motion + self.final
            last = first + self.motion - (self.initial == 0)
            if frame < last:
                phase = "return"
                opening = self._travel(frame, first, last, end, start)
            else:
                phase, opening = "initial_hold", float(start)
        return Sample(frame, frame / self.timing.fps, phase, opening)

    def sample_time(self, seconds):
        if not isfinite(seconds) or not 0 <= seconds <= self.duration_s:
            raise ValueError("Time is outside the timeline")
        return self.sample_frame(min(seconds * self.timing.fps, self.frame_count))

    def apply_at(self, hand, seconds):
        sample = self.sample_time(seconds)
        hand.set_opening(sample.opening)
        return sample
