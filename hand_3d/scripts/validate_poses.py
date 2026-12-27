"""Reopen the BLEND and verify the native and exported skin through the pose sweep."""

import hashlib
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent))

import bpy
import numpy as np
from mathutils.kdtree import KDTree

from audit_rig import digest, glb_json
from hand_controller import CONFIG_PROPERTY, LIMIT_NAME, HandController
from rig_geometry import (
    DIGITS, ORIGINAL, PRESETS, ROOT, SOURCE, anatomy_frame, bone_head, dominant_groups, fingertip_indices,
    import_hand, mesh_world, write_json,
)
from surface_checks import SurfaceChecks


TOLERANCE_METERS = 0.0001


def master():
    (arm,) = (obj for obj in bpy.context.scene.objects if CONFIG_PROPERTY in obj)
    (mesh,) = (obj for obj in arm.children if obj.type == "MESH")
    return HandController(arm), mesh


def channels(controller, names=None):
    return tuple(
        tuple(list(b.location) + list(b.rotation_quaternion) + list(b.scale))
        for name in (names if names is not None else controller.rest)
        for b in [controller.armature.pose.bones[name]]
    )


def topology_signature(armature, mesh):
    hierarchy = {b.name: b.parent.name if b.parent else None for b in armature.data.bones}
    rest_matrices = {b.name: tuple(tuple(row) for row in b.matrix_local)
                     for b in armature.data.bones}
    group_names = [g.name for g in mesh.vertex_groups]
    digest_weights = hashlib.sha256()
    for vertex in mesh.data.vertices:
        data = (tuple(vertex.co), sorted((group_names[g.group], g.weight) for g in vertex.groups))
        digest_weights.update(repr(data).encode("utf-8"))
    return hierarchy, rest_matrices, digest_weights.hexdigest()


def max_array_error(a, b):
    return float(np.linalg.norm(a - b, axis=1).max())


def nearest_tree(points):
    tree = KDTree(len(points))
    for i, point in enumerate(points):
        tree.insert(point, i)
    tree.balance()
    return tree


def symmetric_vertex_error(a, b):
    if a.shape == b.shape and max_array_error(a, b) <= TOLERANCE_METERS:
        return max_array_error(a, b)
    ab = nearest_tree(b)
    ba = nearest_tree(a)
    return max(max(ab.find(point)[2] for point in a), max(ba.find(point)[2] for point in b))


def world_heads(controller):
    return np.array([bone_head(controller.armature, name) for name in sorted(controller.rest)])


def weights_by_name(mesh, names):
    labels = [g.name for g in mesh.vertex_groups]
    weights = np.zeros((len(mesh.data.vertices), len(names)), dtype=float)
    indices = {name: i for i, name in enumerate(names)}
    for vertex in mesh.data.vertices:
        for group in vertex.groups:
            name = labels[group.group]
            if name in indices:
                weights[vertex.index, indices[name]] = group.weight
    assert np.min(weights.sum(axis=1)) > 0.999, "Missing or unnormalized skin weights"
    return weights


def exercise_controls(controller, mesh):
    arm = controller.armature
    controller.set_opening(50)
    reference = channels(controller)
    controller.set_opening(0)
    controller.set_finger_openings(dict(zip(DIGITS, (30, 50, 48, 52, 45), strict=True)))
    controller.set_opening(50)
    assert reference == channels(controller), "Absolute pose call accumulated rotation"
    frozen = channels(controller)
    for values in ({"index": 0, "thumb": 200}, {"thumb": float("nan")}, {"unknown": 50}):
        try:
            controller.set_finger_openings(values)
        except ValueError:
            assert channels(controller) == frozen, "Invalid input caused a partial update"
        else:
            raise AssertionError(f"Invalid input was accepted: {values}")
    for digit, names in controller.mapping["digits"].items():
        controller.set_opening(50)
        excluded = [name for name in controller.rest if name not in names]
        independent = channels(controller, excluded)
        controller.set_finger_opening(digit, 10)
        assert independent == channels(controller, excluded), f"Changing {digit} changes other channels"
    second_arm = arm.copy()
    second_arm.data = arm.data.copy()
    second_mesh = mesh.copy()
    bpy.context.collection.objects.link(second_arm)
    bpy.context.collection.objects.link(second_mesh)
    second_mesh.parent = second_arm
    second_mesh.modifiers[0].object = second_arm
    second_arm.location.x += 0.35
    second = HandController(second_arm)
    second.set_opening(50)
    bpy.context.view_layer.update()
    baseline = channels(second), mesh_world(second_mesh)
    controller.set_opening(0)
    controller.set_thumb_opening(100)
    bpy.context.view_layer.update()
    assert channels(second) == baseline[0], "Other armature channels were overwritten"
    assert np.array_equal(mesh_world(second_mesh), baseline[1]), "Other mesh moved"
    bpy.data.objects.remove(second_mesh, do_unlink=True)
    bpy.data.objects.remove(second_arm, do_unlink=True)


def sweep(controller, mesh, tip_ids, palm_frame):
    arm = controller.armature
    checker = SurfaceChecks(mesh, controller.mapping)
    root = arm.pose.bones[controller.mapping["wrist"]]
    wrist_world = arm.matrix_world @ root.matrix
    wrist_error = 0.0
    initial = {}
    crossings = {}
    thumb_tests = {}
    samples = {}
    tips = {}
    thumb_radial = []
    world_segments = []
    wrist, along, radial, palm = palm_frame
    frame = np.array([along, radial, palm]).T
    for percent in range(101):
        controller.set_opening(percent)
        bpy.context.view_layer.update()
        initial[percent] = channels(controller)
        wrist_error = max(wrist_error, float(np.abs(np.array(arm.matrix_world @ root.matrix)
                                                   - np.array(wrist_world)).max()))
        coords = mesh_world(mesh)
        found = checker.crossings(coords)
        if found:
            crossings[percent] = found
        thumb_radial.append(float((coords[tip_ids["thumb"]].mean(axis=0) - np.array(wrist)) @ frame[:, 1]))
        world_segments.append(np.array([
            (bone_head(arm, child) - bone_head(arm, parent)).length
            for chain in controller.mapping["digits"].values() for parent, child in zip(chain, chain[1:])
        ]))
        if percent in PRESETS:
            samples[percent] = (world_heads(controller), coords, initial[percent])
            tips[percent] = {digit: [round(x, 3) for x in (coords[ids].mean(axis=0)
                              - np.array(wrist)) @ frame * 1000] for digit, ids in tip_ids.items()}
    for percent in range(100, -1, -1):
        controller.set_opening(percent)
        bpy.context.view_layer.update()
        assert channels(controller) == initial[percent], f"Direction-dependent channels at {percent}%"
        assert checker.crossings(mesh_world(mesh)) == crossings.get(percent, {}), "Sweep mismatch"
    for digit in DIGITS[1:]:
        # Closing angles about the verified Z axis decrease in magnitude during opening.
        flexion = np.array([controller.joint_angles(digit, percent) for percent in range(101)])
        assert np.all(np.diff(flexion[:, :, 2], axis=0) >= 0), f"{digit} flexion reverses direction"
    assert np.all(np.diff(thumb_radial) >= -0.0001), "Thumb reverses radial direction"
    for hand in (0, 50, 100):
        controller.set_opening(hand)
        for thumb in range(101):
            controller.set_thumb_opening(thumb)
            bpy.context.view_layer.update()
            found = checker.crossings(mesh_world(mesh))
            if found:
                thumb_tests[f"{hand}/{thumb}"] = found
    controller.set_opening(20)
    controller.set_thumb_opening(5)
    bpy.context.view_layer.update()
    off_trajectory = checker.crossings(mesh_world(mesh))
    closed_surface = samples[0][1]
    labels = dominant_groups(mesh)
    distal_surface = {
        digit: np.flatnonzero(np.isin(labels, controller.mapping["digits"][digit][1:]))
        for digit in DIGITS
    }
    distal_to_palm = {
        digit: round(checker.marker_clearance_mm(closed_surface, "palm", ids), 3)
        for digit, ids in distal_surface.items()
    }
    assert wrist_error == 0.0, f"Wrist changes in the reference sweep: {wrist_error}"
    segment_lengths = np.stack(world_segments)
    variation = np.ptp(segment_lengths, axis=0) / segment_lengths[100]
    return samples, {
        "sweep_samples_each_direction": 101,
        "wrist_matrix_max_difference": wrist_error,
        "world_segment_length_max_span_over_open_length_percent": round(float(variation.max()) * 100, 3),
        "synchronized_surface_crossings": crossings,
        "independent_thumb_samples": 303,
        "independent_surface_crossings": thumb_tests,
        "off_trajectory_example_hand_20_thumb_5": off_trajectory,
        "closed_intermediate_and_distal_skin_to_palm_min_mm": distal_to_palm,
        "closed_intermediate_and_distal_thumb_to_index_min_mm": round(
            checker.marker_clearance_mm(closed_surface, "index", distal_surface["thumb"]), 3
        ),
        "preset_fingertips_distal_radial_palmar_mm": tips,
    }


def check_persisted_poses(controller, samples):
    arm = controller.armature
    saved = json.loads(arm["hand_reference_poses"])
    assert set(saved) == {str(p) for p in PRESETS}
    for percent in PRESETS:
        controller.set_opening(percent)
        assert channels(controller) == samples[percent][2]
        for name in controller.rest:
            assert list(arm.pose.bones[name].rotation_quaternion) == saved[str(percent)][name]
    with TemporaryDirectory(prefix="reference_hand_") as directory:
        for percent in PRESETS:
            controller, _ = master()
            controller.set_opening(percent)
            path = Path(directory) / f"pose_{percent:03d}.blend"
            bpy.ops.wm.save_as_mainfile(filepath=str(path), copy=True)
            bpy.ops.wm.open_mainfile(filepath=str(path))
            controller, mesh = master()
            bpy.context.view_layer.update()
            assert channels(controller) == samples[percent][2], f"Lost the pose at {percent}%"
            assert max_array_error(mesh_world(mesh), samples[percent][1]) < 1e-6


def check_limits(controller, mesh):
    arm = controller.armature
    native = [b.constraints[LIMIT_NAME] for b in arm.pose.bones if b.name in controller.limits]
    assert len(native) == len(controller.limits)
    difference = 0
    for percent in PRESETS:
        controller.set_opening(percent)
        bpy.context.view_layer.update()
        limited = mesh_world(mesh)
        for limit in native:
            limit.mute = True
        bpy.context.view_layer.update()
        difference = max(difference, max_array_error(mesh_world(mesh), limited))
        for limit in native:
            limit.mute = False
    assert difference < 1e-6, "Calibrated pose is being clipped by native limits"
    digit = "index"
    name = controller.mapping["digits"][digit][1]
    lower = controller.limits[name][2][0]
    controller._apply_digit(digit, ((0, 0, 0), (0, 0, lower), (0, 0, 0)))
    bpy.context.view_layer.update()
    expected = np.array(arm.pose.bones[name].matrix)
    controller._apply_digit(digit, ((0, 0, 0), (0, 0, lower - 10), (0, 0, 0)))
    bpy.context.view_layer.update()
    assert np.abs(np.array(arm.pose.bones[name].matrix) - expected).max() < 1e-6, (
        "The native limit failed to clamp an out-of-range PIP rotation"
    )
    return difference * 1000


def round_trip(samples, original_hierarchy, original_weights, original_materials):
    path = ROOT / "models/hand_rigged.glb"
    payload = glb_json(path)
    (animation,) = payload["animations"]
    joint_names = {payload["nodes"][i]["name"] for i in payload["skins"][0]["joints"]}
    assert joint_names == set(original_hierarchy)
    arm, mesh = import_hand(path)
    hierarchy = {b.name: b.parent.name if b.parent else None for b in arm.pose.bones}
    assert hierarchy == original_hierarchy, "Export changed the hierarchy"
    assert [m.name for m in mesh.data.materials] == original_materials, "GLB lost material bindings"
    (action,) = bpy.data.actions
    start, end = action.frame_range
    scene = bpy.context.scene
    errors = {}
    for percent in PRESETS:
        heads, coords, _ = samples[percent]
        frame = start + (end - start) * percent / 100
        scene.frame_set(int(frame), subframe=frame - int(frame))
        bpy.context.view_layer.update()
        imported_heads = np.array([bone_head(arm, name) for name in sorted(hierarchy)])
        imported_coords = mesh_world(mesh)
        errors[percent] = {
            "heads_mm": max_array_error(heads, imported_heads) * 1000,
            "surface_vertices_mm": symmetric_vertex_error(coords, imported_coords) * 1000,
        }
    names = sorted(hierarchy)
    imported_weights = weights_by_name(mesh, names)
    coords = samples[100][1]
    original_tree = nearest_tree(coords)
    matched = np.array([original_tree.find(point)[1] for point in imported_coords])
    errors["weights_max_abs"] = float(np.abs(original_weights[matched] - imported_weights).max())
    errors["source_vertices"] = len(original_weights)
    errors["reimported_vertices"] = len(imported_weights)
    errors["glb_animation"] = animation.get("name")
    errors["materials"] = original_materials
    errors["imported_framerange"] = [start, end]
    errors["preserved_constraints"] = sum(len(b.constraints) for b in arm.pose.bones)
    errors["preserved_panel_data"] = CONFIG_PROPERTY in arm
    assert errors["weights_max_abs"] < 1e-4, "Skin weights changed on round trip"
    return errors


def main():
    source_hash = digest(SOURCE)
    if ORIGINAL.exists():
        assert digest(ORIGINAL) == source_hash, "The original and working source differ"
    source_arm, source_mesh = import_hand()
    bpy.context.view_layer.update()
    source_hierarchy, source_local, source_fingerprint = topology_signature(source_arm, source_mesh)
    original_materials = [material.name for material in source_mesh.data.materials]
    source_bind = mesh_world(source_mesh)
    bpy.ops.wm.open_mainfile(filepath=str(ROOT / "models/hand_master.blend"))
    controller, mesh = master()
    signature = topology_signature(controller.armature, mesh)
    assert signature == (source_hierarchy, source_local, source_fingerprint), "Master rig differs from source"
    controller.reset_rest_pose()
    bpy.context.view_layer.update()
    rest_error = max_array_error(source_bind, mesh_world(mesh))
    assert rest_error < 1e-6, f"Original surface differs by {rest_error} meters"
    tip_ids = fingertip_indices(controller.armature, mesh, controller.mapping)
    palm_frame = anatomy_frame(controller.armature, controller.mapping)
    exercise_controls(controller, mesh)
    samples, validation = sweep(controller, mesh, tip_ids, palm_frame)
    weight_values = weights_by_name(mesh, sorted(source_hierarchy))
    validation["native_limit_max_difference_mm"] = check_limits(controller, mesh)
    check_persisted_poses(controller, samples)
    validation.update(
        blender=bpy.app.version_string, source_sha256=source_hash, bind_max_difference_mm=rest_error * 1000,
        pose_save_reopen_count=len(PRESETS), channel_determinism=True, invalid_inputs_atomic=True,
        two_instance_isolation=True, single_digit_channel_isolation=True, manual_limit_clamp=True,
        glb=round_trip(samples, source_hierarchy, weight_values, original_materials),
    )
    write_json(ROOT / "reports/validation.json", validation)
    print(json.dumps({k: v for k, v in validation.items()
                      if k != "preset_fingertips_distal_radial_palmar_mm"}, indent=2))
    assert all(
        max(validation["glb"][p].values()) <= TOLERANCE_METERS * 1000 for p in PRESETS
    ), "GLB geometry exceeds 0.1 mm at one or more reference openings"
    assert not validation["synchronized_surface_crossings"], "BVH found synchronized sweep crossings"
    assert not validation["independent_surface_crossings"], "BVH found crossings in the thumb sweeps"


if __name__ == "__main__":
    main()
