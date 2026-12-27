"""Build independent Actions, per-frame records, and a single multi-clip GLB."""

import argparse
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import bpy

from animation_actions import (
    ANIMATED, ANIMATIONS, GLB, MASTER, RENDER_PATH, SAMPLES_PER_FRAME, bake_action,
    enable_action, open_blend, read_timing,
)
from animation_controller import MOVEMENTS, Timeline
from animation_scene import prepare_scene
from audit_rig import digest, glb_json
from rig_geometry import ROOT, read_json, write_json


def version_metadata():
    return {
        "model_version": "innerscene-f6098b4f-phase1",
        "master_blend_sha256": digest(MASTER),
        "hand_controller_sha256": digest(ROOT / "scripts/hand_controller.py"),
        "animation_controller_version": "phase2-v1",
        "animation_controller_sha256": digest(ROOT / "scripts/animation_controller.py"),
        "blender_version": bpy.app.version_string,
    }


def manifest_row(timeline, versions):
    move = timeline.movement
    fps = timeline.timing.fps
    return {
        "id": move.id, "direction": move.direction, "amplitude_pct": move.amplitude,
        "absolute_start_pct": move.start, "absolute_end_pct": move.end,
        "fps": fps, "frame_count": timeline.frame_count, "total_duration_s": timeline.duration_s,
        "initial_hold_s": timeline.initial / fps, "movement_duration_s": timeline.motion / fps,
        "requested_movement_duration_s": timeline.timing.requested_move_seconds(move),
        "final_hold_s": timeline.final / fps, "movement_start_s": timeline.move_start / fps,
        "movement_end_s": timeline.move_end / fps, "easing": timeline.timing.easing,
        "timing_mode": timeline.timing.timing_mode, "variant": "experimental",
        "blend": "models/hand_animated.blend", "glb": "models/hand_animated.glb",
        "glb_clip": move.id, "mp4": f"animations/mp4/{move.id}.mp4",
        "trajectory": f"animations/trajectories/{move.id}.json",
        **versions,
    }


def export_glb(hand, mesh):
    scene = bpy.context.scene
    # Blender samples the exporter at integer frames. Stretch only the in-memory
    # export copy and scale FPS by the same factor to keep the GLB clock exact.
    for action in bpy.data.actions:
        for layer in action.layers:
            for strip in layer.strips:
                for bag in strip.channelbags:
                    for curve in bag.fcurves:
                        for key in curve.keyframe_points:
                            key.co.x *= SAMPLES_PER_FRAME
                        curve.update()
    scene.render.fps *= SAMPLES_PER_FRAME
    scene.frame_end = (scene.frame_end + 1) * SAMPLES_PER_FRAME
    scene.frame_set(0)
    bpy.ops.object.select_all(action="DESELECT")
    hand.armature.select_set(True)
    mesh.select_set(True)
    bpy.context.view_layer.objects.active = hand.armature
    bpy.ops.export_scene.gltf(
        filepath=str(GLB), export_format="GLB", use_selection=True,
        export_skins=True, export_animations=True, export_animation_mode="ACTIONS",
        export_anim_single_armature=True, export_force_sampling=True, export_frame_step=1,
        export_optimize_animation_size=False, export_anim_slide_to_zero=False,
        export_frame_range=False, export_extra_animations=False,
        export_copyright="Innerscene Corp / MakeHuman Community, CC0 1.0 Universal",
    )
    exported = glb_json(GLB)
    assert {a["name"] for a in exported["animations"]} == set(MOVEMENTS), "GLB clip inventory mismatch"
    assert scene.frame_start == 0


def export_manifests(rows):
    write_json(ANIMATIONS / "manifest.json", {
        "schema_version": 1, "path_root": "hand_3d",
        "timestamp_convention": "t=frame_index/fps; encoded frames in [0,N); GLB terminal key at N/fps",
        "clock": "nominal_programmed_stimulus",
        "clips": rows,
    })
    with (ANIMATIONS / "manifest.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main(args):
    timing = read_timing(args.timing)
    render = read_json(args.render)
    hand, mesh = open_blend(MASTER)
    scene = prepare_scene(hand, mesh, render)
    versions = version_metadata()
    rows = []
    for move in MOVEMENTS.values():
        timeline = Timeline(move, timing)
        _, samples = bake_action(hand, timeline, move.id, persistent=True, with_trajectory=True)
        row = manifest_row(timeline, versions)
        rows.append(row)
        write_json(ROOT / row["trajectory"], {
            "clip": row, "clock": "nominal_programmed_stimulus", "frames": samples,
        })
        print(f"{move.id}: {timeline.frame_count} frames, {timeline.duration_s:.3f} s", flush=True)

    scene["reference_default_timing"] = json.dumps(rows[0], ensure_ascii=False)
    scene.timeline_markers.clear()
    full = Timeline(MOVEMENTS["opening_100"], timing)
    scene.timeline_markers.new("Inicio del movimiento", frame=full.move_start)
    scene.timeline_markers.new("Fin del movimiento", frame=full.move_end)
    enable_action(hand, bpy.data.actions["opening_100"], scene)
    note = bpy.data.texts.new("Animation · Readme")
    note.write("En Windows, abre open_hand_animated.cmd.\n"
               "Vista 3D > N > Animaciones de mano.\n"
               "Las Actions oficiales son independientes y conservan el recorrido de Fase 1.\n"
               "Consulta ANIMATIONS.md para la API y la reproducción.\n")
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(ANIMATED))
    export_glb(hand, mesh)
    export_manifests(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--timing", type=Path, default=ROOT / "config/animation_timing.json")
    parser.add_argument("--render", type=Path, default=RENDER_PATH)
    main(parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []))
