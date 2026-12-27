"""Exercise the animated launcher in its own Blender desktop process."""

import traceback
from pathlib import Path

import bpy

from animation_panel import RUNNING, active_action, show_tab, timeline_from_settings
from animation_controller import MOVEMENTS
from rig_geometry import ROOT, write_json


RESULT = ROOT / "reports/animation_panel_validation.json"
SCREENSHOT = ROOT / "reports/animation_panel_validation.png"


def failure():
    write_json(RESULT, {"status": "failed", "traceback": traceback.format_exc()})
    bpy.ops.wm.quit_blender("EXEC_DEFAULT")


def capture():
    try:
        assert bpy.ops.screen.screenshot(filepath=str(SCREENSHOT)) == {"FINISHED"}
        assert SCREENSHOT.is_file()
        write_json(RESULT, {
            "status": "passed", "blender": bpy.app.version_string,
            "selected_official_actions": list(MOVEMENTS),
            "normalized_speed_and_linear_preview": True,
            "one_shot_stopped_at_last_frame": True,
            "demo_loop_remained_active_past_first_cycle": True,
            "manual_controls_after_detach": True, "screenshot": SCREENSHOT.name,
        })
    except Exception:
        failure()
        return None
    bpy.ops.wm.quit_blender("EXEC_DEFAULT")
    return None


def check_demo():
    try:
        scene = bpy.context.scene
        settings = scene.hand_animation
        assert scene.as_pointer() in RUNNING, "Demonstration stopped after its first cycle"
        assert 0 <= scene.frame_current < timeline_from_settings(settings).frame_count
        assert bpy.ops.hand_animation.play("INVOKE_DEFAULT") == {"FINISHED"}
        bpy.app.timers.register(check_manual, first_interval=.3)
    except Exception:
        failure()
    return None


def check_manual():
    try:
        scene = bpy.context.scene
        assert scene.as_pointer() not in RUNNING
        assert bpy.ops.hand_animation.reset() == {"FINISHED"}
        assert active_action(bpy.context) is None
        arm = next(o for o in scene.objects if o.type == "ARMATURE")
        arm.reference_hand_ui.opening = 25
        arm.reference_hand_ui.synced = False
        arm.reference_hand_ui.thumb = 50
        assert arm.get("hand_ui_opening") == 25 and arm.get("hand_ui_thumb") == 50
        settings = scene.hand_animation
        settings.movement = "closing_075"
        settings.timing_mode = "normalized_speed"
        settings.initial_hold_s = .75
        settings.full_range_duration_s = 4
        settings.final_hold_s = .65
        settings.fps = 60
        settings.easing = "smoothstep"
        settings.demo = False
        assert bpy.ops.hand_animation.generate() == {"FINISHED"}
        scene.frame_set(125)
        show_tab()
        bpy.app.timers.register(capture, first_interval=.6)
    except Exception:
        failure()
    return None


def check_one_shot():
    try:
        scene = bpy.context.scene
        settings = scene.hand_animation
        assert scene.as_pointer() not in RUNNING, "Official playback did not stop"
        assert scene.frame_current == scene.frame_end, "Official playback returned to the start"
        settings.demo = True
        timeline = timeline_from_settings(settings)
        assert timeline.demo
        assert bpy.ops.hand_animation.play("INVOKE_DEFAULT") == {"RUNNING_MODAL"}
        bpy.app.timers.register(check_demo, first_interval=timeline.duration_s + .25)
    except Exception:
        failure()
    return None


def start():
    try:
        assert not bpy.app.background
        scene = bpy.context.scene
        assert Path(bpy.data.filepath).name == "hand_animated.blend"
        assert hasattr(bpy.types, "STIMULUS_PT_panel")
        settings = scene.hand_animation
        for name in MOVEMENTS:
            settings.movement = name
            assert bpy.ops.hand_animation.generate() == {"FINISHED"}
            assert active_action(bpy.context).name == name
            assert scene.frame_end == int(active_action(bpy.context).frame_range[1]) - 1
        settings.movement = "opening_050"
        settings.timing_mode = "normalized_speed"
        settings.initial_hold_s = .1
        settings.full_range_duration_s = .6
        settings.final_hold_s = .1
        settings.easing = "linear"
        settings.fps = 30
        assert bpy.ops.hand_animation.generate() == {"FINISHED"}
        assert active_action(bpy.context).name.startswith("preview_")
        timeline = timeline_from_settings(settings)
        assert timeline.motion == 9 and timeline.frame_count == 15
        assert bpy.ops.hand_animation.play("INVOKE_DEFAULT") == {"RUNNING_MODAL"}
        bpy.app.timers.register(check_one_shot, first_interval=timeline.duration_s + .35)
    except Exception:
        failure()
    return None


if __name__ == "__main__":
    bpy.app.timers.register(start, first_interval=1.2)
