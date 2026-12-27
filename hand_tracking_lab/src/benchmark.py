"""Reproducible VIDEO inference and camera acceptance probes."""

import argparse
import json
from collections import Counter
from pathlib import Path
import time

import numpy as np
import psutil

from .camera import FrameSource
from .config import load_config
from .hand_tracker import HandTracker, observation
from .finger_kinematics import describe


def run(settings, seconds, video=None, paced=False):
    process = psutil.Process()
    source = FrameSource(settings, video)
    if video is None:
        return camera_probe(source, seconds)
    tracker = HandTracker(settings['tracking'], 'VIDEO')
    counts = Counter()
    latency, stamps, valid_stamps, samples = [], [], [], []
    start = time.perf_counter()
    cpu_start = time.process_time()
    rss = 0
    previous = -1
    try:
        while time.perf_counter() - start < seconds:
            if paced:
                time.sleep(max(0.0, start + source.index / source.fps - time.perf_counter()))
            frame = source.read(loop=True)
            if frame is None:
                raise RuntimeError('Video sin fotogramas decodificables')
            timestamp = max(previous + 1, round(frame.nominal_ms))
            previous = timestamp
            received = time.perf_counter_ns()
            result = observation(tracker.video(frame.pixels, timestamp), settings['target_hand'])
            if result['tracking'] == 'tracked':
                try:
                    features, _ = describe(result['world'])
                    if len(samples) < 120:
                        samples.append(features)
                except ValueError:
                    result['tracking'] = 'degenerate'
            finished = time.perf_counter_ns()
            latency.append((finished - received) / 1e6)
            stamps.append(finished)
            counts[result['tracking']] += 1
            if result['tracking'] == 'tracked':
                valid_stamps.append(finished)
            if frame.id % 30 == 0:
                rss = max(rss, process.memory_info().rss)
    finally:
        tracker.close()
        source.close()
    elapsed = time.perf_counter() - start
    static_mad = {digit: {k: float(np.median(abs(v - np.median(v)))) for k, v in
                  ((key, np.array([s[digit][key] for s in samples])) for key in samples[0][digit])}
                  for digit in samples[0]} if samples else {}
    return dict(mode='VIDEO', paced=paced, elapsed_s=elapsed, input_fps=source.fps, frames=len(stamps),
                capture_fps=len(stamps)/elapsed, inference_fps=len(stamps)/elapsed,
                valid_fps=len(valid_stamps)/elapsed, tracking=dict(counts), dropped=0,
                valid_result_pct=100*len(valid_stamps)/max(len(stamps), 1),
                latency_ms=dict(zip(('p50', 'p95', 'p99'), np.percentile(latency, [50, 95, 99]).tolist())),
                max_result_gap_ms=max(np.diff(stamps), default=0)/1e6,
                cpu_percent_one_core=(time.process_time()-cpu_start)/elapsed*100,
                peak_rss_bytes=rss, first_valid_sample_mad=static_mad)


def camera_probe(source, seconds):
    times = []
    start = time.perf_counter()
    try:
        while time.perf_counter() - start < seconds:
            frame = source.read()
            if frame is None:
                break
            times.append(frame.received_ns)
            height, width = frame.pixels.shape[:2]
    finally:
        source.close()
    return dict(mode='physical_camera_probe', frames=len(times), driver_fps=source.fps,
                dimensions=[width, height] if times else None,
                effective_fps=(len(times)-1)*1e9/(times[-1]-times[0]) if len(times) > 1 else 0)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--video', type=Path)
    parser.add_argument('--camera', type=int, default=0)
    parser.add_argument('--seconds', type=float, default=10)
    parser.add_argument('--paced', action='store_true')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    settings = load_config()
    settings['camera'] = args.camera
    report = run(settings, args.seconds, args.video, args.paced)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2), encoding='utf8')
    print(json.dumps({k: v for k, v in report.items() if k != 'first_valid_sample_mad'}, indent=2))


if __name__ == '__main__':
    main()
