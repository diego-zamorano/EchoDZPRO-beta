"""Validated, non-pickable display overlay for a seismic detail tile."""
from types import SimpleNamespace
import numpy as np

from .detail_mesh import clip_detail_mesh
from .geometry import SceneError
from .texture_payload import decode_texture


def build_detail_overlay(source_actor,curtain,tile,request):
    """Build a patch only within source faces and returned native sample bounds."""
    from vtkmodules.util.numpy_support import vtk_to_numpy
    from .curtain_render import build_curtain_actor
    if (not isinstance(curtain,dict) or not isinstance(tile,dict) or not isinstance(request,dict)
            or set(tile)!={'id','entry_id','layer','rows','traces','width','height','scale','saturated','data'}
            or any(tile[k]!=request.get(k) for k in ('id','entry_id','layer'))):
        raise SceneError('Invalid detail tile identity.')
    spec=curtain.get('detail_source')
    if not isinstance(spec,dict):raise SceneError('Detail source is unavailable.')
    for key,size in (('rows','height'),('traces','width')):
        interval=tile[key];requested=request.get(key)
        if (not isinstance(interval,list) or len(interval)!=3 or any(type(v) is not int for v in interval)
                or not isinstance(requested,list) or len(requested)!=2 or
                type(tile[size]) is not int or not 2<=tile[size]<=4096 or
                interval[2]<1 or interval[0]<requested[0] or interval[1]>requested[1]
                or interval[1]!=interval[0]+interval[2]*(tile[size]-1)):
            raise SceneError('Invalid detail tile extent.')
    if tile['scale']!=curtain['texture']['scale']:
        raise SceneError('Detail scale differs from its source layer.')
    first,last=spec['first_trace'],spec['last_trace'];n=spec['n_samples']
    bounds=((tile['traces'][0]-first)/(last-first),tile['rows'][0]/(n-1),
            (tile['traces'][1]-first)/(last-first),tile['rows'][1]/(n-1))
    if not (0<=bounds[0]<bounds[2]<=1 and 0<=bounds[1]<bounds[3]<=1):
        raise SceneError('Detail tile lies outside the source curtain.')
    if source_actor.GetUserMatrix() is not None or source_actor.GetUserTransform() is not None:
        raise SceneError('Detail overlay does not support a custom transform.')
    mapper=source_actor.GetMapper();mesh=mapper.GetInput() if mapper else None
    if mesh is None or mesh.GetPoints() is None or mesh.GetPointData().GetTCoords() is None:
        raise SceneError('Textured source geometry is unavailable.')
    vertices=vtk_to_numpy(mesh.GetPoints().GetData())
    uv=vtk_to_numpy(mesh.GetPointData().GetTCoords())
    raw=vtk_to_numpy(mesh.GetPolys().GetData())
    if len(raw)%4 or np.any(raw.reshape(-1,4)[:,0]!=3):raise SceneError('Detail needs triangular faces.')
    points,faces,coords=clip_detail_mesh(vertices,raw.reshape(-1,4)[:,1:],uv,bounds)
    if not len(faces):raise SceneError('No visible source faces in this detail tile.')
    texture={'width':tile['width'],'height':tile['height'],'scale':tile['scale'],
             'saturated':tile['saturated'],'data':tile['data'],'uv':coords.tolist()}
    decode_texture(texture,len(points))
    value=dict(curtain);value.update(vertices=points,faces=faces,amplitudes=np.zeros(len(points)),texture=texture)
    value.pop('trace_indices',None)
    overlay=build_curtain_actor(SimpleNamespace(**value),clip=curtain['clip'],palette='seismic')
    overlay.SetPosition(*source_actor.GetPosition());overlay.SetOrientation(*source_actor.GetOrientation())
    overlay.SetOrigin(*source_actor.GetOrigin());overlay.SetScale(*source_actor.GetScale())
    overlay.GetProperty().SetOpacity(source_actor.GetProperty().GetOpacity())
    overlay.PickableOff();overlay.UseBoundsOff()
    mapper=overlay.GetMapper()
    mapper.SetResolveCoincidentTopologyToPolygonOffset()
    mapper.SetRelativeCoincidentTopologyPolygonOffsetParameters(-1.,-1.)
    return overlay
