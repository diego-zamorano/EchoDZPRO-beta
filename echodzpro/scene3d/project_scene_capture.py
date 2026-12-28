"""Cancelable child-side 3D project capture into a private parent directory."""
import json,re
from pathlib import Path
from PySide6.QtCore import QThread
from echodzpro.readers.io import CancellationToken,Cancelled
from .project_scene import capture_scene,attach_terrain
from .project_terrain import capture as capture_terrain,write as write_terrain


def _reply(socket,prefix,body):
    try:
        packet=prefix+json.dumps(body,separators=(',',':'),allow_nan=False).encode('utf-8')+b'\n'
        socket.write(packet);socket.flush()
    except RuntimeError:pass


def request_capture(window,payload,socket,value):
    if isinstance(value,str):request=value;directory=None
    elif isinstance(value,dict) and set(value)=={'id','directory'}:request=value['id'];directory=value['directory']
    else:return
    if not isinstance(request,str) or not re.fullmatch('[a-f0-9]{32}',request):return
    def error(exc):_reply(socket,b'PROJECT_SCENE_ERROR:',{'id':request,'error':str(exc)[:500]})
    if getattr(window,'_project_scene_capture_job',None) is not None:
        error('Another 3D scene capture is already running.');return
    try:
        root=None
        if directory is not None:
            if not isinstance(directory,str) or len(directory)>32768:raise ValueError('Invalid scene staging directory.')
            root=Path(directory)
            if not root.is_absolute() or root.is_symlink() or not root.is_dir() or not root.name.startswith('.echo-scene-'+request+'-'):
                raise ValueError('Invalid private scene staging directory.')
        state=capture_scene(window,payload)
        terrain=capture_terrain(window) if root is not None and getattr(window,'_terrain_data',None) is not None else None
        if terrain is None:
            _reply(socket,b'PROJECT_SCENE:',{'id':request,'state':state});return
    except (ValueError,TypeError,KeyError,RuntimeError,MemoryError,OSError) as exc:error(exc);return
    class Writer(QThread):
        def __init__(self):super().__init__(window);self.token=CancellationToken();self.result=None;self.error=None
        def run(self):
            try:self.result=write_terrain(terrain,root/'terrain.npz',check=self.token.check)
            except Exception as exc:self.error=exc
    job=Writer();job.request=request;window._project_scene_capture_job=job;window.setEnabled(False)
    def done():
        if getattr(window,'_project_scene_capture_job',None) is job:window._project_scene_capture_job=None
        window.setEnabled(True)
        try:
            if job.error is not None:error('Cancelled.' if isinstance(job.error,Cancelled) else job.error)
            else:_reply(socket,b'PROJECT_SCENE:',{'id':request,'state':attach_terrain(state,job.result)})
        except (ValueError,TypeError,RuntimeError,MemoryError) as exc:error(exc)
        job.deleteLater()
    job.finished.connect(done);job.start()


def cancel_capture(window,request):
    job=getattr(window,'_project_scene_capture_job',None)
    if job is not None and job.request==request:job.token.cancel()
