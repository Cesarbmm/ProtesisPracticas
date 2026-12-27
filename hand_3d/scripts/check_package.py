"""Offline packaging check. Open both native files and exercise synthetic poses only."""
import hashlib
import json
from pathlib import Path
import sys
import bpy

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from hand_controller import HandController
from animation_controller import MOVEMENTS, Timing, Timeline


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(value, msg):
    if not value:
        raise ValueError(msg)


def test():
    manifest = json.loads((ROOT / "animations/manifest.json").read_text(encoding="utf-8"))
    require({c["id"] for c in manifest["clips"]} == set(MOVEMENTS), "clips")
    for c in manifest["clips"]:
        require(sha(ROOT / "models/hand_master.blend") == c["master_blend_sha256"], "master SHA")
        require(sha(ROOT / "scripts/hand_controller.py") == c["hand_controller_sha256"], "controller SHA")
        require(sha(ROOT / "scripts/animation_controller.py") == c["animation_controller_sha256"], "timeline SHA")
        require((ROOT / c["trajectory"]).is_file(), "missing trajectory")
    for filename in ["hand_master.blend", "hand_animated.blend"]:
        bpy.ops.wm.open_mainfile(filepath=str(ROOT / "models" / filename), load_ui=False, use_scripts=False)
        rigs = [obj for obj in bpy.data.objects if obj.type == "ARMATURE" and "hand_kinematics" in obj]
        require(len(rigs) == 1 and len(rigs[0].pose.bones) == 16, "armature")
        notes = {"Reference Hand · Readme", "Animation · Readme"}
        require(not bpy.data.libraries and all(t.name in notes and not t.use_module for t in bpy.data.texts),
                "external library or unexpected text")
        arm = rigs[0]
        controller = HandController(arm)
        wrist = arm.pose.bones[controller.mapping["wrist"]]
        before = wrist.matrix_basis.copy()
        for number in (0, 25, 50, 75, 100):
            controller.set_opening(number)
            require(before == wrist.matrix_basis, "wrist moved")
        for m in MOVEMENTS.values():
            tl = Timeline(m, Timing())
            require(tl.apply_at(controller, 0).opening == m.start, "start")
            require(tl.apply_at(controller, tl.duration_s).opening == m.end, "end")
        if "animated" in filename:
            require(len(bpy.data.actions) >= len(MOVEMENTS), "actions")
        print("PASS", filename, len(arm.pose.bones), len(bpy.data.actions))


if __name__ == "__main__":
    test()
