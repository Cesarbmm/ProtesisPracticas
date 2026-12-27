"""Smoke test the actual GUI launcher, panel registration, properties and operators."""

import traceback

import bpy

from blender_panel import active_hand
from hand_controller import HandController
from rig_geometry import PRESETS, ROOT, write_json


def rotations(armature, names):
    return {name: tuple(armature.pose.bones[name].rotation_quaternion) for name in names}


def exercise_panel():
    assert not bpy.app.background
    armature = active_hand(bpy.context)
    settings = armature.reference_hand_ui
    controller = HandController(armature)
    assert settings.opening == 100
    assert settings.synced
    assert hasattr(bpy.types, "HAND_PT_reference")
    window = bpy.context.window
    area = next(a for a in window.screen.areas if a.type == "VIEW_3D")
    region = next(r for r in area.regions if r.type == "UI")
    assert area.spaces.active.show_region_ui and region.width > 0
    region.active_panel_category = "Mano"
    for percent in PRESETS:
        assert bpy.ops.hand.reference_preset(percent=percent) == {"FINISHED"}
        assert settings.opening == settings.thumb == percent
    settings.opening = 62.5
    assert settings.opening == settings.thumb == 62.5
    settings.synced = False
    other_names = [n for d, names in controller.mapping["digits"].items() if d != "thumb" for n in names]
    before = rotations(armature, other_names)
    settings.thumb = 28.5
    assert settings.thumb == 28.5 and rotations(armature, other_names) == before
    thumb_names = controller.mapping["digits"]["thumb"]
    before = rotations(armature, thumb_names)
    assert bpy.ops.hand.reference_preset(percent=50) == {"FINISHED"}
    assert settings.opening == 50 and settings.thumb == 28.5
    assert rotations(armature, thumb_names) == before
    settings.synced = True
    assert settings.thumb == 50 and rotations(armature, thumb_names) != before
    assert bpy.ops.hand.reference_reset() == {"FINISHED"}
    for name, (_, orientation, _) in controller.rest.items():
        assert tuple(orientation) == tuple(armature.pose.bones[name].rotation_quaternion)
    bpy.ops.hand.reference_preset(percent=50)
    settings.synced = False
    settings.thumb = 28.5
    area.tag_redraw()


def finish():
    report = ROOT / "reports/panel_validation.json"
    try:
        filepath = ROOT / "reports/panel_validation.png"
        assert bpy.ops.screen.screenshot(filepath=str(filepath)) == {"FINISHED"}
        assert filepath.is_file(), "Panel screenshot was not created"
        write_json(report, {"status": "passed", "blender": bpy.app.version_string,
                            "presets": PRESETS, "independent_thumb": True, "reset": True,
                            "screenshot": filepath.name})
    except Exception:
        write_json(report, {"status": "failed", "traceback": traceback.format_exc()})
    bpy.ops.wm.quit_blender("EXEC_DEFAULT")
    return None


def start():
    try:
        exercise_panel()
    except Exception:
        write_json(ROOT / "reports/panel_validation.json",
                   {"status": "failed", "traceback": traceback.format_exc()})
        bpy.ops.wm.quit_blender("EXEC_DEFAULT")
    else:
        bpy.app.timers.register(finish, first_interval=0.8)
    return None


if __name__ == "__main__":
    bpy.app.timers.register(start, first_interval=1.2)
