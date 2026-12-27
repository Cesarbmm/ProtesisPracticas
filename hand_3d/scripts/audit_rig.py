import hashlib
import json
import shutil
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import bpy
import numpy as np

from rig_geometry import (
    DIGITS, ORIGINAL, ROOT, SOURCE, anatomy_frame, bone_head, center_and_extent,
    fingertip_indices, import_hand, mesh_world, write_json,
)
from scene_views import add_cameras, configure_render, render_views, skeleton_overlay


def glb_json(path):
    data = path.read_bytes()
    magic, version, size, length, chunk_type = struct.unpack_from("<4sIII4s", data)
    if (magic, version, size, chunk_type) != (b"glTF", 2, len(data), b"JSON"):
        raise ValueError(f"Invalid GLB 2.0 header: {path}")
    return json.loads(data[20:20 + length])


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def mapping_from_rig(armature, mesh):
    (wrist,) = (bone for bone in armature.pose.bones if bone.parent is None)
    mapping = {"wrist": wrist.name, "digits": {}, "palm_normal_sign": 1,
               "bone_heuristic": "TEMPERANCE"}
    for root in wrist.children:
        digit = root.name.split("_", maxsplit=1)[0]
        chain = [root.name]
        while root.children:
            (root,) = root.children
            chain.append(root.name)
        mapping["digits"][digit] = chain
    if set(mapping["digits"]) != set(DIGITS):
        raise ValueError("The imported rig does not have the five expected digit chains")
    mapping["digits"] = {digit: mapping["digits"][digit] for digit in DIGITS}
    _, _, _, normal = anatomy_frame(armature, mapping)
    pts = mesh_world(mesh)
    tips = fingertip_indices(armature, mesh, mapping)
    bends = []
    for digit in DIGITS[1:]:
        mcp, pip, dip = [np.array(bone_head(armature, name)) for name in mapping["digits"][digit]]
        primary = pip - mcp
        tip = pts[tips[digit]].mean(axis=0)
        ratio = (np.linalg.norm(dip - pip) + np.linalg.norm(tip - dip)) / np.linalg.norm(primary)
        bends.append(float((tip - pip - ratio * primary) @ np.array(normal)))
    mapping["palm_normal_sign"] = 1 if np.median(bends) > 0 else -1
    return mapping


def matrix(value):
    return [list(row) for row in value]


def animation_data(owner):
    data = owner.animation_data
    return {
        "action": data.action.name if data and data.action else None,
        "nla_tracks": [track.name for track in data.nla_tracks] if data else [],
        "drivers": [curve.data_path for curve in data.drivers] if data else [],
    }


def constraints(owner):
    return [{"name": c.name, "type": c.type, "influence": c.influence}
            for c in owner.constraints]


def scene_inventory(armature, mesh):
    objects = []
    for obj in bpy.data.objects:
        data = {
            "name": obj.name, "type": obj.type,
            "collections": [c.name for c in obj.users_collection],
            "parent": obj.parent.name if obj.parent else None, "dimensions": list(obj.dimensions),
            "location": list(obj.location), "rotation_mode": obj.rotation_mode,
            "scale": list(obj.scale), "matrix_local": matrix(obj.matrix_local),
            "matrix_world": matrix(obj.matrix_world), "constraints": constraints(obj),
            "animation": animation_data(obj),
        }
        if obj.type == "MESH":
            weights = {g.index: [] for g in obj.vertex_groups}
            totals = []
            for vertex in obj.data.vertices:
                totals.append(sum(g.weight for g in vertex.groups))
                for group in vertex.groups:
                    if group.weight > 0:
                        weights[group.group].append(group.weight)
            data.update(
                vertex_count=len(obj.data.vertices),
                polygon_count=len(obj.data.polygons),
                materials=[m.name for m in obj.data.materials],
                modifiers=[{"name": m.name, "type": m.type,
                            "target": m.object.name if m.type == "ARMATURE" and m.object else None}
                           for m in obj.modifiers],
                weights=[{"bone": g.name, "count": len(weights[g.index]),
                          "min": min(weights[g.index], default=0),
                          "max": max(weights[g.index], default=0)} for g in obj.vertex_groups],
                unweighted=sum(total == 0 for total in totals),
                max_weight_sum_error=max(abs(1 - x) for x in totals),
            )
        objects.append(data)
    bones = []
    for bone in armature.pose.bones:
        rest = bone.bone
        world = armature.matrix_world @ rest.matrix_local
        bones.append({
            "name": bone.name, "parent": bone.parent.name if bone.parent else None,
            "children": [b.name for b in bone.children], "deform": rest.use_deform,
            "length_local": rest.length, "head_local": list(rest.head_local),
            "tail_local": list(rest.tail_local), "head_world": list(armature.matrix_world @ bone.head),
            "tail_world": list(armature.matrix_world @ bone.tail),
            "rest_matrix": matrix(rest.matrix_local), "rest_matrix_world": matrix(world),
            "pose_matrix": matrix(bone.matrix), "basis_matrix": matrix(bone.matrix_basis),
            "local_axes_in_armature": [list(axis) for axis in rest.matrix_local.to_3x3().col],
            "local_axes_in_world": [list(axis.normalized()) for axis in world.to_3x3().col],
            "custom_shape": bone.custom_shape.name if bone.custom_shape else None,
            "constraints": constraints(bone),
        })
    return {
        "collections": [{"name": c.name, "objects": [o.name for o in c.objects],
                         "hide_viewport": c.hide_viewport, "hide_render": c.hide_render}
                        for c in [bpy.context.scene.collection, *bpy.data.collections]],
        "objects": objects,
        "materials": [
            {"name": material.name, "diffuse_color": list(material.diffuse_color),
             "nodes": [{"name": n.name, "type": n.bl_idname}
                       for n in material.node_tree.nodes] if material.node_tree else []}
            for material in bpy.data.materials
        ],
        "armature": {"name": armature.name, "pose_position": armature.data.pose_position,
                     "world_determinant": armature.matrix_world.to_3x3().determinant(),
                     "bones": bones},
        "actions": [a.name for a in bpy.data.actions],
        "surface": mesh.name,
    }


def main():
    expected_hash = "4e9a6219f4147f80fbd29cd4c349e1ae1d59d436d81822a0da8247984cb2d4e9"
    if ORIGINAL.exists() and digest(ORIGINAL) != expected_hash:
        raise ValueError("The original acquisition asset no longer matches the audited source")
    if not SOURCE.exists():
        SOURCE.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ORIGINAL, SOURCE)
    if digest(SOURCE) != expected_hash:
        raise ValueError("The copied source does not match the audited GLB")
    raw = glb_json(SOURCE)
    default_armature, default_mesh = import_hand(bone_heuristic="BLENDER", show_bone_shapes=True)
    bpy.context.view_layer.update()
    default_geometry = mesh_world(default_mesh)
    default_view = scene_inventory(default_armature, default_mesh)
    armature, mesh = import_hand(show_bone_shapes=True)
    bpy.context.view_layer.update()
    mapping = mapping_from_rig(armature, mesh)
    write_json(ROOT / "config/bone_mapping.json", mapping)
    audit = scene_inventory(armature, mesh)
    audit.update(
        blender=bpy.app.version_string, source=SOURCE.name, sha256=expected_hash,
        gltf_length_unit="meter",
        glb={"asset": raw["asset"], "skins": raw["skins"], "animations": raw.get("animations", []),
             "extensions": raw.get("extensionsUsed", []),
             "nodes": [n.get("name") for n in raw["nodes"]]},
        fk="La jerarquía de huesos deformadores permite aplicar rotaciones locales directas.",
        mapping=mapping,
        default_import_visualization=default_view,
        rest_surface_delta_between_import_heuristics_mm=float(
            np.linalg.norm(mesh_world(mesh) - default_geometry, axis=1).max() * 1000
        ),
    )
    write_json(ROOT / "reports/rig_audit.json", audit)
    rows = "\n".join(f"| {d} | {' → '.join(names)} |" for d, names in mapping["digits"].items())
    (ROOT / "reports/rig_audit.md").write_text(f"""# Auditoría del GLB local

Medido en Blender {bpy.app.version_string}, importación `TEMPERANCE`. El original y su
copia tienen SHA-256 `{expected_hash}`. La descarga oficial se verificó byte a byte
por SHA-256 durante la inspección.

| Región | Huesos |
| --- | --- |
| Muñeca y palma | {mapping["wrist"]} |
{rows}

- Malla principal de {len(mesh.data.vertices):,} vértices y {len(mesh.data.polygons):,} caras,
  un material y un modificador Armature. Todos sus vértices tienen peso.
- {len(armature.data.bones)} huesos, con cadenas de tres segmentos por dedo. La raíz
  común representa muñeca y palma. La pose importada es la postura de enlace del GLB.
- Escala del armature redondeada a {tuple(round(x, 5) for x in armature.scale)}.
  Se conservan su transformación y las matrices de enlace. La escena de presentación
  usa un marco fijo derivado de las articulaciones.
- El GLB y la escena importada carecen de acciones, constraints y drivers.
  Las rotaciones locales reproducen un control FK; el rig importado carece de IK.
- Con la heurística predeterminada `BLENDER`, el importador asigna la forma
  personalizada `Icosphere` a los 16 huesos. La esfera auxiliar aparece en la
  colección oculta `glTF_not_exported` y carece de pesos. Con `TEMPERANCE`, usado
  para el maestro, los huesos apuntan hacia el siguiente centro articular y la
  esfera no se genera. Se inventariaron ambas importaciones. Las capturas de
  esqueleto muestran los centros articulares y los enlaces entre ellos.
- [rig_audit.json](rig_audit.json) registra matrices, ejes, coordenadas, escalas, colecciones, objetos
  y estadísticas de pesos. Los resultados por eje se generan en [joint_calibration.md](joint_calibration.md).

Fuente [Innerscene, Posable anatomical right hand](https://www.innerscene.com/tools/library/3d-parts/posable-anatomical-right-hand-f6098b4f).
Visor [hand-posable.glb](https://www.innerscene.com/v/5mxEMJSd7j13yI1az2Ijo3).
La ficha atribuye la malla, el rig y los pesos a MakeHuman/MPFB bajo CC0. Los
metadatos del GLB dedican la obra derivada a [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/).
""", encoding="utf-8")

    configure_render(480, diagnostic=True)
    coords = mesh_world(mesh)
    center, extent = center_and_extent([coords])
    _, along, radial, palm = anatomy_frame(armature, mapping)
    cameras = add_cameras(center, extent * 1.05, along, radial, palm, include_dorsal=True)
    render_views(cameras, ROOT / "reports/audit_views/mesh", ("palmar", "lateral", "three_quarter", "dorsal"))
    tips = {digit: coords[ids].mean(axis=0) for digit, ids in
            fingertip_indices(armature, mesh, mapping).items()}
    skeleton_overlay(armature, mapping, tips)
    mesh.hide_render = True
    render_views(cameras, ROOT / "reports/audit_views/skeleton", ("palmar", "lateral", "three_quarter"))


if __name__ == "__main__":
    main()
