"""Opt-in long native Dickson RSD inspection with immutable source hash."""
import hashlib
import os
import time
from pathlib import Path
import pytest


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_LONG_RSD'),reason='Long Dickson RSD not configured')
def test_long_rsd_sonar_curtain_uses_bounded_mask_scan(tmp_path):
    import ctypes
    from ctypes import wintypes
    from echodzpro.readers.traditional import import_rsd
    from echodzpro.scene3d.launch import _payload
    from echodzpro.scene3d.worker import validate_payload
    from echodzpro.ui.palettes import palette

    class Memory(ctypes.Structure):
        _fields_=[('cb',wintypes.DWORD),('PageFaultCount',wintypes.DWORD),
                  ('PeakWorkingSetSize',ctypes.c_size_t),('WorkingSetSize',ctypes.c_size_t),
                  ('QuotaPeakPagedPoolUsage',ctypes.c_size_t),('QuotaPagedPoolUsage',ctypes.c_size_t),
                  ('QuotaPeakNonPagedPoolUsage',ctypes.c_size_t),('QuotaNonPagedPoolUsage',ctypes.c_size_t),
                  ('PagefileUsage',ctypes.c_size_t),('PeakPagefileUsage',ctypes.c_size_t)]
    def peak():
        info=Memory();info.cb=ctypes.sizeof(info)
        current=ctypes.windll.kernel32.GetCurrentProcess;current.restype=wintypes.HANDLE
        query=ctypes.windll.psapi.GetProcessMemoryInfo
        query.argtypes=(wintypes.HANDLE,ctypes.POINTER(Memory),wintypes.DWORD)
        assert query(current(),ctypes.byref(info),info.cb)
        return round(info.PeakWorkingSetSize/1024**2,1)
    source=Path(os.environ['ECHODZPRO_TEST_LONG_RSD'])
    def digest():
        with source.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
    before=digest();started=time.monotonic()
    imported=import_rsd(source,cache_directory=tmp_path)
    entry=next(e for e in imported.project.entries if str(e.profile.modality)=='Traditional')
    assert entry.profile.shape[0]*entry.profile.shape[1]>100_000_000
    loaded=time.monotonic();refs={entry.profile.source:'EPSG:4326'}
    options={entry.id:('Thermal',palette('Thermal').tolist(),None,0.,1.)}
    payload=_payload([entry],refs,entry.id,sonar_options=options)
    validate_payload(payload)
    print('RESULT shape',entry.profile.shape,'tracks',len(payload['tracks']),
          'curtains',len(payload['curtains']),'vertices',[len(c['vertices']) for c in payload['curtains']],
          'textures',sum('texture' in c for c in payload['curtains']),
          'import_s',round(loaded-started,1),'build_s',round(time.monotonic()-loaded,1),
          'peak_mib',peak(),'description',payload['description'],flush=True)
    assert len(payload['curtains'])==1
    assert payload['curtains'][0].get('texture',{}).get('format')=='sonar_u16_v1'
    if os.environ.get('ECHODZPRO_TEST_LONG_TEXTURE'):
        import numpy as np
        from echodzpro.scene3d.geometry import build_scene
        from echodzpro.scene3d.sonar_curtain import sonar_curtain
        from echodzpro.scene3d.sonar_texture_prototype import prepare_sonar_texture,decode_sonar_texture
        scene=build_scene([entry],refs,entry.id,max_points=10000)
        mesh=sonar_curtain(entry.profile,scene.tracks[0],reference_z_m=0,
                           vertical_reference='relative',max_vertices=5000)
        ids=np.unique(mesh.faces)
        began=time.monotonic()
        texture=prepare_sonar_texture(entry.profile,mesh,ids,track=scene.tracks[0],
                                      max_inspected_samples=500_000_000)
        values,valid,_=decode_sonar_texture(texture,len(ids))
        rows=np.linspace(0,entry.profile.shape[0]-1,texture['height'],dtype=np.int64)
        cols=np.linspace(int(mesh.trace_indices.min()),int(mesh.trace_indices.max()),texture['width'],dtype=np.int64)
        np.testing.assert_array_equal(values,entry.profile.amplitudes[np.ix_(rows,cols)])
        print('TEXTURE shape',values.shape,'valid',int(valid.sum()),'elapsed_s',round(time.monotonic()-began,1),
              'peak_mib',peak(),flush=True)
    assert digest()==before
