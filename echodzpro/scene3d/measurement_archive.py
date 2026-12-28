"""Create read-only interchange geometry for a completed 3D measurement."""
import math

from .geometry import SceneError


def measurement_layers(measurement, exaggeration, vertical_origin_m=0., *, index=None):
    """Use metric endpoints and a separate display transform, not baked VE."""
    from vtkmodules.vtkCommonCore import vtkPoints
    from vtkmodules.vtkCommonDataModel import vtkCellArray, vtkPolyData

    if isinstance(exaggeration,bool) or not isinstance(exaggeration,(float,int)) or not math.isfinite(exaggeration) or exaggeration<=0:
        raise SceneError('Invalid measurement display scale.')
    if isinstance(vertical_origin_m,bool) or not isinstance(vertical_origin_m,(float,int)) or not math.isfinite(vertical_origin_m):
        raise SceneError('Invalid measurement display origin.')
    if vertical_origin_m!=0:
        raise SceneError('Scene export currently requires a zero display origin for measurements.')
    a,b=measurement.start_m,measurement.end_m
    if len(a)!=3 or len(b)!=3 or not all(math.isfinite(x) for x in (*a,*b)):
        raise SceneError('Invalid measurement endpoints.')
    if not all(math.isfinite(x) for x in (measurement.distance_m,measurement.horizontal_m,measurement.vertical_m)):
        raise SceneError('Invalid measurement values.')
    text=f'{measurement.distance_m:.2f} m | horizontal {measurement.horizontal_m:.2f} m | dZ {measurement.vertical_m:.2f} m'
    if len(text)>128:
        text=f'{measurement.distance_m:.6g} m | horizontal {measurement.horizontal_m:.6g} m | dZ {measurement.vertical_m:.6g} m'
    provenance='Two selected display points in scene coordinates; '+measurement.provenance
    transform=[[1.,0.,0.,0.],[0.,1.,0.,0.],
               [0.,0.,float(exaggeration),float(vertical_origin_m)*(1.-float(exaggeration))],[0.,0.,0.,1.]]
    def part(points,cell_kind):
        pts=vtkPoints();pts.SetDataTypeToDouble()
        for p in points:pts.InsertNextPoint(*p)
        cells=vtkCellArray();cells.InsertNextCell(len(points))
        for i in range(len(points)):cells.InsertCellPoint(i)
        data=vtkPolyData();data.SetPoints(pts)
        if cell_kind=='line':data.SetLines(cells)
        else:data.SetVerts(cells)
        return data
    common={'group':'Measurements','vertical_reference':measurement.vertical_reference,
            'provenance':provenance,'visible':True,'opacity':1.,'color':[.1,1.,.25],
            'point_size':3.,'line_width':3.,'visual_matrix':transform,'parent_visual_matrix':None,
            'scalar_visibility':False,'scalar_range':[0.,1.],'color_mode':0,'scalar_mode':0,
            'scalar_array':None,'use_lookup_table_range':False,'lookup_table_range':None,'lookup_table':[]}
    middle=tuple(x/2+y/2 for x,y in zip(a,b))
    prefix='Measurement' if index is None else f'Measurement {index}'
    return [dict(common,data=part([a,b],'line'),name=prefix+' — '+text,part=0,annotation_label=None),
            dict(common,data=part([middle],'point'),name=prefix+' label',part=1,annotation_label=text)]
