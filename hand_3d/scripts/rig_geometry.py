import json
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector


ROOT = Path(__file__).resolve().parents[1]
SOURCE_NAME = "hand-posable.glb"
SOURCE = ROOT / "sources" / SOURCE_NAME
ORIGINAL = (
    ROOT.parent / "EMG_Prosthesis_TD3/matlab_code/acquisition/references" / SOURCE_NAME
)
DIGITS = ("thumb", "index", "middle", "ring", "pinky")
PRESETS = (0, 25, 50, 75, 100)


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def import_hand(path=SOURCE, *, bone_heuristic="TEMPERANCE", show_bone_shapes=False):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(
        filepath=str(path), bone_heuristic=bone_heuristic, disable_bone_shape=not show_bone_shapes
    )
    (armature,) = (obj for obj in bpy.context.scene.objects if obj.type == "ARMATURE")
    (mesh,) = (
        obj for obj in bpy.context.scene.objects
        if obj.type == "MESH"
        and any(m.type == "ARMATURE" and m.object == armature for m in obj.modifiers)
    )
    return armature, mesh


def mesh_world(mesh):
    obj = mesh.evaluated_get(bpy.context.evaluated_depsgraph_get())
    coords = np.empty(len(obj.data.vertices) * 3, dtype=np.float32)
    obj.data.vertices.foreach_get("co", coords)
    matrix = np.array(obj.matrix_world, dtype=np.float64)
    return coords.reshape(-1, 3) @ matrix[:3, :3].T + matrix[:3, 3]


def bone_head(armature, name):
    return armature.matrix_world @ armature.pose.bones[name].head


def anatomy_frame(armature, mapping):
    """Get a fixed view frame from the neutral metacarpal and MCP landmarks."""
    middle = bone_head(armature, mapping["digits"]["middle"][0])
    wrist = bone_head(armature, mapping["wrist"])
    index = bone_head(armature, mapping["digits"]["index"][0])
    pinky = bone_head(armature, mapping["digits"]["pinky"][0])
    along = (middle - wrist).normalized()
    radial = index - pinky
    radial = (radial - radial.dot(along) * along).normalized()
    palm = along.cross(radial).normalized() * mapping["palm_normal_sign"]
    return wrist, along, radial, palm


def dominant_groups(mesh):
    group_names = [g.name for g in mesh.vertex_groups]
    return [
        group_names[max(v.groups, key=lambda g: g.weight).group] if v.groups else ""
        for v in mesh.data.vertices
    ]


def fingertip_indices(armature, mesh, mapping):
    """Locate distal skin markers from the bind geometry and distal weights."""
    coords = mesh_world(mesh)
    labels = np.array(dominant_groups(mesh))
    result = {}
    for digit, chain in mapping["digits"].items():
        base = np.array(bone_head(armature, chain[-1]))
        direction = base - np.array(bone_head(armature, chain[-2]))
        direction /= np.linalg.norm(direction)
        indices = np.flatnonzero(labels == chain[-1])
        projection = (coords[indices] - base) @ direction
        result[digit] = indices[np.argsort(projection)[-min(12, len(indices)):]]
    return result


def label_triangles(mesh, mapping):
    """Label triangles interior to a digit, omitting ambiguous transition faces."""
    bone_to_part = {mapping["wrist"]: "palm"}
    for digit, chain in mapping["digits"].items():
        for name in chain:
            bone_to_part[name] = digit
    labels = [bone_to_part.get(name, "") for name in dominant_groups(mesh)]
    mesh.data.calc_loop_triangles()
    parts = {part: [] for part in ("palm", *DIGITS)}
    for tri in mesh.data.loop_triangles:
        a, b, c = tri.vertices
        if labels[a] and labels[a] == labels[b] == labels[c]:
            parts[labels[a]].append((a, b, c))
    return parts


def center_and_extent(samples):
    points = np.concatenate(samples)
    low, high = points.min(axis=0), points.max(axis=0)
    return Vector((high + low) / 2), float(np.linalg.norm(high - low))
