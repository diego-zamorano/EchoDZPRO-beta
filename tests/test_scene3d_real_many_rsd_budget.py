"""Opt-in measurement of several real Dickson RSD in one 3D scene."""
import hashlib
import json
import os
import time
from dataclasses import replace
from pathlib import Path
import pytest


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_RSD_DIRECTORY'),reason='Real RSD directory not configured')
def test_real_many_rsd_scene_budget(tmp_path):
    import ctypes
    from ctypes import wintypes
    from echodzpro.readers.traditional import import_rsd
    from echodzpro.scene3d.geometry import navigation_work_budget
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
        value=Memory();value.cb=ctypes.sizeof(value)
        current=ctypes.windll.kernel32.GetCurrentProcess
        current.restype=wintypes.HANDLE
        get_memory=ctypes.windll.psapi.GetProcessMemoryInfo
        get_memory.argtypes=(wintypes.HANDLE,ctypes.POINTER(Memory),wintypes.DWORD)
        if not get_memory(current(),ctypes.byref(value),value.cb):
            raise OSError('GetProcessMemoryInfo failed')
        return value.PeakWorkingSetSize/1024**2
    directory=Path(os.environ['ECHODZPRO_TEST_RSD_DIRECTORY'])
    paths=[directory/name for name in ('12MAR24-1418-01.RSD','12MAR24-1434-01.RSD',
                                      '12MAR24-1452-01.RSD','12MAR24-1523-01.RSD')]
    def digest(path):
        with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
    hashes=[digest(p) for p in paths]
    t=time.monotonic();entries=[]
    for index,path in enumerate(paths):
        cache=tmp_path / str(index);cache.mkdir()
        result=import_rsd(path,cache_directory=cache)
        entries.extend(replace(e,id=f'{index}-{e.id}') for e in result.project.entries)
        print('import',path.name,'streams',len(result.project.entries),'failures',result.failures,flush=True)
    refs={entry.profile.source:'EPSG:4326' for entry in entries}
    options={entry.id:('Thermal',palette('Thermal').tolist(),None,0.,1.) for entry in entries
             if str(entry.profile.modality) in ('Traditional','ClearVu')}
    budget=navigation_work_budget()
    data=_payload(entries,refs,entries[0].id,sonar_options=options)
    validate_payload(data)
    shown={c['entry_id'] for c in data['curtains']}
    print('RESULT',json.dumps({'files':[p.name for p in paths],'entries':len(entries),
          'tracks':len(data['tracks']),'requested_curtains':len(options),'curtains':len(data['curtains']),
          'per_curtain_vertices':[len(c['vertices']) for c in data['curtains']],
          'navigation_points':sum(len(t['points']) for t in data['tracks']),
          'navigation_work_budget_mib':round(budget/1024**2,1),'peak_working_set_mib':round(peak(),1),
          'elapsed_s':round(time.monotonic()-t,1),'description':data['description']}),flush=True)
    assert [digest(p) for p in paths]==hashes
    assert len(data['tracks'])==len(entries)
    assert shown==set(options)
