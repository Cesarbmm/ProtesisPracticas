"""Local FFmpeg/FFprobe helpers for stimulus encoding and sampled checks."""

import json
import os
import shutil
import subprocess
from pathlib import Path


def executable(name, directory=None):
    folder = directory or os.environ.get("HAND_FFMPEG_DIR")
    path = Path(folder) / (name + ".exe") if folder else shutil.which(name)
    if not path or not Path(path).is_file():
        raise FileNotFoundError(f"{name} not found. Set HAND_FFMPEG_DIR or supply --ffmpeg-dir.")
    return str(path)


def run(exe, *args):
    return subprocess.run(
        [exe, *map(str, args)], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    ).stdout


def probe(exe, path):
    return json.loads(run(
        exe, "-v", "error", "-count_frames", "-show_streams", "-show_format", "-of", "json", path,
    ))


def frame_filter(indices):
    return "+".join(rf"eq(n\,{index})" for index in indices)


def raw_samples(ffmpeg, source_args, indices):
    return run(
        ffmpeg, "-v", "error", *source_args, "-vf", f"select={frame_filter(indices)}",
        "-vsync", "0", "-an", "-f", "rawvideo", "-pix_fmt", "rgb24",
        "-c:v", "rawvideo", "-threads", "1", "pipe:1",
    )
