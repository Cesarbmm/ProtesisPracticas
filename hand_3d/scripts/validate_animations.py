"""Verify timelines, each native and reimported sample, geometry and media."""

import argparse
import csv
import json
import sys
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent))

import bpy
import numpy as np

from animation_actions import (
    ANIMATED, ANIMATIONS, GLB, MASTER, REPORTS, RENDER_PATH, detach, enable_action,
    evaluated_quaternions, open_blend,
)
from animation_controller import MOVEMENTS, Timeline, Timing
from animation_media import executable, probe, run
from audit_rig import digest, glb_json
from render_animations import render_png, use_render_settings, validate_encoding
from rig_geometry import ROOT, import_hand, mesh_world, read_json, write_json
from surface_checks import SurfaceChecks
from validate_poses import nearest_tree, topology_signature, weights_by_name


TOLERANCE_MM = 0.1


def max_distance_mm(a, b):
    return float(np.linalg.norm(a - b, axis=1).max()) * 1000


def get_tracks(arm, names):
    rig = arm.evaluated_get(bpy.context.evaluated_depsgraph_get())
    return np.array([list(rig.matrix_world @ rig.pose.bones[n].head) for n in names])


def wrist_matrix(arm, name):
    rig = arm.evaluated_get(bpy.context.evaluated_depsgraph_get())
    return np.array(rig.matrix_world @ rig.pose.bones[name].matrix)


def set_frame(scene, frame):
    scene.frame_set(int(frame), subframe=frame - int(frame))
    bpy.context.view_layer.update()


def timing_from_action(action):
    return Timing(**json.loads(action["reference_timeline"])["timing"])


def check_timing():
    expected = {
        "opening_025": (0, 25), "opening_050": (0, 50), "opening_075": (0, 75), "opening_100": (0, 100),
        "closing_025": (100, 75), "closing_050": (100, 50), "closing_075": (100, 25),
        "closing_100": (100, 0),
    }
    for identifier, move in MOVEMENTS.items():
        assert (move.start, move.end) == expected[identifier]
        for mode in ("fixed_duration", "normalized_speed"):
            for ease in ("linear", "smoothstep"):
                timing = Timing(timing_mode=mode, easing=ease)
                clip = Timeline(move, timing)
                assert clip.motion == (180 if mode == "fixed_duration" else move.amplitude * 240 / 100)
                assert clip.sample_frame(0).opening == move.start
                assert clip.sample_frame(clip.frame_count - 1).opening == move.end
                values = np.array([clip.sample_frame(f).opening for f in range(clip.frame_count)])
                assert np.all(np.diff(values) * (move.end - move.start) >= 0)
                assert clip.sample_frame(clip.move_start).opening == move.start
                assert clip.sample_frame(clip.move_end).opening == move.end
                midpoint = clip.move_start + (clip.move_end - clip.move_start) * .25
                expected_u = .15625 if ease == "smoothstep" else .25
                assert clip.sample_frame(midpoint).opening == move.start + (move.end - move.start) * expected_u
                demo = Timeline(move, timing, demo=True)
                assert demo.sample_frame(0).opening == demo.sample_frame(demo.frame_count - 1).opening
                assert demo.sample_frame(demo.motion).opening == move.end
        immediate = Timeline(move, Timing(fps=30, initial_hold_s=0, final_hold_s=0))
        assert immediate.sample_frame(0).opening == move.start
        assert immediate.sample_frame(immediate.frame_count - 1).opening == move.end


def frame_grid(timeline):
    grid = {k * 0.5 for k in range(2 * timeline.frame_count + 1)}
    for k in range(timeline.move_start, timeline.move_end):
        left, right = (timeline.sample_frame(f).opening for f in (k, k + 1))
        if any(min(left, right) - 0.5 <= knot <= max(left, right) + 0.5 for knot in (15, 45)):
            grid.update(k + i / 8 for i in (1, 3, 5, 7))
    return sorted(grid)


def check_manifest(timelines, model_config):
    rows = read_json(ANIMATIONS / "manifest.json")["clips"]
    with (ANIMATIONS / "manifest.csv").open(encoding="utf-8", newline="") as stream:
        csv_rows = list(csv.DictReader(stream))
    assert [x["id"] for x in rows] == [x["id"] for x in csv_rows] == list(MOVEMENTS)
    for row, csv_row in zip(rows, csv_rows, strict=True):
        assert all(str(value) == csv_row[key] for key, value in row.items())
        clip = timelines[row["id"]]
        assert row["frame_count"] == clip.frame_count
        assert row["absolute_start_pct"] == clip.movement.start
        assert row["absolute_end_pct"] == clip.movement.end
        path = ROOT / row["trajectory"]
        trace = read_json(path)
        assert trace["clip"] == row and len(trace["frames"]) == clip.frame_count
        for frame in trace["frames"]:
            sample = clip.sample_frame(frame["frame_index"])
            assert sample.opening == frame["requested_opening"] and sample.phase == frame["phase"]
            assert sample.time_s == frame["nominal_time_s"]
            assert all(value["opening"] == sample.opening and
                       value["requested_local_xyz_deg"] == [list(a) for a in model_config.joint_angles(d, sample.opening)]
                       for d, value in frame["fingers"].items())
        yield row, trace["frames"]


def validate_blend():
    baseline, baseline_mesh = open_blend(MASTER)
    fingerprint = topology_signature(baseline.armature, baseline_mesh)
    base_matrices = (baseline.armature.matrix_world.copy(), baseline_mesh.matrix_world.copy())
    hand, mesh = open_blend(ANIMATED)
    arm = hand.armature
    names = sorted(hand.rest)
    assert fingerprint == topology_signature(arm, mesh)
    assert base_matrices == (arm.matrix_world, mesh.matrix_world)
    checker = SurfaceChecks(mesh, hand.mapping)
    scene = bpy.context.scene
    camera = scene.camera
    orientation = np.array(camera.matrix_world.to_3x3())
    dimensions = np.array([camera.data.ortho_scale,
        camera.data.ortho_scale * scene.render.resolution_y / scene.render.resolution_x])
    coverage = np.zeros(2)
    cache = {}
    timelines = {name: Timeline(move, timing_from_action(bpy.data.actions[name]))
                 for name, move in MOVEMENTS.items()}
    wrist_name = hand.mapping["wrist"]
    thumb = [names.index(n) for n in hand.mapping["digits"]["thumb"]]
    result = {}
    for row, trace in check_manifest(timelines, hand):
        name = row["id"]
        expected = timelines[name]
        action = bpy.data.actions[name]
        assert action.frame_range[:] == (0, expected.frame_count)
        grid = frame_grid(expected)
        data = {"tested_samples": len(grid), "surface_mm_integers": 0.,
                "surface_mm_subframes": 0., "joints_mm": 0., "thumb_heads_mm": 0.,
                "max_step_world_joint_mm": 0., "wrist_matrix_delta": 0.}
        detach(arm)
        hand.reset_rest_pose()
        for frame in grid:
            sample = expected.sample_frame(frame)
            if sample.opening in cache:
                continue
            hand.set_opening(sample.opening)
            bpy.context.view_layer.update()
            coords, heads = mesh_world(mesh), get_tracks(arm, names)
            crosses = checker.crossings(coords)
            assert not crosses, (name, frame, sample.opening, crosses)
            projected = (coords - np.array(camera.location)) @ orientation
            coverage = np.maximum(coverage, np.abs(projected[:, :2] / (dimensions / 2)).max(axis=0))
            cache[sample.opening] = (coords, heads, evaluated_quaternions(hand))
        enable_action(hand, action, scene)
        initial = None
        previous = None
        for frame in grid:
            sample = expected.sample_frame(frame)
            coords, heads, rotations = cache[sample.opening]
            set_frame(scene, frame)
            animated_heads = get_tracks(arm, names)
            animated_coords = mesh_world(mesh)
            native_key = "surface_mm_integers" if frame.is_integer() else "surface_mm_subframes"
            surface_delta = max_distance_mm(animated_coords, coords)
            data[native_key] = max(data[native_key], surface_delta)
            if surface_delta > 0:
                assert not checker.crossings(animated_coords), (name, frame, "baked surface crosses")
            data["joints_mm"] = max(data["joints_mm"], max_distance_mm(animated_heads, heads))
            data["thumb_heads_mm"] = max(data["thumb_heads_mm"], max_distance_mm(animated_heads[thumb], heads[thumb]))
            if initial is None:
                initial = wrist_matrix(arm, wrist_name)
            data["wrist_matrix_delta"] = max(data["wrist_matrix_delta"],
                float(np.abs(wrist_matrix(arm, wrist_name) - initial).max()))
            if frame.is_integer():
                if previous is not None:
                    delta = max_distance_mm(animated_heads, previous)
                    data["max_step_world_joint_mm"] = max(data["max_step_world_joint_mm"], delta)
                    if sample.phase != "movement" and previous_phase == sample.phase:
                        assert delta < 0.001, (name, frame, "hold drift")
                previous, previous_phase = animated_heads, sample.phase
                if frame < expected.frame_count:
                    logged = trace[int(frame)]["effective_local_quaternions_wxyz"]
                    assert np.abs(np.array(list(logged.values())) - np.array(list(rotations.values()))).max() < 2e-6
        assert data["wrist_matrix_delta"] < 1e-6, (name, "wrist drift")
        assert data["surface_mm_integers"] < 0.001, (name, data)
        assert data["surface_mm_subframes"] <= TOLERANCE_MM and data["joints_mm"] <= TOLERANCE_MM, (name, data)
        result[name] = data
        print("BLEND", name, data, flush=True)
    assert coverage.max() < 0.98, ("Camera cuts skin", coverage)
    first, last = timelines["opening_100"], timelines["closing_100"]
    assert first.motion == last.motion
    for step in range(first.move_end - first.move_start + 1):
        assert first.sample_frame(first.move_start + step).opening == last.sample_frame(last.move_end - step).opening
    return (cache, timelines, fingerprint, weights_by_name(mesh, names),
            [m.name for m in mesh.data.materials], result, coverage.tolist(), len(cache), hand.mapping)


def validate_glb(cache, timelines, fingerprint, weights, materials, mapping):
    payload = glb_json(GLB)
    animations = {a["name"]: a for a in payload["animations"]}
    assert set(animations) == set(MOVEMENTS)
    arm, mesh = import_hand(GLB)
    scene = bpy.context.scene
    arm.animation_data.use_nla = False
    names = sorted(fingerprint[0])
    assert {b.name: b.parent.name if b.parent else None for b in arm.pose.bones} == fingerprint[0]
    assert [m.name for m in mesh.data.materials] == materials
    imported_weights = weights_by_name(mesh, names)
    wrist_name = next(n for n, parent in fingerprint[0].items() if parent is None)
    thumb_indices = [i for i, name in enumerate(names) if name.startswith("thumb_")]
    checker = SurfaceChecks(mesh, mapping)
    checked = set()

    def select(name):
        action = bpy.data.actions[name]
        arm.animation_data.action = action
        arm.animation_data.action_slot = action.slots[0]
        return tuple(action.frame_range)

    start, _ = select("closing_100")
    set_frame(scene, start)
    coords = cache[100.0][0]
    glb_coords = mesh_world(mesh)
    lr = nearest_tree(coords)
    rl = nearest_tree(glb_coords)
    source_ids = np.array([lr.find(point)[1] for point in glb_coords])
    glb_ids = np.array([rl.find(point)[1] for point in coords])
    weights_error = float(np.abs(imported_weights - weights[source_ids]).max())
    assert weights_error < 1e-4, weights_error
    result = {}
    for name, timeline in timelines.items():
        duration = max(payload["accessors"][entry["input"]]["max"][0]
                       for entry in animations[name]["samplers"])
        assert abs(duration - timeline.duration_s) < 1e-6
        first, last = select(name)
        grid = frame_grid(timeline)
        data = {"duration_s": duration, "tested_samples": len(grid),
                "surface_mm_integers": 0., "surface_mm_subframes": 0., "joints_mm": 0.,
                "thumb_heads_mm": 0., "wrist_matrix_delta": 0.}
        wrist_origin = None
        for frame in grid:
            sample = timeline.sample_frame(frame)
            coords, heads, _ = cache[sample.opening]
            set_frame(scene, first + (last - first) * (frame / timeline.frame_count))
            imported = mesh_world(mesh)
            imported_heads = get_tracks(arm, names)
            if sample.opening not in checked or not frame.is_integer():
                assert not checker.crossings(imported), (name, frame, "GLB surface crosses")
                checked.add(sample.opening)
            surface = max(max_distance_mm(coords[source_ids], imported), max_distance_mm(coords, imported[glb_ids]))
            key = "surface_mm_integers" if frame.is_integer() else "surface_mm_subframes"
            data[key] = max(data[key], surface)
            data["joints_mm"] = max(data["joints_mm"], max_distance_mm(heads, imported_heads))
            data["thumb_heads_mm"] = max(data["thumb_heads_mm"],
                max_distance_mm(heads[thumb_indices], imported_heads[thumb_indices]))
            wrist = wrist_matrix(arm, wrist_name)
            if wrist_origin is None:
                wrist_origin = wrist.copy()
            data["wrist_matrix_delta"] = max(data["wrist_matrix_delta"],
                float(np.abs(wrist - wrist_origin).max()))
        assert data["wrist_matrix_delta"] < 1e-6, (name, "wrist drift", data)
        assert all(value <= TOLERANCE_MM for key, value in data.items() if "_mm" in key), (name, data)
        result[name] = data
        print("GLB", name, data, flush=True)
    return {"clips": result, "max_skin_weight_error": weights_error,
            "constraints_on_reimport": sum(len(b.constraints) for b in arm.pose.bones),
            "vertices": len(imported_weights), "glb_sha256": digest(GLB)}


def validate_media(args, rig):
    ffprobe = executable("ffprobe", args.ffmpeg_dir)
    ffmpeg = executable("ffmpeg", args.ffmpeg_dir)
    settings = read_json(args.render)
    official_evidence = read_json(REPORTS / "animation_official_render.json")
    demo_evidence = read_json(REPORTS / "animation_demos_render.json")
    assert official_evidence["settings"] == demo_evidence["settings"] == settings
    rows = read_json(ANIMATIONS / "manifest.json")["clips"]
    official, demos = {}, {}
    for row in rows:
        name = row["id"]
        for is_demo, compiled, evidence in ((False, official, official_evidence), (True, demos, demo_evidence)):
            path = ANIMATIONS / "preview" / f"{name}_demo_loop.mp4" if is_demo else ROOT / row["mp4"]
            fps = settings["preview_fps"] if is_demo else row["fps"]
            dims = (settings["preview_width"], settings["preview_height"]) if is_demo else (
                settings["width"], settings["height"])
            count = evidence["clips"][name]["frames"] if is_demo else row["frame_count"]
            info = probe(ffprobe, path)
            (stream,) = info["streams"]
            assert stream["codec_type"] == "video" and stream["codec_name"] == "h264"
            assert stream["pix_fmt"] == "yuv420p" and (stream["width"], stream["height"]) == dims
            assert Fraction(stream["avg_frame_rate"]) == Fraction(stream["r_frame_rate"]) == fps
            assert int(stream["nb_read_frames"]) == int(stream["nb_frames"]) == count
            assert abs(float(info["format"]["duration"]) - count / fps) < 0.001
            record = evidence["clips"][name]
            assert digest(path) == record["sha256"]
            assert max(record["decoded_vs_png_rgb_mae_0_255"]) <= 3
            compiled[name] = {
                "width": dims[0], "height": dims[1], "fps": fps, "frames": count,
                "duration_s": float(stream["duration"]), "codec": "h264", "pix_fmt": "yuv420p",
                "audio_streams": 0, "max_sample_rgb_mae_0_255": max(record["decoded_vs_png_rgb_mae_0_255"]),
                "sha256": record["sha256"],
            }
    hand, _ = open_blend(ANIMATED)
    scene = bpy.context.scene
    dims = use_render_settings(scene, settings)
    with TemporaryDirectory(prefix="reference_video_recheck_") as directory:
        folder = Path(directory)
        for row in rows:
            name = row["id"]
            enable_action(hand, bpy.data.actions[name], scene)
            indices = official_evidence["clips"][name]["indices"]
            for i, frame in enumerate(indices):
                set_frame(scene, frame)
                render_png(scene, folder / f"{i:05d}.png")
            actual = validate_encoding(ffmpeg, folder / "%05d.png", ROOT / row["mp4"],
                                       indices, dims, source_indices=list(range(len(indices))))
            official[name]["fresh_blend_sample_rgb_mae_0_255"] = max(actual["decoded_vs_png_rgb_mae_0_255"])
    rig.update(official_mp4=official, demonstrations=demos,
               ffprobe_version=run(ffprobe, "-version").decode().splitlines()[0],
               ffmpeg_version=run(ffmpeg, "-version").decode().splitlines()[0],
               graphics_renderer=official_evidence["graphics_renderer"],
               official_render_seconds=sum(c["elapsed_s"] for c in official_evidence["clips"].values()))


def main(args):
    check_timing()
    path = REPORTS / "animation_rig_validation.json"
    if args.stage in ("rig", "all"):
        cache, timelines, signature, weights, materials, native, coverage, samples, mapping = validate_blend()
        rig = {
            "status": "passed", "blender_version": bpy.app.version_string,
            "blend_sha256": digest(ANIMATED), "master_sha256": digest(MASTER),
            "tested_timings": ["fixed_duration", "normalized_speed"],
            "tested_profiles": ["linear", "smoothstep"],
            "full_range_reversed_sample_for_sample": True, "unique_opening_samples_bvh": samples,
            "camera_coverage_xy_fraction": coverage, "blend": native,
            "glb": validate_glb(cache, timelines, signature, weights, materials, mapping),
            "tolerance_mm": TOLERANCE_MM,
        }
        write_json(path, rig)
    else:
        rig = read_json(path)
        assert rig["blend_sha256"] == digest(ANIMATED) and rig["glb"]["glb_sha256"] == digest(GLB)
    if args.stage in ("media", "all"):
        validate_media(args, rig)
        write_json(REPORTS / "animation_validation.json", rig)
        print("Verified 8 official MP4 and 8 demonstrations with FFprobe.", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", choices=("rig", "media", "all"), default="all")
    parser.add_argument("--render", type=Path, default=RENDER_PATH)
    parser.add_argument("--ffmpeg-dir", type=Path)
    main(parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []))
