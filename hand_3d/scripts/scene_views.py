import bpy
from mathutils import Matrix, Vector


def configure_render(resolution=640, *, diagnostic=False):
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.render.resolution_x = resolution
    scene.render.resolution_y = resolution
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.film_transparent = False
    scene.display.render_aa = "16" if diagnostic else "32"
    shading = scene.display.shading
    shading.light = "STUDIO"
    shading.studio_light = "paint.sl"
    shading.color_type = "MATERIAL" if diagnostic else "SINGLE"
    shading.single_color = (0.67, 0.48, 0.39)
    shading.show_shadows = True
    shading.show_cavity = True
    shading.cavity_type = "BOTH"
    shading.curvature_ridge_factor = 0.6
    shading.curvature_valley_factor = 0.5
    shading.show_specular_highlight = True
    if scene.world is None:
        scene.world = bpy.data.worlds.new("Neutral background")
    scene.world.color = (0.20, 0.20, 0.20)
    scene.view_settings.view_transform = "Standard"
    return scene


def add_cameras(center, scale, along, radial, palm, *, include_dorsal=False):
    directions = {
        "palmar": palm,
        "lateral": radial,
        "three_quarter": (0.62 * palm + 0.72 * radial - 0.23 * along).normalized(),
    }
    if include_dorsal:
        directions["dorsal"] = -palm
        directions["ulnar"] = -radial
    cameras = {}
    for view, direction in directions.items():
        camera = bpy.data.cameras.new(view)
        camera.type = "ORTHO"
        camera.ortho_scale = scale
        camera.clip_start = 0.001
        obj = bpy.data.objects.new(view, camera)
        bpy.context.scene.collection.objects.link(obj)
        obj.location = center + direction * (scale * 2.8)
        forward = -direction
        up = (along - along.dot(forward) * forward).normalized()
        right = forward.cross(up).normalized()
        obj.rotation_euler = Matrix((right, up, -forward)).transposed().to_euler()
        cameras[view] = obj
    bpy.context.scene.camera = cameras["three_quarter"]
    return cameras


def render_views(cameras, directory, views=None):
    directory.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene
    active = scene.camera
    for name in views or cameras:
        scene.camera = cameras[name]
        scene.render.filepath = str(directory / (name + ".png"))
        bpy.ops.render.render(write_still=True)
    scene.camera = active


def skeleton_overlay(armature, mapping, tips):
    """Render the actual joints and metacarpal links rather than display tails."""
    collection = bpy.data.collections.new("Skeleton audit")
    bpy.context.scene.collection.children.link(collection)
    colors = {
        "thumb": (0.83, 0.29, 0.14, 1), "index": (0.08, 0.39, 0.84, 1),
        "middle": (0.13, 0.58, 0.39, 1), "ring": (0.64, 0.23, 0.63, 1),
        "pinky": (0.78, 0.55, 0.08, 1),
    }

    def move_to_overlay(obj):
        for group in list(obj.users_collection):
            group.objects.unlink(obj)
        collection.objects.link(obj)

    wrist = armature.matrix_world @ armature.pose.bones[mapping["wrist"]].head
    for digit, chain in mapping["digits"].items():
        material = bpy.data.materials.new(digit)
        material.diffuse_color = colors[digit]
        joints = [wrist] + [armature.matrix_world @ armature.pose.bones[n].head for n in chain]
        joints.append(Vector(tips[digit]))
        for index, joint in enumerate(joints):
            bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=0.0023, location=joint)
            obj = bpy.context.object
            obj.name = f"{digit}_joint_{index}"
            obj.data.materials.append(material)
            move_to_overlay(obj)
        for start, end in zip(joints, joints[1:]):
            delta = end - start
            bpy.ops.mesh.primitive_cylinder_add(
                vertices=12, radius=0.0011, depth=delta.length, location=(start + end) / 2
            )
            obj = bpy.context.object
            obj.rotation_euler = delta.to_track_quat("Z", "Y").to_euler()
            obj.data.materials.append(material)
            move_to_overlay(obj)
    return collection
