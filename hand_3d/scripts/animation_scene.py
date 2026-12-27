"""Fit three fixed cameras to the entire reference hand sweep."""

import bpy
import numpy as np
from mathutils import Matrix, Vector

from rig_geometry import anatomy_frame, mesh_world


VIEWS = ("palmar", "lateral", "three_quarter")


def set_format(scene, width, height, engine):
    if engine not in ("BLENDER_WORKBENCH", "BLENDER_EEVEE", "CYCLES"):
        raise ValueError("Unsupported render engine")
    if any(type(n) is not int or n < 2 or n % 2 for n in (width, height)):
        raise ValueError("Width and height must be positive even integers")
    scene.render.engine = engine
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.color_depth = "8"
    scene.render.image_settings.compression = 12


def set_camera_view(scene, camera):
    scene.camera = camera
    aspect = scene.render.resolution_x / scene.render.resolution_y
    camera.data.ortho_scale = max(
        camera["reference_width_m"] * max(1, 1 / aspect),
        camera["reference_height_m"] * max(1, aspect),
    )


def add_soft_lights(scene, center, along, radial, palm):
    collection = bpy.data.collections.new("Presentation lighting")
    scene.collection.children.link(collection)
    for name, direction, power, size in (
        ("Key", palm + along * 0.8 + radial * 0.5, 18, 0.45),
        ("Fill", palm - radial + along * 0.2, 11, 0.50),
        ("Rim", -palm + along * 0.6, 6, 0.38),
    ):
        data = bpy.data.lights.new(name, "AREA")
        data.energy = power
        data.shape = "DISK"
        data.size = size
        light = bpy.data.objects.new(name, data)
        collection.objects.link(light)
        light.location = center + direction.normalized() * 0.45
        light.rotation_euler = (center - light.location).to_track_quat("-Z", "Y").to_euler()


def prepare_scene(hand, mesh, settings):
    scene = bpy.context.scene
    hand.reset_rest_pose()
    bpy.context.view_layer.update()
    _, along, radial, palm = anatomy_frame(hand.armature, hand.mapping)
    samples = []
    for percent in range(101):
        hand.set_opening(percent)
        bpy.context.view_layer.update()
        samples.append(mesh_world(mesh))
    world = np.concatenate(samples)
    world_center = Vector((world.max(axis=0) + world.min(axis=0)) / 2)
    directions = {
        "palmar": palm,
        "lateral": radial,
        "three_quarter": (palm * 0.75 + radial * 0.66 - along * 0.13).normalized(),
    }
    for view, direction in directions.items():
        camera = bpy.data.objects[view]
        camera.data.type = "ORTHO"
        forward = -direction
        up = (along - along.dot(direction) * direction).normalized()
        right = forward.cross(up).normalized()
        basis = Matrix((right, up, direction))
        points = world @ np.array(basis).T
        low, high = points.min(axis=0), points.max(axis=0)
        focus = basis.transposed() @ Vector((low + high) / 2)
        camera.location = focus + direction * 0.65
        camera.rotation_euler = basis.transposed().to_euler()
        camera["reference_width_m"] = float((high[0] - low[0]) / 0.84)
        camera["reference_height_m"] = float((high[1] - low[1]) / 0.84)
    set_format(scene, settings["width"], settings["height"], settings["engine"])
    set_camera_view(scene, bpy.data.objects[settings["perspective"]])
    shading = scene.display.shading
    shading.light = "STUDIO"
    shading.studio_light = "paint.sl"
    shading.color_type = "SINGLE"
    shading.single_color = (0.65, 0.49, 0.41)
    shading.show_shadows = False
    shading.show_specular_highlight = False
    shading.show_cavity = True
    shading.cavity_type = "SCREEN"
    shading.curvature_ridge_factor = 0.36
    shading.curvature_valley_factor = 0.30
    scene.display.render_aa = "16"
    scene.render.film_transparent = False
    scene.world.color = (0.20, 0.20, 0.20)
    scene.world.use_nodes = True
    background = scene.world.node_tree.nodes.get("Background")
    background.inputs["Color"].default_value = (0.20, 0.20, 0.20, 1)
    background.inputs["Strength"].default_value = 0.8
    add_soft_lights(scene, world_center, along, radial, palm)
    scene.view_settings.view_transform = "Standard"
    scene.name = "Animated Reference Hand"
    scene.render.filepath = "//"
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == "VIEW_3D":
                space = area.spaces.active
                space.overlay.show_overlays = False
                space.show_region_ui = True
                space.region_3d.view_perspective = "CAMERA"
    return scene
