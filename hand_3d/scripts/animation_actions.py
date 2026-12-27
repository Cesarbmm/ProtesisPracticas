"""Native Blender Actions and configuration helpers shared by the UI and export."""

import json
from dataclasses import asdict

import bpy
import numpy as np

from animation_controller import Timing
from hand_controller import CONFIG_PROPERTY, HandController
from rig_geometry import ROOT, read_json


MASTER = ROOT / "models/hand_master.blend"
ANIMATED = ROOT / "models/hand_animated.blend"
GLB = ROOT / "models/hand_animated.glb"
ANIMATIONS = ROOT / "animations"
REPORTS = ROOT / "reports"
TIMING_PATH = ROOT / "config/animation_timing.json"
RENDER_PATH = ROOT / "config/animation_render.json"
TIMELINE_KEY = "reference_timeline"
SAMPLES_PER_FRAME = 4


def read_timing(path=TIMING_PATH):
    return Timing(**read_json(path))


def open_blend(path):
    bpy.ops.wm.open_mainfile(filepath=str(path), use_scripts=False)
    return scene_hand()


def scene_hand():
    (arm,) = (obj for obj in bpy.context.scene.objects if CONFIG_PROPERTY in obj)
    (mesh,) = (obj for obj in arm.children if obj.type == "MESH"
               and any(mod.type == "ARMATURE" and mod.object == arm for mod in obj.modifiers))
    return HandController(arm), mesh


def detach(arm):
    if arm.animation_data:
        arm.animation_data.action = None


def enable_action(hand, action, scene=None):
    scene = scene or bpy.context.scene
    anim = hand.armature.animation_data_create()
    anim.action = action
    anim.action_slot = action.slots[0]
    metadata = json.loads(action[TIMELINE_KEY])
    scene.render.fps = metadata["timing"]["fps"]
    scene.render.fps_base = 1
    scene.frame_start = 0
    scene.frame_end = metadata["frame_count"] - 1
    scene.frame_set(0)


def evaluated_quaternions(hand):
    arm = hand.armature.evaluated_get(bpy.context.evaluated_depsgraph_get())
    return {
        name: list(arm.convert_space(
            pose_bone=arm.pose.bones[name], matrix=arm.pose.bones[name].matrix,
            from_space="POSE", to_space="LOCAL",
        ).to_quaternion())
        for name in hand.rest
    }


def pose_for_sample(hand, opening, export_metadata):
    hand.set_opening(opening)
    bpy.context.view_layer.update()
    raw = {name: tuple(hand.armature.pose.bones[name].rotation_quaternion) for name in hand.rest}
    if not export_metadata:
        return raw, None
    return raw, {
        "fingers": {digit: {
            "opening": opening, "joint_names": names,
            "requested_local_xyz_deg": hand.joint_angles(digit, opening),
        } for digit, names in hand.mapping["digits"].items()},
        "effective_local_quaternions_wxyz": evaluated_quaternions(hand),
    }


def bake_action(hand, timeline, name, *, persistent=False, with_trajectory=False):
    """Evaluate the controller at each frame, then write linear quaternion curves."""
    detach(hand.armature)
    hand.reset_rest_pose()
    frames = np.arange(timeline.frame_count * SAMPLES_PER_FRAME + 1) / SAMPLES_PER_FRAME
    names = [name for chain in hand.mapping["digits"].values() for name in chain]
    rotations = np.empty((len(frames), len(names), 4), dtype=np.float32)
    trajectory = []
    cache = {}
    for index, frame in enumerate(frames):
        sample = timeline.sample_frame(float(frame))
        if sample.opening not in cache:
            cache[sample.opening] = pose_for_sample(hand, sample.opening, with_trajectory and frame.is_integer())
        elif with_trajectory and frame.is_integer() and cache[sample.opening][1] is None:
            cache[sample.opening] = pose_for_sample(hand, sample.opening, True)
        raw, metadata = cache[sample.opening]
        rotations[index] = [raw[name] for name in names]
        if with_trajectory and frame.is_integer() and frame < timeline.frame_count:
            trajectory.append({
                "frame_index": int(frame), "nominal_time_s": sample.time_s, "phase": sample.phase,
                "requested_opening": sample.opening, **metadata,
            })

    action = bpy.data.actions.new(name)
    action.use_fake_user = persistent
    slot = action.slots.new(id_type="OBJECT", name="Reference Hand")
    bag = action.layers.new("Reference trajectory").strips.new(type="KEYFRAME").channelbag(slot, ensure=True)
    coordinates = np.empty((len(frames), 2), dtype=np.float32)
    coordinates[:, 0] = frames
    for column, name in enumerate(names):
        path = hand.armature.pose.bones[name].path_from_id("rotation_quaternion")
        for index in range(4):
            curve = bag.fcurves.new(path, index=index, group_name=name)
            curve.keyframe_points.add(len(frames))
            coordinates[:, 1] = rotations[:, column, index]
            curve.keyframe_points.foreach_set("co", coordinates.ravel())
            for key in curve.keyframe_points:
                key.interpolation = "LINEAR"
            curve.update()
    action[TIMELINE_KEY] = json.dumps({
        "movement": timeline.movement.id, "timing": asdict(timeline.timing),
        "demo": timeline.demo, "frame_count": timeline.frame_count, "samples_per_frame": SAMPLES_PER_FRAME,
    })
    return action, trajectory
