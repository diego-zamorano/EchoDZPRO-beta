"""Isolated transactional batch of numeric picking-clipping snapshots.

No project, actor, filesystem or UI changes occur here. Callers must extract
VTK data on its owning thread and only commit results after this function
successfully returns all of them.
"""
from dataclasses import dataclass
from types import MappingProxyType
import numpy as np
from .geometry import SceneError
from .picking_subdivision_prototype import subdivide_below_picking


def _immutable_array(value, dtype=None):
    """Make an independent array backed by immutable bytes, not caller data."""
    array=np.asarray(value,dtype=dtype)
    if array.dtype.kind not in 'iuf':raise SceneError('Snapshot arrays must be numeric.')
    copy=np.ascontiguousarray(array)
    return np.frombuffer(copy.tobytes(),dtype=copy.dtype).reshape(copy.shape)


@dataclass(frozen=True, slots=True, init=False)
class PickingClipSnapshot:
    """An independent snapshot of a single curtain and its selected picking."""
    key: str
    horizon: str
    vertices: np.ndarray
    faces: np.ndarray
    amplitudes: np.ndarray
    trace_indices: np.ndarray
    picking_z: np.ndarray
    curtain_reference: str
    picking_reference: str
    uv: np.ndarray | None

    def __init__(self, key, horizon, vertices, faces, amplitudes, trace_indices,
                 picking_z, *, curtain_reference, picking_reference, uv=None):
        if not isinstance(key,str) or not key.strip() or not isinstance(horizon,str) or not horizon.strip():
            raise SceneError('Each selection requires an explicit source key and picking identifier.')
        if (not isinstance(curtain_reference,str) or not curtain_reference.strip()
                or not isinstance(picking_reference,str) or curtain_reference!=picking_reference):
            raise SceneError('Matching explicit native vertical references are required.')
        arrays={'vertices':_immutable_array(vertices,np.float64),'faces':_immutable_array(faces),
                'amplitudes':_immutable_array(amplitudes,np.float64),
                'trace_indices':_immutable_array(trace_indices),'picking_z':_immutable_array(picking_z,np.float64),
                'uv':None if uv is None else _immutable_array(uv,np.float64)}
        v,f,a,t,p,u=(arrays[name] for name in ('vertices','faces','amplitudes','trace_indices','picking_z','uv'))
        if (v.ndim!=2 or v.shape[1]!=3 or f.ndim!=2 or f.shape[1]!=3 or not len(f)
                or f.dtype.kind not in 'iu' or a.shape!=(len(v),) or t.shape!=(len(v),)
                or t.dtype.kind not in 'iu' or p.ndim!=1 or len(p)<2 or np.isinf(p).any()
                or np.any(t<0) or np.any(t>=len(p)) or np.any(f<0) or np.any(f>=len(v))
                or (u is not None and u.shape!=(len(v),2))):
            raise SceneError('Invalid picking clip snapshot arrays.')
        used=np.unique(f.ravel())
        if (not np.isfinite(v[used]).all() or not np.isfinite(a[used]).all()
                or (u is not None and not np.isfinite(u[used]).all())):
            raise SceneError('Snapshot faces require finite geometry and properties.')
        # A sparse isolated point cannot define any trace interval. Only
        # adjacent picks within at least one existing face can drive a clip.
        adj=np.isfinite(p[:-1]) & np.isfinite(p[1:])
        prefix=np.r_[0,np.cumsum(adj,dtype=np.int64)]
        tf=t[f].astype(np.int64);low=tf.min(axis=1);high=tf.max(axis=1)
        if np.any(low==high) or not np.any(prefix[high]-prefix[low]>0):
            raise SceneError('A valid picking needs adjacent traces in a nondegenerate curtain face.')
        object.__setattr__(self,'key',key);object.__setattr__(self,'horizon',horizon)
        object.__setattr__(self,'curtain_reference',curtain_reference)
        object.__setattr__(self,'picking_reference',picking_reference)
        for name,value in arrays.items():object.__setattr__(self,name,value)

    @property
    def bytes(self):
        return sum(value.nbytes for value in (self.vertices,self.faces,self.amplitudes,
                   self.trace_indices,self.picking_z,self.uv) if value is not None)


@dataclass(frozen=True, slots=True)
class PickingClipOutcome:
    key: str
    horizon: str
    result: object


def clip_picking_batch(snapshots, *, max_batch_bytes=512*1024**2,
                       max_job_bytes=256*1024**2, max_selections=128,
                       check=None):
    """Validate the whole request, then return all results or raise.

    No partial list escapes on failure/cancellation. The caller must implement
    a separate atomic UI commit and a source-revision check; this function
    cannot undo an already-mutated scene. Limits account for stored snapshots
    and outputs, plus a conservative per-job workspace reservation.
    """
    check=check or (lambda:None);check()
    if (type(max_batch_bytes) is not int or type(max_job_bytes) is not int
            or type(max_selections) is not int or max_batch_bytes<8192
            or max_job_bytes<4096 or max_selections<1):
        raise SceneError('Invalid batch resource budget.')
    if not isinstance(snapshots,(list,tuple)) or len(snapshots)>max_selections:
        raise SceneError('Picking clip batch must be a bounded sequence.')
    requests=tuple(snapshots)
    if not requests or len(requests)>max_selections or any(not isinstance(s,PickingClipSnapshot) for s in requests):
        raise SceneError('Invalid picking clip batch selections.')
    if len({s.key for s in requests})!=len(requests):
        raise SceneError('Each curtain may be selected only once per batch.')
    stored=sum(s.bytes for s in requests)
    if stored+4096>max_batch_bytes:raise SceneError('Picking clip snapshots exceed batch budget.')
    results=[]
    for snapshot in requests:
        check()
        budget=min(max_job_bytes,max_batch_bytes-stored)
        if budget<4096:raise SceneError('Picking clip batch exceeds remaining workspace budget.')
        value=subdivide_below_picking(snapshot.vertices,snapshot.faces,snapshot.amplitudes,
            snapshot.trace_indices,snapshot.picking_z,curtain_reference=snapshot.curtain_reference,
            picking_reference=snapshot.picking_reference,uv=snapshot.uv,max_work_bytes=budget,check=check)
        check()
        arrays=(value.vertices,value.faces,value.amplitudes,value.trace_coordinate,value.uv)
        result_bytes=sum(a.nbytes for a in arrays if a is not None)
        if stored+result_bytes>max_batch_bytes:raise SceneError('Picking clip outputs exceed batch budget.')
        for array in arrays:
            if array is not None:array.setflags(write=False)
        # Copy report before exposing it; numeric arrays are not caller inputs.
        object.__setattr__(value,'report',MappingProxyType(dict(value.report)))
        results.append(PickingClipOutcome(snapshot.key,snapshot.horizon,value));stored+=result_bytes
    check();return tuple(results)
