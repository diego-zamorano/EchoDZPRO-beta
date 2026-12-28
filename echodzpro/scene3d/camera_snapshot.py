"""Validated camera transfer between snapshots sharing one metric frame."""
import math


def validate_camera(value):
    keys={'position','focal_point','view_up','parallel','parallel_scale','view_angle','exaggeration'}
    if not isinstance(value,dict) or set(value)!=keys:
        raise ValueError('Invalid camera snapshot.')
    result={}
    for name in ('position','focal_point','view_up'):
        v=value[name]
        if not isinstance(v,(list,tuple)) or len(v)!=3 or any(type(x) not in (int,float) or not math.isfinite(x) or abs(x)>1e12 for x in v):
            raise ValueError('Invalid camera vector.')
        result[name]=list(map(float,v))
    for name in ('parallel_scale','view_angle','exaggeration'):
        x=value[name]
        if type(x) not in (int,float) or not math.isfinite(x):raise ValueError('Invalid camera scale.')
        result[name]=float(x)
    if (type(value['parallel']) is not bool or not 0<result['parallel_scale']<=1e12 or
        not 0.01<=result['exaggeration']<=100 or not 0<result['view_angle']<180):
        raise ValueError('Invalid camera projection.')
    direction=[a-b for a,b in zip(result['position'],result['focal_point'])]
    up=result['view_up']
    cross=(direction[1]*up[2]-direction[2]*up[1],direction[2]*up[0]-direction[0]*up[2],direction[0]*up[1]-direction[1]*up[0])
    if sum(x*x for x in direction)<1e-20 or sum(x*x for x in up)<1e-20 or sum(x*x for x in cross)<1e-20:
        raise ValueError('Degenerate camera orientation.')
    result['parallel']=value['parallel']
    return result


def same_frame(a,b):
    if not isinstance(a,dict) or not isinstance(b,dict):return False
    keys=('local_crs','origin_lon','origin_lat','local_origin_xy')
    if any(k not in a or k not in b for k in keys):return False
    return bool(a['local_crs']) and all(a[k]==b[k] for k in keys)


def capture(camera,exaggeration):
    return validate_camera({'position':list(camera.GetPosition()),'focal_point':list(camera.GetFocalPoint()),
        'view_up':list(camera.GetViewUp()),'parallel':bool(camera.GetParallelProjection()),
        'parallel_scale':camera.GetParallelScale(),'view_angle':camera.GetViewAngle(),'exaggeration':exaggeration})


def apply(camera,value):
    value=validate_camera(value)
    camera.SetPosition(*value['position']);camera.SetFocalPoint(*value['focal_point'])
    camera.SetViewUp(*value['view_up']);camera.SetParallelProjection(value['parallel'])
    camera.SetParallelScale(value['parallel_scale']);camera.SetViewAngle(value['view_angle'])
