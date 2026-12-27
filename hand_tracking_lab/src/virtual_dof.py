"""Virtual motor order confirmed by the project operator."""

DIGITS = ("thumb", "index", "middle", "ring", "pinky")
MOTORS = ("M1", "M2", "M3", "M4")
MOTOR_DIGITS = {"M1": ("pinky", "ring"), "M2": ("index",), "M3": ("thumb",), "M4": ("middle",)}


def project(openings, ring_weight=0.5):
    if not 0 <= ring_weight <= 1:
        raise ValueError("ring_weight fuera de [0, 1]")
    if openings is None or any(openings.get(digit) is None for digit in DIGITS):
        return None, None
    ring, pinky = openings["ring"], openings["pinky"]
    paired = ring_weight * ring + (1 - ring_weight) * pinky
    return [paired, openings["index"], openings["thumb"], openings["middle"]], abs(ring - pinky)
