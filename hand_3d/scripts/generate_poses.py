"""Build the master scene and a portable open/close GLB test animation."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import bpy
import numpy as np

from hand_controller import HandController, capture_rest, install_limits
from rig_geometry import (
    PRESETS, ROOT, anatomy_frame, center_and_extent, fingertip_indices, import_hand,
    mesh_world, read_json, write_json,
)
from scene_views import add_cameras, configure_render, render_views
from surface_checks import SurfaceChecks


def config_from_disk():
    return {
        "mapping": read_json(ROOT / "config/bone_mapping.json"),
        "limits": read_json(ROOT / "config/joint_limits.json"),
        "trajectories": read_json(ROOT / "config/reference_poses.json"),
    }


def select_rig(armature):
    bpy.ops.object.select_all(action="DESELECT")
    armature.select_set(True)
    bpy.context.view_layer.objects.active = armature


def viewport(center, extent, camera):
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == "VIEW_3D":
                space = area.spaces.active
                space.overlay.show_overlays = False
                space.show_region_ui = True
                space.shading.type = "SOLID"
                space.shading.light = "STUDIO"
                space.shading.color_type = "SINGLE"
                space.shading.single_color = (0.67, 0.48, 0.39)
                space.shading.show_cavity = True
                space.region_3d.view_rotation = camera.rotation_euler.to_quaternion()
                space.region_3d.view_location = center
                space.region_3d.view_distance = extent * 1.40
                space.region_3d.view_perspective = "ORTHO"


def preview(controller, mesh, cameras, tip_indices, along, radial, palm):
    checks = SurfaceChecks(mesh, controller.mapping)
    readings = {}
    for percent in range(101):
        controller.set_opening(percent)
        bpy.context.view_layer.update()
        coords = mesh_world(mesh)
        readings[percent] = checks.crossings(coords)
        if percent in PRESETS:
            print(percent, "crossings", readings[percent])
            origin = controller.armature.matrix_world @ controller.armature.pose.bones[
                controller.mapping["wrist"]].head
            for digit, indices in tip_indices.items():
                delta = coords[indices].mean(axis=0) - np.array(origin)
                print(digit, [round(float(delta @ np.array(v)) * 1000, 1)
                              for v in (along, radial, palm)])
            render_views(cameras, ROOT / "reports/calibration_preview" / f"pose_{percent:03d}")
    write_json(ROOT / "reports/calibration_preview/crossings.json", readings)


def export_glb(controller, mesh):
    armature = controller.armature
    scene = bpy.context.scene
    for percent in range(101):
        frame = percent + 1
        scene.frame_set(frame)
        controller.set_opening(percent)
        for names in controller.mapping["digits"].values():
            for name in names:
                bone = armature.pose.bones[name]
                bone.keyframe_insert(data_path="rotation_quaternion", frame=frame, group=name)
    action = armature.animation_data.action
    action.name = "ReferenceOpening_0_to_100"
    for layer in action.layers:
        for strip in layer.strips:
            for bag in strip.channelbags:
                for curve in bag.fcurves:
                    for key in curve.keyframe_points:
                        key.interpolation = "LINEAR"
    scene.frame_set(1)
    select_rig(armature)
    mesh.select_set(True)
    extra = {}
    if "export_copyright" in bpy.ops.export_scene.gltf.get_rna_type().properties:
        extra["export_copyright"] = "Innerscene Corp / MakeHuman Community, CC0 1.0 Universal"
    bpy.ops.export_scene.gltf(
        filepath=str(ROOT / "models/hand_rigged.glb"), export_format="GLB", use_selection=True,
        export_skins=True, export_animations=True, export_animation_mode="ACTIVE_ACTIONS",
        export_force_sampling=True, export_optimize_animation_size=False,
        export_anim_slide_to_zero=True, export_nla_strips_merged_animation_name=action.name,
        export_extra_animations=False, **extra,
    )


def main():
    preview_only = "--preview" in sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else False
    config = config_from_disk()
    armature, mesh = import_hand()
    bpy.context.view_layer.update()
    _, along, radial, palm = anatomy_frame(armature, config["mapping"])
    tip_indices = fingertip_indices(armature, mesh, config["mapping"])
    capture_rest(armature, config)
    install_limits(armature, config)
    controller = HandController(armature)
    select_rig(armature)
    samples = [mesh_world(mesh)]
    for percent in range(0, 101, 10):
        controller.set_opening(percent)
        bpy.context.view_layer.update()
        samples.append(mesh_world(mesh))
    center, extent = center_and_extent(samples)
    configure_render(460 if preview_only else 720)
    cameras = add_cameras(center, extent * 1.02, along, radial, palm, include_dorsal=preview_only)
    if preview_only:
        preview(controller, mesh, cameras, tip_indices, along, radial, palm)
        return

    armature.data.display_type = "STICK"
    mesh.color = (0.67, 0.48, 0.39, 1)
    viewport(center, extent, cameras["three_quarter"])
    scene = bpy.context.scene
    scene.name = "Reference Hand"
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.length_unit = "MILLIMETERS"
    scene.render.fps = 25
    scene.frame_start = 1
    scene.frame_end = 101
    poses = {}
    for percent in PRESETS:
        controller.set_opening(percent)
        poses[str(percent)] = {
            name: list(armature.pose.bones[name].rotation_quaternion) for name in controller.rest
        }
    armature["hand_reference_poses"] = json.dumps(poses)
    armature["hand_ui_opening"] = 100.0
    armature["hand_ui_thumb"] = 100.0
    armature["hand_ui_synced"] = True
    armature["hand_ui_original"] = False
    armature["hand_ui_thumb_original"] = False
    note = bpy.data.texts.new("Reference Hand · Readme")
    note.write("En Windows, abre open_hand_master.cmd desde la carpeta hand_3d.\n"
               "En Blender, ve a Vista 3D > N > Mano.\n"
               "El archivo guarda las cinco poses y las transformaciones originales de la mano.\n"
               "Consulta README.md para usar el panel, la API de Python y la validación.\n")
    scene.frame_set(1)
    bpy.context.view_layer.update()
    (ROOT / "models").mkdir(exist_ok=True)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(ROOT / "models/hand_master.blend"))
    export_glb(controller, mesh)


if __name__ == "__main__":
    main()
