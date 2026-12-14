import hashlib
import os
from pathlib import Path
import numpy as np
import pytest

from echodzpro.domain import Modality
from echodzpro.readers.airborne import read_airborne
from echodzpro.readers.io import ByteSource,InvalidRecording,BudgetExceeded,CancellationToken,Cancelled
from echodzpro.readers.formats import default_registry,Format
from echodzpro.readers.rsd_project import import_recording,import_many,reopen_rsd
from echodzpro.projects import save_project


def make(tmp_path,ch):
    path=tmp_path/f"example.{ch}.BIN"
    a=(np.arange(17*256,dtype=np.float32).reshape(17,256)-1021.5)/(123 if ch=="AD1" else -456)
    path.write_bytes(a.astype("<f4").tobytes())
    return path,a


@pytest.mark.parametrize("ch",["AD1","AD2"])
def test_order_and_cache(tmp_path,ch):
    path,a=make(tmp_path,ch)
    source=ByteSource(path)
    preview=default_registry().detect(source)
    assert preview.format==Format.AIR_BIN and preview.needs_metadata
    path.with_suffix(".csv").write_text("not verified")
    with pytest.raises(InvalidRecording):
        import_recording(path)
    with pytest.raises(InvalidRecording):
        import_recording(path,dat_options=dict(samples=256,dt_ns=2.5,csv_path=path.with_suffix(".csv")))
    settings=dict(samples=256,dt_ns=2.5)
    with pytest.raises(BudgetExceeded):
        read_airborne(path,**settings,max_profile_bytes=1024)
    for directory in (None,tmp_path):
        p=read_airborne(path,**settings,cache_directory=directory)
        assert p.source.stream=="air:"+ch.lower() and p.source.sha256==source.sha256()
        assert p.modality is Modality.AIRBORNE and p.coordinates is None
        assert not p.amplitudes.flags.writeable and p.amplitudes.dtype==np.float32
        np.testing.assert_array_equal(p.amplitudes,a.T)
        np.testing.assert_array_equal(p.sample_axes[0].values,np.arange(256)*2.5)
        np.testing.assert_array_equal(p.record_ids,np.arange(1,18))
    token=CancellationToken()
    with pytest.raises(Cancelled):
        read_airborne(path,**settings,token=token,progress=lambda s,d,t:token.cancel() if d else None)


def test_rejection(tmp_path):
    path,a=make(tmp_path,"AD1")
    for n,dt in ((True,1),(1,2.5),(256,0),(257,2.5),(256,float("nan"))):
        with pytest.raises(InvalidRecording):read_airborne(path,samples=n,dt_ns=dt)
    a[2,2]=np.inf
    path.write_bytes(a.tobytes())
    with pytest.raises(InvalidRecording):read_airborne(path,samples=256,dt_ns=2.5)
    path.write_bytes(b"truncated")
    with pytest.raises(InvalidRecording):default_registry().detect(ByteSource(path))


def test_air_project(tmp_path):
    paths=[make(tmp_path,ch)[0] for ch in ("AD1","AD2")]
    options={str(p):dict(samples=256,dt_ns=2.5) for p in paths}
    project=import_many(paths,mixed=True,dat_options=options).project
    saved=save_project(project,tmp_path/"flight.echo")
    new=reopen_rsd(saved,mixed=True).project
    for a,b in zip(project.entries,new.entries,strict=True):
        assert a.id==b.id and a.profile.source==b.profile.source
        assert b.catalog.profile is b.profile and b.catalog.unit == "ns"
        assert not b.catalog.horizons[0].protected and not b.catalog.horizons[0].picks
        np.testing.assert_array_equal(a.profile.amplitudes,b.profile.amplitudes)


def test_windows_air(tmp_path,qtbot,monkeypatch):
    from echodzpro.ui.main import MainWindow
    from PySide6.QtWidgets import QFileDialog,QMessageBox,QInputDialog
    paths=[]
    for ch in ("ad1","ad2"):
        path=tmp_path/f"DGA_20190520_134704_0000.{ch}.bin"
        path.write_bytes(np.random.default_rng(int(ch[-1])).normal(size=(16,8192)).astype("<f4").tobytes())
        paths.append(str(path))
    w=MainWindow()
    qtbot.addWidget(w,before_close_func=lambda w:setattr(w,"_dirty",False))
    w.show()
    def unexpected(*a):raise AssertionError(str(a[1:]))
    monkeypatch.setattr(QMessageBox,"question",unexpected)
    monkeypatch.setattr(QMessageBox,"warning",unexpected)
    monkeypatch.setattr(QInputDialog,"getDouble",unexpected)
    monkeypatch.setattr(QFileDialog,"getOpenFileNames",lambda *a:(paths,""))
    w.open_rsd()
    assert len(w.session.entries)==2
    for j in (0,1,0):
        w.profiles.setCurrentRow(j)
        qtbot.wait(40)
        assert w.plot.profile.source.stream==f"air:ad{j+1}"
        assert w.plot._palette=="Grayscale" and w.plot._palette_inverse
        assert w.plot.display_geometry.y.label=="TWT (ns)"
        assert not w.track_plot.tiles.enabled
        assert w.actions["save_project"].isEnabled()
        assert w.actions["pick_smart"].isEnabled()
        assert w.processing_panel.menu.isEnabled()
        assert not w.plot.grab().isNull()


def test_real_all(tmp_path):
    if not os.getenv("ECHODZPRO_AIR"):
        pytest.skip("Requires AD1 and AD2 recordings")
    root=Path(os.environ["ECHODZPRO_AIR"])
    found=set()
    for path in sorted(root.rglob("*.bin")):
        if not path.stem.lower().endswith((".ad1",".ad2")):continue
        with path.open("rb") as src:
            digest=hashlib.file_digest(src,"sha256").hexdigest()
        if digest in found:continue
        found.add(digest)
        project=import_recording(path,cache_directory=tmp_path).project
        p=project.entries[0].profile
        assert p.source.sha256==digest and p.coordinates is None
        assert p.source.stream=="air:"+path.stem[-3:].lower()
        assert p.sample_axes[0].values[-1]==20477.5
        with path.open("rb") as src:
            for start in range(0,p.shape[1],32):
                block=np.fromfile(src,dtype="<f4",count=32*8192).reshape(-1,8192)
                np.testing.assert_array_equal(p.amplitudes[:,start:start+len(block)],block.T)
            assert not src.read(1)
            src.seek(0)
            assert hashlib.file_digest(src,"sha256").hexdigest()==digest
        del project,p
    assert len(found)>=16
