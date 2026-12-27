"""Instance-local FK control for the calibrated hand."""

import json
from bisect import bisect_right
from collections.abc import Mapping
from math import isfinite, radians
from numbers import Real

from mathutils import Euler, Quaternion


CONFIG_PROPERTY = "hand_kinematics"
REST_PROPERTY = "hand_original_channels"
LIMIT_NAME = "Reference hand · Local XYZ limits"


def capture_rest(armature, config):
    """Save the original channels before assigning the first programmatic pose."""
    bones = {config["mapping"]["wrist"]}
    for chain in config["mapping"]["digits"].values():
        bones.update(chain)
    rest = {}
    for name in sorted(bones):
        bone = armature.pose.bones[name]
        if bone.rotation_mode != "QUATERNION":
            raise ValueError(f"{name} must use quaternion pose channels")
        rest[name] = [list(bone.location), list(bone.rotation_quaternion), list(bone.scale)]
    armature[CONFIG_PROPERTY] = json.dumps(config)
    armature[REST_PROPERTY] = json.dumps(rest)


def install_limits(armature, config):
    """Retain editable native local limits on the master rig."""
    for name, ranges in config["limits"].items():
        bone = armature.pose.bones[name]
        limit = bone.constraints.get(LIMIT_NAME) or bone.constraints.new("LIMIT_ROTATION")
        limit.name = LIMIT_NAME
        limit.owner_space = "LOCAL"
        limit.euler_order = "XYZ"
        limit.use_transform_limit = True
        for axis, (lower, upper) in zip("xyz", ranges, strict=True):
            setattr(limit, f"use_limit_{axis}", True)
            setattr(limit, f"min_{axis}", radians(lower))
            setattr(limit, f"max_{axis}", radians(upper))
        bone.lock_location = (True,) * 3
        bone.lock_scale = (True,) * 3
    wrist = armature.pose.bones[config["mapping"]["wrist"]]
    wrist.lock_location = (True,) * 3
    wrist.lock_rotation = (True,) * 3
    wrist.lock_rotation_w = True
    wrist.lock_scale = (True,) * 3


class HandController:
    def __init__(self, armature):
        if armature.type != "ARMATURE" or CONFIG_PROPERTY not in armature:
            raise ValueError("Select an armature prepared for the reference hand controller")
        self.armature = armature
        config = json.loads(armature[CONFIG_PROPERTY])
        self.mapping = config["mapping"]
        self.trajectories = config["trajectories"]
        self.limits = config["limits"]
        self.rest = json.loads(armature[REST_PROPERTY])
        self.digits = tuple(self.mapping["digits"])
        self._validate_configuration()

    def _validate_configuration(self):
        for digit, names in self.mapping["digits"].items():
            knots = self.trajectories[digit]
            percentages = [k[0] for k in knots]
            if percentages[0] != 0 or percentages[-1] != 100 or any(
                a >= b for a, b in zip(percentages, percentages[1:])
            ):
                raise ValueError(f"{digit}: trajectory knots must increase from 0 to 100")
            for _, angles in knots:
                for name, angles_xyz in zip(names, angles, strict=True):
                    if any(
                        not isfinite(angle) or not lower <= angle <= upper
                        for angle, (lower, upper) in zip(angles_xyz, self.limits[name], strict=True)
                    ):
                        raise ValueError(f"{name}: a trajectory knot exceeds its limits")

    def _percentage(self, value):
        if isinstance(value, bool) or not isinstance(value, Real) or not isfinite(value):
            raise ValueError("Opening must be a finite number in [0, 100]")
        if not 0 <= value <= 100:
            raise ValueError("Opening must be a finite number in [0, 100]")
        return float(value)

    def joint_angles(self, digit, percent):
        percent = self._percentage(percent)
        knots = self.trajectories[digit]
        right = bisect_right([entry[0] for entry in knots], percent)
        p0, a0 = knots[right - 1]
        if p0 == percent:
            return tuple(tuple(xyz) for xyz in a0)
        p1, a1 = knots[right]
        fraction = (percent - p0) / (p1 - p0)
        return tuple(
            tuple(start + fraction * (end - start) for start, end in zip(xyz0, xyz1, strict=True))
            for xyz0, xyz1 in zip(a0, a1, strict=True)
        )

    def _apply_digit(self, digit, angles):
        for name, xyz in zip(self.mapping["digits"][digit], angles, strict=True):
            location, orientation, scale = self.rest[name]
            bone = self.armature.pose.bones[name]
            bone.rotation_mode = "QUATERNION"
            bone.location = location
            bone.scale = scale
            bone.rotation_quaternion = Quaternion(orientation) @ Euler(
                tuple(radians(angle) for angle in xyz), "XYZ"
            ).to_quaternion()

    def set_opening(self, percent):
        self.set_finger_openings(dict.fromkeys(self.digits, percent))

    def set_finger_opening(self, name, percent):
        self.set_finger_openings({name: percent})

    def set_thumb_opening(self, percent):
        self.set_finger_opening("thumb", percent)

    def set_finger_openings(self, values):
        if not isinstance(values, Mapping):
            raise TypeError("Expected a mapping of finger names to opening percentages")
        for name in values:
            if name not in self.digits:
                raise ValueError(f"Unknown digit: {name!r}")
        angles = {name: self.joint_angles(name, percent) for name, percent in values.items()}
        for name, joint_angles in angles.items():
            self._apply_digit(name, joint_angles)

    def reset_rest_pose(self):
        for name, (location, orientation, scale) in self.rest.items():
            bone = self.armature.pose.bones[name]
            bone.rotation_mode = "QUATERNION"
            bone.location = location
            bone.rotation_quaternion = orientation
            bone.scale = scale
