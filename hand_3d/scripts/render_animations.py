"""Render native Actions to silent H.264 and generate preflight/contact images."""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parent))

import bpy
import gpu
import numpy as np

from animation_actions import (
    ANIMATED, ANIMATIONS, REPORTS, RENDER_PATH, bake_action, detach, enable_action, open_blend,
)
from animation_controller import MOVEMENTS, Timeline, Timing
from animation_media import executable, frame_filter, raw_samples, run
from animation_scene import VIEWS, set_camera_view, set_format
from audit_rig import digest
from rig_geometry import PRESETS, ROOT, read_json, write_json


def render_png(scene, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)


def use_render_settings(scene, settings, *, reduced=False):
    width = settings["preview_width"] if reduced else settings["width"]
    height = settings["preview_height"] if reduced else settings["height"]
    set_format(scene, width, height, settings["engine"])
    set_camera_view(scene, bpy.data.objects[settings["perspective"]])
    if settings["engine"] == "CYCLES":
        scene.cycles.samples = 24 if reduced else 64
        scene.cycles.use_denoising = True
        prefs = bpy.context.preferences.addons["cycles"].preferences
        for backend in ("OPTIX", "CUDA"):
            try:
                prefs.compute_device_type = backend
                prefs.refresh_devices()
                devices = [d for d in prefs.devices if d.type == backend and "NVIDIA" in d.name]
                if devices:
                    for device in prefs.devices:
                        device.use = device in devices
                    scene.cycles.device = "GPU"
                    break
            except (RuntimeError, TypeError, ValueError):
                continue
    return width, height


def still_views(hand, scene, settings):
    detach(hand.armature)
    set_format(scene, 640, 360, settings["engine"])
    for view in VIEWS:
        set_camera_view(scene, bpy.data.objects[view])
        for percent in PRESETS:
            hand.set_opening(percent)
            bpy.context.view_layer.update()
            render_png(scene, REPORTS / "animation_views" / view / f"pose_{percent:03}.png")


def playback_sample_indices(timeline):
    a, b = timeline.move_start, timeline.move_end
    return sorted({0, a, a + (b - a) // 4, (a + b) // 2,
                   a + 3 * (b - a) // 4, b, timeline.frame_count - 1})


def validate_encoding(ffmpeg, sequence, video, indices, dimensions, *, source_indices=None):
    width, height = dimensions
    shape = (len(indices), height, width, 3)
    source = np.frombuffer(raw_samples(ffmpeg, ["-i", sequence], source_indices or indices),
                           dtype=np.uint8).reshape(shape)
    decoded = np.frombuffer(raw_samples(ffmpeg, ["-i", video], indices), dtype=np.uint8).reshape(shape)
    differences = np.abs(source.astype(np.int16) - decoded)
    maes = np.mean(differences, axis=(1, 2, 3))
    if np.max(maes) > 3.0:
        raise AssertionError(f"Decoded frames differ from Blender render: {maes}")
    return {
        "indices": indices, "decoded_vs_png_rgb_mae_0_255": maes.tolist(),
        "sha256": digest(video),
    }


def render_take(hand, scene, timeline, ffmpeg, settings, cache_dir, target, dimensions, kind):
    key_cache = cache_dir / "poses"
    key_cache.mkdir(exist_ok=True)
    cache_key_names = tuple(hand.rest)
    scene.render.fps = timeline.timing.fps
    scene.render.fps_base = 1
    written = 0
    start_time = perf_counter()
    with TemporaryDirectory(prefix="frames_", dir=cache_dir) as directory:
        folder = Path(directory)
        for frame in range(timeline.frame_count):
            scene.frame_set(frame)
            # Reuse only exact rig-channel matches with the same camera and render settings.
            signature = np.array([list(hand.armature.pose.bones[n].rotation_quaternion)
                                  for n in cache_key_names], dtype=np.float32)
            token = hashlib.sha256(signature.tobytes()).hexdigest()
            png = key_cache / f"{token}.png"
            if not png.exists():
                render_png(scene, png)
                written += 1
            sequence_frame = folder / f"{frame:05d}.png"
            try:
                os.link(png, sequence_frame)
            except OSError:
                shutil.copyfile(png, sequence_frame)
        target.parent.mkdir(parents=True, exist_ok=True)
        sequence = folder / "%05d.png"
        partial = target.with_suffix(".partial.mp4")
        run(
            ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-framerate", timeline.timing.fps,
            "-start_number", 0, "-i", sequence, "-frames:v", timeline.frame_count, "-an",
            "-vf", "scale=out_color_matrix=bt709:out_range=tv", "-c:v", "libx264",
            "-threads", "4", "-crf", settings["crf"] if kind == "official" else settings["preview_crf"],
            "-preset", settings["encoder_preset"], "-pix_fmt", "yuv420p", "-color_range", "tv",
            "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
            "-movflags", "+faststart", partial,
        )
        indices = playback_sample_indices(timeline)
        evidence = validate_encoding(ffmpeg, sequence, partial, indices, dimensions)
        partial.replace(target)
        if kind in ("official", "pilot"):
            contacts = REPORTS / ("animation_contacts" if kind == "official" else "animation_pilot")
            contacts.mkdir(parents=True, exist_ok=True)
            run(ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", target,
                "-vf", f"select={frame_filter(indices)},scale=280:-2,tile={len(indices)}x1",
                "-frames:v", 1, "-update", 1, contacts / f"{timeline.movement.id}.png")
    return {
        **evidence, "frames": timeline.frame_count, "new_blender_renders": written,
        "elapsed_s": round(perf_counter() - start_time, 3),
    }


def action_timing(action):
    return Timing(**json.loads(action["reference_timeline"])["timing"])


def main(args):
    settings = read_json(args.render)
    hand, _ = open_blend(ANIMATED)
    scene = bpy.context.scene
    if args.job == "views":
        still_views(hand, scene, settings)
        return
    ffmpeg = executable("ffmpeg", args.ffmpeg_dir)
    dimensions = use_render_settings(scene, settings, reduced=args.job != "official")
    move_ids = args.clips or (["opening_100", "closing_100"] if args.job == "pilot" else list(MOVEMENTS))
    old_timing = action_timing(bpy.data.actions["opening_100"])
    evidence = {}
    with TemporaryDirectory(prefix=f"hand_stimuli_{args.job}_") as directory:
        for name in move_ids:
            timing = old_timing if args.job == "official" else replace(old_timing, fps=settings["preview_fps"])
            timeline = Timeline(MOVEMENTS[name], timing, demo=args.job == "demos")
            if args.job == "official":
                action = bpy.data.actions[name]
                target = ANIMATIONS / "mp4" / f"{name}.mp4"
            else:
                action, _ = bake_action(hand, timeline, f"{args.job}_{name}")
                suffix = "demo_loop" if args.job == "demos" else "pilot"
                folder = ANIMATIONS / "preview" if args.job == "demos" else REPORTS / "animation_pilot"
                target = folder / f"{name}_{suffix}.mp4"
            enable_action(hand, action)
            evidence[name] = render_take(hand, scene, timeline, ffmpeg, settings, Path(directory),
                                         target, dimensions, args.job)
            print(f"{args.job} {name}: {evidence[name]}", flush=True)
    write_json(REPORTS / f"animation_{args.job}_render.json", {
        "settings": settings, "dimensions": dimensions, "blender": bpy.app.version_string,
        "graphics_renderer": gpu.platform.renderer_get(), "blend_sha256": digest(ANIMATED),
        "clips": evidence,
    })


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--job", required=True, choices=("views", "pilot", "official", "demos"))
    parser.add_argument("--render", type=Path, default=RENDER_PATH)
    parser.add_argument("--ffmpeg-dir", type=Path)
    parser.add_argument("--clips", nargs="+", choices=tuple(MOVEMENTS))
    try:
        main(parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []))
    except subprocess.CalledProcessError as error:
        print(error.stderr.decode("utf-8", errors="replace"), file=sys.stderr)
        raise
