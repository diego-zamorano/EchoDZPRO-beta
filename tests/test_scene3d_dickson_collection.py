"""Opt-in resource-guarded integration test for the full Dickson collection."""
import hashlib
import os
import shutil
import time
from pathlib import Path
import pytest


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_DICKSON_DIR'),reason='Dickson directory not configured')
def test_dickson_all_unique_recordings_in_3d(qtbot,tmp_path):
    import ctypes
    from ctypes import wintypes
    from echodzpro.readers.io import CancellationToken,Cancelled
    from echodzpro.readers.rsd_project import import_many
    from echodzpro.ui.main import MainWindow
    from echodzpro.scene3d.launch import _payload,_inputs,_sonar_options,_all_side_inputs
    from echodzpro.scene3d.worker import validate_payload,create_window

    class MemoryStatus(ctypes.Structure):
        _fields_=[('dwLength',wintypes.DWORD),('dwMemoryLoad',wintypes.DWORD),
                  ('ullTotalPhys',ctypes.c_ulonglong),('ullAvailPhys',ctypes.c_ulonglong),
                  ('ullTotalPageFile',ctypes.c_ulonglong),('ullAvailPageFile',ctypes.c_ulonglong),
                  ('ullTotalVirtual',ctypes.c_ulonglong),('ullAvailVirtual',ctypes.c_ulonglong),
                  ('ullAvailExtendedVirtual',ctypes.c_ulonglong)]
    class ProcessMemory(ctypes.Structure):
        _fields_=[('cb',wintypes.DWORD),('faults',wintypes.DWORD),('peak',ctypes.c_size_t),
                  ('current',ctypes.c_size_t),('quota_peak',ctypes.c_size_t),('quota',ctypes.c_size_t),
                  ('nonpaged_peak',ctypes.c_size_t),('nonpaged',ctypes.c_size_t),
                  ('pagefile',ctypes.c_size_t),('pagefile_peak',ctypes.c_size_t)]
    def available():
        status=MemoryStatus();status.dwLength=ctypes.sizeof(status)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):raise RuntimeError('Memory query failed')
        return status.ullAvailPhys
    def peak():
        value=ProcessMemory();value.cb=ctypes.sizeof(value)
        current=ctypes.windll.kernel32.GetCurrentProcess;current.restype=wintypes.HANDLE
        get=ctypes.windll.psapi.GetProcessMemoryInfo
        get.argtypes=(wintypes.HANDLE,ctypes.POINTER(ProcessMemory),wintypes.DWORD)
        if not get(current(),ctypes.byref(value),value.cb):raise RuntimeError('Process memory query failed')
        return round(value.peak/1024**2,1)
    assert available()>=3*1024**3 and shutil.disk_usage(tmp_path).free>=8*1024**3
    last=[0.];minimum=[available()];token=CancellationToken()
    def guard():
        now=time.monotonic()
        if now-last[0]<1:return
        last[0]=now;free=available();minimum[0]=min(minimum[0],free)
        if free<2*1024**3 or shutil.disk_usage(tmp_path).free<2*1024**3:
            token.cancel();raise Cancelled('Memory or cache disk reserve reached in test.')
    def progress(stage,done,total):
        guard()
        if done==total:print('STAGE',stage,flush=True)
    paths=sorted(Path(os.environ['ECHODZPRO_TEST_DICKSON_DIR']).glob('*.RSD'))
    assert len(paths)==10
    started=time.monotonic()
    imported=import_many(paths,mixed=True,allow_partial_rsd=True,cache_directory=tmp_path,
                         token=token,progress=progress)
    project=imported.project
    by_sha={e.profile.source.sha256 for e in project.entries}
    print('IMPORT unique',len(by_sha),'entries',len(project.entries),'failures',imported.failures,
          'seconds',round(time.monotonic()-started,1),'peak_mib',peak(),flush=True)
    guard()
    window=MainWindow();qtbot.addWidget(window,before_close_func=lambda w:setattr(w,'_dirty',False))
    window.track_plot.set_provider('none');window.attach_project(project)
    chosen=next(e for e in window.session.entries if e.path.name=='DI_20181120_PM.RSD')
    window.session.select(chosen.id);window.refresh()
    inputs=_inputs(window)
    payload=_payload(*inputs,sonar_options=_sonar_options(window,inputs[0]),
                     side_inputs=_all_side_inputs(window),check=guard)
    validate_payload(payload)
    track_digests={t.get('recording_id') for t in payload['tracks'] if t.get('recording_id')}
    curtain_digests={c.get('recording_id') for c in payload['curtains'] if c.get('recording_id')}
    side_digests={s.get('recording_id') for s in payload['sidevu'] if s.get('recording_id')}
    print('SCENE tracks',len(payload['tracks']),'tracks_recordings',len(track_digests),
          'curtains',len(payload['curtains']),'curtain_recordings',len(curtain_digests),
          'sidevu_items',len(payload['sidevu']),'side_recordings',len(side_digests),
          'textures',sum('texture' in c for c in payload['curtains']),
          'peak_mib',peak(),'min_free_mib',round(minimum[0]/1024**2,1),
          'elapsed_s',round(time.monotonic()-started,1),'description',payload['description'],flush=True)
    guard()
    viewer=create_window(payload);qtbot.addWidget(viewer);viewer.show();viewer._vtk_widget.Initialize()
    qtbot.wait(300)
    visible=sum(bool(visual.GetVisibility()) for _,visual,*_ in viewer._scene_layers)
    metadata=viewer._scene_layer_metadata
    visible_recordings={metadata[id(row)].get('recording_id') for row,visual,*_ in viewer._scene_layers
        if visual.GetVisibility() and (metadata[id(row)].get('kind')=='curtain' or
            (metadata[id(row)].get('modality')=='SideVu' and row.parent().text(0)=='SideVu plan'))}
    missing_visible=by_sha-visible_recordings
    print('ACTORS total',len(viewer._scene_layers),'visible',visible,'visible_recordings',len(visible_recordings),
          'missing_recordings',sorted(missing_visible),'peak_mib',peak(),flush=True)
    viewer._force_close=True;viewer.close()
    for path in paths:
        with path.open('rb') as stream:sha=hashlib.file_digest(stream,'sha256').hexdigest()
        assert sha in by_sha
    assert len(by_sha)==9
    assert track_digests==by_sha
    assert (curtain_digests|side_digests)==by_sha
    assert visible_recordings==by_sha
