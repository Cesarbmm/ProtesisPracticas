"""Render the five reference openings using the cameras saved in the master."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import bpy

from hand_controller import CONFIG_PROPERTY, HandController
from rig_geometry import PRESETS, ROOT
from scene_views import render_views


def main():
    bpy.ops.wm.open_mainfile(filepath=str(ROOT / "models/hand_master.blend"))
    (arm,) = (obj for obj in bpy.context.scene.objects if CONFIG_PROPERTY in obj)
    controller = HandController(arm)
    cameras = {name: bpy.data.objects[name] for name in ("palmar", "lateral", "three_quarter")}
    review = "--" in sys.argv and "--sweep-review" in sys.argv[sys.argv.index("--") + 1:]
    percentages = (12, 20, 37, 63, 87) if review else PRESETS
    directory = ROOT / ("reports/sweep_views" if review else "renders")
    for percent in percentages:
        controller.set_opening(percent)
        bpy.context.view_layer.update()
        render_views(cameras, directory / f"pose_{percent:03d}")


if __name__ == "__main__":
    main()
