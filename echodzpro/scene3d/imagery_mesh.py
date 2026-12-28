"""Bounded refinement of a terrain mesh for visual imagery sampling."""
from dataclasses import dataclass
import numpy as np
from .geometry import SceneError


@dataclass(frozen=True, slots=True)
class ImageryMesh:
    vertices: np.ndarray
    faces: np.ndarray
    refinement_levels: int


def refine_imagery_mesh(terrain, *, levels=2, max_vertices=500_000,
                        max_work_bytes=128 * 1024**2, check=None):
    """Subdivide existing triangles linearly, within conservative budgets.

    New vertices lie on existing triangle edges: this adds imagery samples,
    not elevation information, and never creates faces across DEM holes. Shared
    edges share midpoints. When a further level would exceed the budget the
    previous level is returned. No source array is modified. Each numpy unique
    operation is bounded but cannot be interrupted until it completes.
    """
    if (type(levels) is not int or not 0 <= levels <= 2 or
            type(max_vertices) is not int or max_vertices < 4 or
            type(max_work_bytes) is not int or max_work_bytes < 4096):
        raise SceneError('Invalid imagery mesh refinement budget.')
    vertices = np.asarray(terrain.vertices, dtype=np.float64)
    faces = np.asarray(terrain.faces)
    if (vertices.ndim != 2 or vertices.shape[1] != 3 or faces.ndim != 2 or
            faces.shape[1] != 3 or faces.dtype.kind not in 'iu' or
            (faces.size and (faces.min() < 0 or faces.max() >= len(vertices))) or
            (faces.size and not np.isfinite(vertices[faces]).all())):
        raise SceneError('Invalid terrain mesh for imagery refinement.')
    check = check or (lambda: None)
    done = 0
    for _ in range(levels):
        check()
        n, m = len(vertices), len(faces)
        # Each triangle contributes at most three new unique edge midpoints.
        # Bound both temporary arrays and the later VTK renderer allocations.
        upper_n, upper_m = n + 3 * m, 4 * m
        if not m or upper_n > max_vertices or upper_n * 200 + upper_m * 160 > max_work_bytes:
            break
        edges = np.concatenate((faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]))
        edges.sort(axis=1)
        unique, inverse = np.unique(edges, axis=0, return_inverse=True)
        mid = (vertices[unique[:, 0]] + vertices[unique[:, 1]]) * .5
        midpoint_indices = inverse.reshape(3, m) + n
        ab, bc, ca = midpoint_indices
        a, b, c = faces.T
        vertices = np.concatenate((vertices, mid))
        faces = np.concatenate((np.column_stack((a, ab, ca)),
                                np.column_stack((ab, b, bc)),
                                np.column_stack((ca, bc, c)),
                                np.column_stack((ab, bc, ca))))
        done += 1
    check()
    if done:
        vertices.setflags(write=False)
        faces.setflags(write=False)
    return ImageryMesh(vertices, faces, done)
