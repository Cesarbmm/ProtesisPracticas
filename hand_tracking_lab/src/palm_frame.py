"""Right-hand anatomical frame from estimated world coordinates."""

import numpy as np


def unit(vector):
    length = np.linalg.norm(vector)
    if not np.isfinite(length) or length < 1e-8:
        raise ValueError("Segmento degenerado")
    return vector / length


def palm_coordinates(points):
    points = np.asarray(points, dtype=float)
    if points.shape != (21, 3) or not np.isfinite(points).all():
        raise ValueError("Se necesitan 21 landmarks world finitos")
    length = np.linalg.norm(points[9] - points[0])
    across = points[5] - points[17]
    y = unit(points[9] - points[0])
    perpendicular = across - np.dot(across, y) * y
    width = np.linalg.norm(perpendicular)
    if not 0.2 < width / length < 3:
        raise ValueError("Marco palmar degenerado")
    x = unit(perpendicular)
    z = unit(np.cross(x, y))
    basis = np.column_stack((x, y, z))
    return (points - points[0]) @ basis / width, basis, float(width)
