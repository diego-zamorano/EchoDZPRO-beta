"""Render validated horizon line segments without bridging data gaps."""
import re
import numpy as np
from vtkmodules.vtkCommonCore import vtkPoints, vtkTypeInt64Array
from vtkmodules.vtkCommonDataModel import vtkCellArray, vtkPolyData
from vtkmodules.vtkRenderingCore import vtkActor, vtkPolyDataMapper
from .geometry import SceneError


def build_horizon_actor(payload, *, max_vertices=50000):
    if not isinstance(payload,dict): raise SceneError('Invalid horizon payload.')
    points=np.asarray(payload.get('vertices'),dtype=float)
    segments=payload.get('segments'); color=payload.get('color')
    if (points.ndim!=2 or points.shape[1]!=3 or not 0<len(points)<=max_vertices
            or not np.isfinite(points).all() or not isinstance(segments,list)
            or not isinstance(color,str) or not re.fullmatch(r'#[0-9a-fA-F]{6}',color)
            or not isinstance(payload.get('vertical_reference'),str) or not payload['vertical_reference'].strip()):
        raise SceneError('Invalid horizon geometry, reference or color.')
    # Preserve the metric navigation coordinates used to verify a picked
    # interval against its original trace indices.
    vtkpoints=vtkPoints();vtkpoints.SetDataTypeToDouble()
    for point in points: vtkpoints.InsertNextPoint(*point)
    lines=vtkCellArray(); singletons=vtkCellArray(); previous=0
    for pair in segments:
        if (not isinstance(pair,list) or len(pair)!=2 or any(type(x) is not int for x in pair)
                or not previous<=pair[0]<pair[1]<=len(points)):
            raise SceneError('Invalid horizon segment.')
        start,end=pair; cells=singletons if end-start==1 else lines
        cells.InsertNextCell(end-start)
        for index in range(start,end): cells.InsertCellPoint(index)
        previous=end
    data=vtkPolyData(); data.SetPoints(vtkpoints); data.SetLines(lines); data.SetVerts(singletons)
    if 'positions' in payload:
        positions=np.asarray(payload['positions'])
        if positions.shape!=(len(points),) or positions.dtype.kind not in 'iu' or np.any(positions<0):
            raise SceneError('Invalid horizon source trace indices.')
        indices=vtkTypeInt64Array();indices.SetName('Source trace index')
        for value in positions:indices.InsertNextValue(int(value))
        data.GetPointData().AddArray(indices)
    mapper=vtkPolyDataMapper(); mapper.SetInputData(data)
    actor=vtkActor(); actor.SetMapper(mapper)
    actor.GetProperty().SetColor(*(int(color[i:i+2],16)/255. for i in (1,3,5)))
    actor.GetProperty().SetLineWidth(3); actor.GetProperty().SetPointSize(5)
    return actor
