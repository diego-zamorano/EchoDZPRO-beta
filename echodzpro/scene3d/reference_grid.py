"""Decorative horizontal grid on the scene's *relative* Z=0 plane.

This grid is neither a DEM nor a water level. It is not a vertical datum,
an acquisition or a measurable scene layer. The host must hide it whenever
the visible scene is not in the relative zero-time/navigation frame.
"""
from dataclasses import dataclass
import math
import numpy as np

from .geometry import SceneError


@dataclass(frozen=True, slots=True)
class RelativeGrid:
    vertices: np.ndarray
    segments: np.ndarray
    spacing_m: float


def relative_zero_grid(tracks, *, max_points=500_000, max_lines=60):
    """Create bounded grid geometry in local XY metres around track samples.

    The source tracks must already be in the scene's documented local metric
    frame. Only finite existing points are used to find extents; gaps do not
    acquire position data. ``None`` means there is no usable 2D extent.
    """
    if type(max_lines) is not int or not 4 <= max_lines <= 200:
        raise SceneError('Invalid reference-grid line budget.')
    if type(max_points) is not int or not 1 <= max_points <= 1_000_000:
        raise SceneError('Invalid reference-grid input budget.')
    total=0; bounds=[]
    for track in tracks:
        if not isinstance(track,dict) or 'points' not in track:
            raise SceneError('Invalid reference-grid track.')
        try:
            total+=len(track['points'])
            if total>max_points:raise SceneError('Reference-grid input budget exceeded.')
            points=np.asarray(track['points'],dtype=np.float64)
        except (TypeError,ValueError,OverflowError) as exc:
            if isinstance(exc,SceneError):raise
            raise SceneError('Invalid reference-grid coordinates.') from exc
        if points.size==0 and points.ndim==1:continue
        if points.ndim!=2 or points.shape[1]!=3:
            raise SceneError('Invalid reference-grid coordinates.')
        valid=np.isfinite(points[:,:2]).all(axis=1)
        if np.any(valid):
            xy=points[valid,:2]
            if np.any(np.abs(xy)>1e12):
                raise SceneError('Reference-grid coordinates exceed numeric range.')
            bounds.append((float(np.min(xy[:,0])),float(np.max(xy[:,0])),
                           float(np.min(xy[:,1])),float(np.max(xy[:,1]))))
    if not bounds:return None
    xmin=min(row[0] for row in bounds);xmax=max(row[1] for row in bounds)
    ymin=min(row[2] for row in bounds);ymax=max(row[3] for row in bounds)
    extent=max(xmax-xmin,ymax-ymin)
    if not math.isfinite(extent) or extent<=1e-9:return None
    # Roughly ten cells across the wider dimension, capped independently of
    # input density so large scenes do not create expensive geometry.
    raw=extent/10.;power=10.**math.floor(math.log10(raw))
    spacing=next(factor*power for factor in (1.,2.,5.,10.) if factor*power>=raw)
    # Include a small margin, then align to complete metric grid cells.
    pad=extent*.03
    x0=math.floor((xmin-pad)/spacing)*spacing;x1=math.ceil((xmax+pad)/spacing)*spacing
    y0=math.floor((ymin-pad)/spacing)*spacing;y1=math.ceil((ymax+pad)/spacing)*spacing
    nx=int(round((x1-x0)/spacing))+1;ny=int(round((y1-y0)/spacing))+1
    if nx+ny>max_lines:
        raise SceneError('Reference grid exceeds its line budget.')
    vertices=[]
    for i in range(nx):
        x=x0+i*spacing;vertices.extend(((x,y0,0.),(x,y1,0.)))
    for i in range(ny):
        y=y0+i*spacing;vertices.extend(((x0,y,0.),(x1,y,0.)))
    vertices=np.asarray(vertices,dtype=np.float64)
    if not np.isfinite(vertices).all():raise SceneError('Reference grid exceeds numeric range.')
    segments=np.arange(len(vertices),dtype=np.int64).reshape(-1,2)
    vertices.setflags(write=False);segments.setflags(write=False)
    return RelativeGrid(vertices,segments,spacing)


def reference_grid_actor(grid, *, dark=False):
    """Create a non-pickable actor excluded from camera fitting and export."""
    if not isinstance(grid,RelativeGrid):raise SceneError('A relative grid is required.')
    from vtkmodules.vtkCommonCore import vtkPoints
    from vtkmodules.vtkCommonDataModel import vtkCellArray,vtkPolyData
    from vtkmodules.vtkRenderingCore import vtkActor,vtkPolyDataMapper
    points=vtkPoints()
    for point in grid.vertices:points.InsertNextPoint(*map(float,point))
    lines=vtkCellArray()
    for first,last in grid.segments:
        lines.InsertNextCell(2);lines.InsertCellPoint(int(first));lines.InsertCellPoint(int(last))
    data=vtkPolyData();data.SetPoints(points);data.SetLines(lines)
    mapper=vtkPolyDataMapper();mapper.SetInputData(data)
    actor=vtkActor();actor.SetMapper(mapper);actor.PickableOff();actor.UseBoundsOff()
    style_reference_grid(actor,dark=dark)
    return actor


def style_reference_grid(actor, *, dark=False):
    """Use a subdued theme-aware colour without changing scene geometry."""
    if type(dark) is not bool:raise SceneError('Theme must be boolean.')
    prop=actor.GetProperty();prop.SetColor(*((.65,.76,.82) if dark else (.25,.36,.42)))
    prop.SetOpacity(.25);prop.SetLineWidth(1.)
