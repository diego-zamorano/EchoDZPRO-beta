"""Build VTK terrain actors while preserving DEM holes and vertex masks."""
from dataclasses import dataclass
from numbers import Integral

import numpy as np
from vtkmodules.util.numpy_support import numpy_to_vtk, numpy_to_vtkIdTypeArray
from vtkmodules.vtkCommonCore import vtkPoints
from vtkmodules.vtkCommonDataModel import vtkCellArray, vtkPolyData
from vtkmodules.vtkRenderingCore import vtkActor, vtkPolyDataMapper

from .geometry import SceneError


@dataclass(frozen=True, slots=True)
class TerrainActors:
    textured: object | None
    neutral: object | None
    textured_faces: int
    neutral_faces: int
    refinement_levels: int = 0


def build_terrain_actors(terrain, rgba=None, *, max_work_bytes=256 * 1024**2,
                         neutral_color=(0.48, 0.48, 0.48), check=None,texture_faces=None):
    """Create actors; faces with any non-opaque imagery vertex are neutral.

    Colours are interpolated only over triangles whose three imagery samples
    are fully opaque and whose optional coverage mask permits them. Without that
    mask, vertex sampling cannot detect an interior imagery hole. Coverage may
    itself be conservative and approximate after CRS reprojection. DEM holes
    remain absent: only validated input triangles are emitted. No actor implies
    an empty category. VTK deep copies arrays;
    the caller should retain these actors and is responsible for renderer RAM.
    """
    if not isinstance(max_work_bytes, Integral) or isinstance(max_work_bytes, bool) or max_work_bytes < 4096:
        raise SceneError('Invalid terrain rendering memory budget.')
    check = check or (lambda: None)
    check()
    vertices = np.asarray(terrain.vertices)
    faces = np.asarray(terrain.faces)
    if vertices.ndim != 2 or vertices.shape[1] != 3 or faces.ndim != 2 or faces.shape[1] != 3:
        raise SceneError('Invalid terrain mesh dimensions.')
    if not np.issubdtype(faces.dtype, np.integer):
        raise SceneError('Terrain face indices must be integers.')
    n, m = len(vertices), len(faces)
    if n * 200 + m * 160 > max_work_bytes:
        raise SceneError('Terrain rendering exceeds the working-memory budget.')
    if m and (np.min(faces) < 0 or np.max(faces) >= n):
        raise SceneError('Terrain face indices are out of bounds.')
    if m and not np.isfinite(vertices[faces]).all():
        raise SceneError('Terrain faces cannot reference missing elevation vertices.')
    colors = None
    if rgba is not None:
        colors = np.asarray(rgba)
        if colors.shape != (n, 4) or colors.dtype != np.uint8:
            raise SceneError('Imagery must provide one uint8 RGBA value per terrain vertex.')
    if len(neutral_color) != 3 or any(not np.isfinite(v) or v < 0 or v > 1 for v in neutral_color):
        raise SceneError('Neutral colour must contain three values between 0 and 1.')
    # Invalid unused placeholders are changed only in the copied VTK array.
    safe_vertices = np.asarray(vertices, dtype=np.float64).copy()
    safe_vertices[~np.isfinite(safe_vertices)] = 0
    points = vtkPoints()
    points.SetData(numpy_to_vtk(safe_vertices, deep=True))
    opaque = np.zeros(m, dtype=bool) if colors is None else np.all(colors[faces, 3] == 255, axis=1)
    if texture_faces is not None:
        allowed=np.asarray(texture_faces)
        if allowed.shape!=(m,) or allowed.dtype!=np.bool_:
            raise SceneError('Imagery coverage must provide one boolean per terrain face.')
        opaque &= allowed
    vtk_colors = None if colors is None else numpy_to_vtk(colors, deep=True, array_type=3)
    if vtk_colors is not None:
        vtk_colors.SetNumberOfComponents(4)
        vtk_colors.SetName('ImageryRGBA')

    def make_actor(selected, use_texture):
        if not len(selected):
            return None
        cells = np.empty((len(selected), 4), dtype=np.int64)
        cells[:, 0] = 3
        cells[:, 1:] = selected
        vtk_cells = vtkCellArray()
        vtk_cells.SetCells(len(cells), numpy_to_vtkIdTypeArray(cells.ravel(), deep=True))
        mesh = vtkPolyData()
        mesh.SetPoints(points)
        mesh.SetPolys(vtk_cells)
        mapper = vtkPolyDataMapper()
        mapper.SetInputData(mesh)
        if use_texture:
            mesh.GetPointData().SetScalars(vtk_colors)
            mapper.SetColorModeToDirectScalars()
            mapper.ScalarVisibilityOn()
        else:
            mapper.ScalarVisibilityOff()
        actor = vtkActor()
        actor.SetMapper(mapper)
        actor.GetProperty().SetColor(*neutral_color)
        return actor
    check()
    textured = make_actor(faces[opaque], True)
    neutral = make_actor(faces[~opaque], False)
    check()
    return TerrainActors(textured, neutral, int(opaque.sum()), int((~opaque).sum()),
                         int(getattr(terrain, 'refinement_levels', 0)))
