"""Raw descriptors in a palm-width-normalized anatomical frame."""

import numpy as np

from .palm_frame import palm_coordinates, unit
from .virtual_dof import DIGITS

CHAINS = dict(zip(DIGITS, ((1, 2, 3, 4), (5, 6, 7, 8), (9, 10, 11, 12), (13, 14, 15, 16), (17, 18, 19, 20))))
CONNECTIONS = [(0, 1), (0, 5), (5, 9), (9, 13), (13, 17), (0, 17)] + [
    (a, b) for chain in CHAINS.values() for a, b in zip(chain, chain[1:])
]

CANDIDATES = {
    digit: ({"opposition_span": .075, "span": .07, "flexion_rad": .15} if digit == "thumb"
            else {"flexion_rad": .20, "span": .12, "elevation_rad": .20})
    for digit in DIGITS
}


def angle(a, b):
    return float(np.arccos(np.clip(np.dot(unit(a), unit(b)), -1, 1)))


def describe(world):
    points, _, scale = palm_coordinates(world)
    descriptors = {}
    for digit, chain in CHAINS.items():
        joints = points[list(chain)]
        a, b, c = np.diff(joints, axis=0)
        delta = joints[-1] - joints[0]
        pip, dip = angle(a, b), angle(b, c)
        direction = unit(delta)
        data = {
            "span": float(np.linalg.norm(delta)),
            "proximal_rad": pip, "distal_rad": dip,
            "flexion_rad": pip + dip,
            "elevation_rad": float(np.arctan2(direction[2], np.linalg.norm(direction[:2]))),
            "azimuth_rad": float(np.arctan2(direction[0], direction[1])),
        }
        if digit == "thumb":
            data["opposition_span"] = float(np.linalg.norm(points[4] - points[17]))
            data["abduction_rad"] = float(np.arctan2(delta[0], delta[1]))
            data["tip_normal"] = float(points[4, 2])
        else:
            data["mcp_proxy_rad"] = angle(a, joints[0] - points[0])
        descriptors[digit] = data
    return descriptors, scale
