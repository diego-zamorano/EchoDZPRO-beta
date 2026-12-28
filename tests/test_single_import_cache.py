from pathlib import Path
import numpy as np
import pytest


def test_single_import_uses_disk_cache(monkeypatch,tmp_path):
    from echodzpro.ui import qt_import
    observed={}
    def fake(path,**options):
        observed.update(options)
        return 'loaded'
    monkeypatch.delenv('ECHODZPRO_CACHE_DIRECTORY',raising=False)
    monkeypatch.delenv('ECHODZPRO_MEMORY_MIB',raising=False)
    monkeypatch.setattr(qt_import,'import_recording',fake)
    worker=qt_import.ImportWorker(tmp_path/'input.txt',operation='import')
    worker.run()
    assert worker.error is None and worker.result=='loaded'
    assert isinstance(observed['cache_directory'],Path)
    assert observed['cache_directory'].is_dir()


def test_cache_preflight_rejects_insufficient_space_without_creating_files(monkeypatch,tmp_path):
    from echodzpro.domain import arrays
    from collections import namedtuple
    usage=namedtuple('usage','total used free')
    monkeypatch.setattr(arrays.shutil,'disk_usage',lambda path:usage(100,99,1))
    with pytest.raises(OSError,match='Insufficient temporary disk space'):
        arrays.decode_grid((100,20),np.float32,tmp_path)
    assert list(tmp_path.iterdir())==[]


def test_snapshot_rechecks_disk_space_and_cleans_up_on_failure(monkeypatch,tmp_path):
    from echodzpro.domain import arrays
    from collections import namedtuple
    usage=namedtuple('usage','total used free')
    calls=[]
    def space(path):
        calls.append(path)
        return usage(10**9,0,10**9 if len(calls)==1 else 1)
    monkeypatch.setattr(arrays.shutil,'disk_usage',space)
    with pytest.raises(OSError,match='Insufficient temporary disk space'):
        arrays.grid_snapshots(np.ones((10,10),np.float32),None,tmp_path,1024**2)
    assert len(calls)==2 and list(tmp_path.iterdir())==[]
