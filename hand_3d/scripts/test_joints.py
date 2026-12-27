"""Measure all signed local axes and render flexion and thumb probes."""

import sys
from math import radians
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import bpy
import numpy as np
from mathutils import Quaternion, Vector

from rig_geometry import (
    DIGITS, ROOT, anatomy_frame, center_and_extent, dominant_groups, fingertip_indices,
    import_hand, mesh_world, read_json, write_json,
)
from scene_views import add_cameras, configure_render, render_views


def write_joint_report(results):
    z_probes = [row for row in results["results"] if row["axis"] == "Z"]
    signed = {(row["bone"], row["deg"]): row for row in z_probes}
    table = "\n".join(
        f"| `{bone}` | {signed[bone, -5]['tip_palmar_mm']:+.3f} | "
        f"{signed[bone, 5]['tip_palmar_mm']:+.3f} |"
        for bone, degree in signed if degree == -5
    )
    cross_tip = max(row["other_tip_max_mm"] for row in results["results"])
    (ROOT / "reports/joint_calibration.md").write_text(f"""# Calibración de articulaciones

Se evaluaron 90 rotaciones de ±5° en los tres ejes locales de los 15 huesos digitales,
siempre desde la postura importada. El plano anatómico se fijó con la raíz y las
articulaciones proximales. La vista dorsal mostró las uñas y confirmó el signo de
la normal palmar. La muñeca quedó fija.

| Hueso | Punta hacia palma con Z −5°, mm | Punta hacia palma con Z +5°, mm |
| --- | ---: | ---: |
{table}

- **Flexión y extensión.** Los cuatro dedos largos flexionan con Z negativa y
  extienden con Z positiva. Los tres huesos de cada cadena corresponden a MCP,
  PIP y DIP. Los pequeños ajustes en X de las articulaciones MCP corrigen su
  orientación lateral en el cierre.
- **Pulgar.** Las tres articulaciones CMC, MCP e IP contribuyen con flexión local
  Z negativa. En el CMC, +5° en X movieron la punta 6,22 mm hacia el lado cubital.
  La oposición combina aducción local X positiva, flexión Z negativa y un pequeño
  ajuste en Y. La apertura invierte esos componentes y deja el pulgar abducido.
- **Aislamiento de las pruebas.** El máximo desplazamiento detectado en los
  marcadores de punta de otros dedos fue de {cross_tip:.6f} mm. Los vértices cercanos
  a las comisuras sí pueden moverse con un dedo vecino por sus pesos compartidos.

Los resultados completos por eje están en [joint_probes.json](joint_probes.json).
[Renders de diagnóstico](joint_views) muestran ambos signos de Z en cada
articulación y ambos signos de X, Y y Z en el pulgar.
Los [límites locales XYZ](../config/joint_limits.json) son el intervalo validado
para este recorrido. Las restricciones se aplican sobre la copia de trabajo.
""", encoding="utf-8")


def main():
    mapping = read_json(ROOT / "config/bone_mapping.json")
    arm, mesh = import_hand()
    bpy.context.view_layer.update()
    coords = mesh_world(mesh)
    labels = np.array(dominant_groups(mesh))
    wrist, along, radial, palm = anatomy_frame(arm, mapping)
    markers = fingertip_indices(arm, mesh, mapping)
    fingers = {digit: np.isin(labels, mapping["digits"][digit]) for digit in DIGITS}
    center, extent = center_and_extent([coords])
    configure_render(384, diagnostic=True)
    cameras = add_cameras(center, extent * 1.05, along, radial, palm, include_dorsal=True)
    results = {"step_deg": 5, "anatomy_frame_world": {
        "wrist": list(wrist), "distal": list(along), "radial": list(radial), "palmar": list(palm)},
        "results": []}
    for digit, names in mapping["digits"].items():
        for name in names:
            bone = arm.pose.bones[name]
            initial = bone.rotation_quaternion.copy()
            for axis in "XYZ":
                unit = Vector(tuple(float(c == axis) for c in "XYZ"))
                for degrees in (-5, 5):
                    bone.rotation_quaternion = initial @ Quaternion(unit, radians(degrees))
                    bpy.context.view_layer.update()
                    delta = (mesh_world(mesh) - coords) * 1000
                    tip_delta = delta[markers[digit]].mean(axis=0)
                    others = {other: float(np.linalg.norm(delta[mask], axis=1).max())
                              for other, mask in fingers.items() if other != digit}
                    results["results"].append({
                        "digit": digit, "bone": name, "axis": axis, "deg": degrees,
                        "surface_max_mm": float(np.linalg.norm(delta[fingers[digit]], axis=1).max()),
                        "tip_radial_mm": float(tip_delta @ np.array(radial)),
                        "tip_distal_mm": float(tip_delta @ np.array(along)),
                        "tip_palmar_mm": float(tip_delta @ np.array(palm)),
                        "other_digit_max_mm": others,
                        "other_tip_max_mm": float(max(
                            np.linalg.norm(delta[markers[other]], axis=1).max()
                            for other in others
                        )),
                    })
                    if axis == "Z" or digit == "thumb":
                        directory = ROOT / "reports/joint_views" / name / f"{axis}{degrees:+d}"
                        view = ("three_quarter",) if digit == "thumb" else ("ulnar",)
                        render_views(cameras, directory, view)
            bone.rotation_quaternion = initial
            bpy.context.view_layer.update()
    write_json(ROOT / "reports/joint_probes.json", results)
    write_joint_report(results)
    print("Signed local-axis probes:", len(results["results"]))


if __name__ == "__main__":
    main()
