"""Detect intersections between non-transition regions of the skin."""

from itertools import combinations

import numpy as np
from mathutils.bvhtree import BVHTree

from rig_geometry import label_triangles


class SurfaceChecks:
    def __init__(self, mesh, mapping):
        self.patches = {}
        for part, triangles in label_triangles(mesh, mapping).items():
            if triangles:
                vertex_ids, triangles_local = np.unique(triangles, return_inverse=True)
                self.patches[part] = vertex_ids, triangles_local.reshape(-1, 3).tolist()

    def tree(self, coords, part):
        indices, faces = self.patches[part]
        return BVHTree.FromPolygons(coords[indices].tolist(), faces, all_triangles=True)

    def crossings(self, coords):
        trees = {part: self.tree(coords, part) for part in self.patches}
        return {
            f"{left}/{right}": len(overlap)
            for left, right in combinations(trees, 2)
            if (overlap := trees[left].overlap(trees[right]))
        }

    def marker_clearance_mm(self, coords, part, marker_indices):
        tree = self.tree(coords, part)
        return min(tree.find_nearest(coords[index])[3] for index in marker_indices) * 1000
