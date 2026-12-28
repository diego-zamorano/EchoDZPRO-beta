"""Debounced, bounded visible-window detail for live seismic curtains."""
import math
import uuid
import numpy as np
from PySide6.QtCore import QObject,QTimer
from vtkmodules.util.numpy_support import vtk_to_numpy

from .detail_overlay import build_detail_overlay
from .geometry import SceneError
from .visible_texture_bounds import visible_texture_bounds

MAX_DETAIL_OVERLAYS=32

def _source_signature(actor):
    """Identity and mutable presentation state that the detail patch copies."""
    mapper=actor.GetMapper();mesh=mapper.GetInput() if mapper else None
    texture=actor.GetTexture()
    if not actor.GetVisibility() or mesh is None or texture is None:
        return None
    matrix=actor.GetMatrix()
    return (mapper,mesh,mesh.GetMTime(),texture,texture.GetMTime(),
            float(actor.GetProperty().GetOpacity()),
            tuple(matrix.GetElement(i,j) for i in range(4) for j in range(4)))


class DetailController(QObject):
    """Request one source tile at a time; stale camera results never commit."""
    def __init__(self,window,widget,renderer,layers,metadata,curtains,send,cancel=None):
        super().__init__(window)
        self.window,self.widget,self.renderer=window,widget,renderer
        self.layers,self.metadata,self.send,self.cancel=layers,metadata,send,cancel
        self.curtains={(c.get('entry_id'),c.get('data_layer')):c for c in curtains if 'detail_source' in c}
        self.generation=0;self.pending=None;self.queue=[];self.overlays=[];self._overlay_sources={};self.closed=False
        self.debounce=QTimer(self);self.debounce.setSingleShot(True);self.debounce.setInterval(180)
        self.debounce.timeout.connect(self._prepare)
        self.timeout=QTimer(self);self.timeout.setSingleShot(True);self.timeout.setInterval(30000)
        self.timeout.timeout.connect(self._timed_out)
        self.camera=renderer.GetActiveCamera()
        self.observer=self.camera.AddObserver('ModifiedEvent',lambda *_:self.invalidate(camera_only=True))

    def invalidate(self,*,camera_only=False):
        if self.closed:return
        self._cancel_pending()
        self.generation+=1;self.pending=None;self.queue.clear();self.timeout.stop()
        # Camera changes alone do not change the source geometry, amplitude or
        # mask. Retain the last verified patch while requesting its replacement;
        # newly exposed areas remain on the conservative base texture. A data,
        # layer, transform or visibility invalidation still drops it immediately.
        if not camera_only:
            for actor in self.overlays:self.renderer.RemoveActor(actor)
            self.overlays.clear();self._overlay_sources.clear()
        else:
            # If geometry or styling changed without an explicit invalidation,
            # never retain a patch copied from the older source state.
            for key,(source,overlay,signature) in tuple(self._overlay_sources.items()):
                try:unchanged=_source_signature(source)==signature
                except (AttributeError,RuntimeError,ValueError):unchanged=False
                if not unchanged:
                    self.renderer.RemoveActor(overlay);self.overlays.remove(overlay)
                    del self._overlay_sources[key]
        self.debounce.start()

    def replace_curtains(self,updates):
        for update in updates:
            entry=update['entry_id']
            self.curtains.pop((entry,'PROCESSED'),None)
            for name in ('curtain','original'):
                curtain=update.get(name)
                if curtain is not None:
                    key=(entry,curtain['data_layer'])
                    if 'detail_source' in curtain:self.curtains[key]=curtain
                    else:self.curtains.pop(key,None)
        self.invalidate()

    def _prepare(self):
        if (self.closed or not self.window.isVisible() or getattr(self.window,'_snapshot_stale',False)
                or getattr(self.window,'_terrain_job',None) is not None or self.send is None):return
        self.queue=[]
        width,height=self.widget.GetRenderWindow().GetSize()
        if width<2 or height<2:return
        projection=self.camera.GetCompositeProjectionTransformMatrix(self.renderer.GetTiledAspectRatio(),-1.,1.)
        projection=np.array([[projection.GetElement(i,j) for j in range(4)] for i in range(4)])
        for row,actor,_ in tuple(self.layers):
            meta=self.metadata.get(id(row),{})
            key=(meta.get('entry_id'),meta.get('data_layer'));curtain=self.curtains.get(key)
            if (curtain is None or meta.get('kind')!='curtain' or meta.get('display_clipped')
                    or not actor.GetVisibility() or actor.GetProperty().GetOpacity()<=0):continue
            try:
                mapper=actor.GetMapper();mesh=mapper.GetInput();coords=mesh.GetPointData().GetTCoords()
                if coords is None or actor.GetTexture() is None:continue
                vertices=vtk_to_numpy(mesh.GetPoints().GetData());uv=vtk_to_numpy(coords)
                raw=vtk_to_numpy(mesh.GetPolys().GetData())
                if len(raw)%4 or np.any(raw.reshape(-1,4)[:,0]!=3):continue
                matrix=actor.GetMatrix();transform=np.array([[matrix.GetElement(i,j) for j in range(4)] for i in range(4)])
                bounds=visible_texture_bounds(vertices,raw.reshape(-1,4)[:,1:],uv,projection@transform)
                if bounds is None:continue
                u0,v0,u1,v1=bounds
                if u1-u0>.8 and v1-v0>.8:continue
                spec=curtain['detail_source'];first,last=spec['first_trace'],spec['last_trace'];samples=spec['n_samples']
                # Include a small margin to avoid a visible edge on the next
                # frame; clamp to the original texture domain.
                du=max((u1-u0)*.05,1./(last-first));dv=max((v1-v0)*.05,1./(samples-1))
                start=max(first,int(math.floor(first+max(0.,u0-du)*(last-first))))
                end=min(last,int(math.ceil(first+min(1.,u1+du)*(last-first))))
                top=max(0,int(math.floor(max(0.,v0-dv)*(samples-1))))
                bottom=min(samples-1,int(math.ceil(min(1.,v1+dv)*(samples-1))))
                if start>=end or top>=bottom:continue
                request={'id':uuid.uuid4().hex,'entry_id':key[0],'layer':key[1],
                         'rows':[top,bottom],'traces':[start,end],
                         'width':min(4096,max(2,int(width))),'height':min(4096,max(2,int(height)))}
                self.queue.append((request,row,actor,mesh,curtain,self.generation))
            except (ValueError,TypeError,AttributeError,RuntimeError,MemoryError,OverflowError):
                continue
        self._next()

    def _next(self):
        while not self.closed and self.pending is None and self.queue:
            job=self.queue.pop(0);request,row,actor,mesh,curtain,generation=job
            if generation!=self.generation:continue
            try:self.send(request)
            except (ValueError,TypeError,RuntimeError):continue
            self.pending=job;self.timeout.start();return

    def _timed_out(self):
        self._cancel_pending();self.pending=None;self._next()

    def _cancel_pending(self):
        if self.pending is not None and self.cancel is not None:
            try:self.cancel(self.pending[0]['id'])
            except (ValueError,TypeError,RuntimeError):pass

    def _install_overlay(self,source,overlay):
        previous=self._overlay_sources.pop(id(source),None)
        if previous is not None:
            _,old,_=previous
            self.renderer.RemoveActor(old);self.overlays.remove(old)
        elif len(self.overlays)>=MAX_DETAIL_OVERLAYS:
            old=self.overlays.pop(0);self.renderer.RemoveActor(old)
            for key,(_,value,_) in tuple(self._overlay_sources.items()):
                if value is old:del self._overlay_sources[key];break
        self.renderer.AddActor(overlay);self.overlays.append(overlay)
        self._overlay_sources[id(source)]=(source,overlay,_source_signature(source))

    def receive(self,kind,value):
        if self.closed or self.pending is None or not isinstance(value,dict):return False
        request,row,actor,mesh,curtain,generation=self.pending
        if value.get('id')!=request['id']:return False
        self.pending=None;self.timeout.stop()
        applied=False
        if (kind=='detail_tile' and generation==self.generation and actor.GetVisibility()
                and actor.GetMapper().GetInput() is mesh and self.window.isVisible()):
            try:
                overlay=build_detail_overlay(actor,curtain,value,request)
                # Each decoded texture is independently bounded; retaining at
                # most MAX_DETAIL_OVERLAYS caps storage across large projects.
                self._install_overlay(actor,overlay)
                self.widget.GetRenderWindow().Render()
                applied=True
            except (SceneError,ValueError,TypeError,AttributeError,RuntimeError,MemoryError,OverflowError):
                pass
        self._next()
        return applied

    def close(self):
        if self.closed:return
        self._cancel_pending();self.closed=True;self.debounce.stop();self.timeout.stop()
        self.camera.RemoveObserver(self.observer)
        for actor in self.overlays:self.renderer.RemoveActor(actor)
        self.overlays.clear();self._overlay_sources.clear();self.queue.clear();self.pending=None
