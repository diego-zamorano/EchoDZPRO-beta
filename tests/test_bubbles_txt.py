import hashlib
import os
from pathlib import Path
import numpy as np
import pytest
from echodzpro.readers.bubbles_txt import read_bubbles_txt
from echodzpro.readers.io import InvalidRecording, UnsupportedFormat, BudgetExceeded, Cancelled, CancellationToken
from echodzpro.readers.rsd_project import import_many, reopen_rsd
from echodzpro.projects import save_project
from echodzpro.ui.viewer import geometry,render_frame

def line(payload="000000007fff000080000000ffff8000",utc="235959",z="Z187.02 ",lat="S5050.6964",lon="W07306.9859"):
    return f"TRAZA {lat} {lon} {z}UTC{utc} 0x{payload}\\n".replace("\\n","\n").encode()

def make(tmp_path,lines=None,header=b"SAMPLERATE 8000\r\n"):
    p=tmp_path/"s.txt";p.write_bytes(header+b"".join(lines if lines is not None else [line(),line(utc="000000",z=""),line(utc="000000")]))
    return p

@pytest.mark.parametrize("disk", [False, True])
def test_native_values_and_metadata(tmp_path,disk):
    p=make(tmp_path)
    r=read_bubbles_txt(p,cache_directory=tmp_path if disk else None); a=r.profile
    assert a.shape==(4,3) and a.amplitudes.dtype==np.float32 and r.has_24bit
    np.testing.assert_array_equal(a.amplitudes[:,0],[0,32767,-32768,-.5])
    np.testing.assert_array_equal(a.sample_axes[0].values,[0,.125,.25,.375])
    np.testing.assert_array_equal(a.trace_axes[0].values,[0,1,1])
    np.testing.assert_allclose(a.coordinates.x,[-73-6.9859/60]*3)
    np.testing.assert_allclose(a.coordinates.y,[-50-50.6964/60]*3)
    assert np.isnan(a.coordinates.z[1]) and a.coordinates.crs is None and a.coordinates.vertical_reference is None
    assert r.headers[0].utc_seconds==86399 and r.headers[1].utc_seconds==0
    assert a.source.sha256==hashlib.sha256(p.read_bytes()).hexdigest()
    assert not a.amplitudes.flags.writeable
    assert geometry(a).y.label=="TWT (ms)"
    np.testing.assert_array_equal(render_frame(a,geometry(a)).data,a.amplitudes)

@pytest.mark.parametrize("lines",[
    [line(payload="0000000g00000000")],
    [line(lat="S5060.0000")],
    [line(lon="W18100.0000")],
    [line(utc="246000")],
    [line(),line(payload="0000000000000000")],
    [b"TRAZA bad\n"],
    []])
def test_invalid(tmp_path,lines):
    with pytest.raises(InvalidRecording):read_bubbles_txt(make(tmp_path,lines))

def test_invalid_word(tmp_path):
    with pytest.raises(UnsupportedFormat):read_bubbles_txt(make(tmp_path,[line(payload="0000000100000000")]))

@pytest.mark.parametrize('disk',[False,True])
def test_retrograde_utc_trace_is_masked_without_changing_original(tmp_path,disk):
    from echodzpro.readers.bubbles_txt import import_bubbles_txt
    path=make(tmp_path,[line(utc="120001"),line(utc="120002"),line(utc="120001"),line(utc="120002"),line(utc="120003")])
    before=path.read_bytes();result=read_bubbles_txt(path,cache_directory=tmp_path if disk else None);p=result.profile
    assert result.invalid_utc_record_ids==(3,)
    np.testing.assert_allclose(p.trace_axes[0].values,[0,1,np.nan,1,2],equal_nan=True)
    np.testing.assert_array_equal(p.record_ids,[1,2,3,4,5])
    assert result.headers[2].utc_seconds==43201
    assert not p.valid_mask[:,2].any() and p.valid_mask[:,[0,1,3,4]].all() and path.read_bytes()==before
    from echodzpro.ui.viewer import geometry,render_frame
    frame=render_frame(p,geometry(p))
    assert np.isnan(frame.data[:,2]).all()
    assert 'masked as NoData' in import_bubbles_txt(path).unavailable[0]

def test_irregular_ids(tmp_path):
    p=make(tmp_path,[line()]*4+[line(payload="00000000")]+[line()]*5)
    r=read_bubbles_txt(p)
    assert r.rejected_record_ids==(5,) and len(r.headers)==10
    np.testing.assert_array_equal(r.profile.record_ids,[1,2,3,4,6,7,8,9,10])

def test_budget_and_cancel(tmp_path):
    p=make(tmp_path)
    with pytest.raises(BudgetExceeded):read_bubbles_txt(p,max_profile_bytes=100)
    token=CancellationToken()
    def progress(stage,d,t):
        if stage=="Decoding Bubbles TXT":token.cancel()
    with pytest.raises(Cancelled):read_bubbles_txt(p,token=token,progress=progress)

def test_mixed_project(tmp_path):
    from test_rsd_project import files
    a,b=files(tmp_path);txt=make(tmp_path)
    result=import_many([a,txt],mixed=True)
    assert len(result.project.entries)==2
    e=result.project.entries[-1]
    assert str(e.profile.modality)=="Seismics"
    result.project.select(e.id)
    result.project.history().apply("add",lambda c:c.add())
    saved=save_project(result.project,tmp_path/"mixed.echo")
    restored=reopen_rsd(saved,mixed=True)
    assert restored.project.active_id==e.id
    assert len(restored.project.entries[-1].catalog.horizons)==2
    np.testing.assert_array_equal(restored.project.entries[-1].profile.amplitudes,e.profile.amplitudes)

def test_cli(tmp_path):
    import subprocess,sys
    p=make(tmp_path)
    result=subprocess.run([sys.executable,"EchoDZPRO.py","--decode-txt",str(p)],capture_output=True,text=True)
    assert result.returncode==0,result.stderr
    import json
    assert json.loads(result.stdout)["traces"]==3

@pytest.mark.parametrize("disk", [False, True])
def test_real_txt_production(tmp_path,disk):
    path=os.environ.get("ECHODZPRO_TEST_TXT")
    if not path:pytest.skip("ECHODZPRO_TEST_TXT not supplied")
    from test_real_sources import decode_test_txt
    budget = 64*1024**2 if disk else 1024**3
    r=read_bubbles_txt(path,cache_directory=tmp_path if disk else None,max_profile_bytes=budget)
    if disk:
        with pytest.raises(BudgetExceeded):
            read_bubbles_txt(path,max_profile_bytes=budget)
    a=decode_test_txt(Path(path))
    assert r.profile.source.sha256==a.source.sha256
    np.testing.assert_array_equal(r.profile.amplitudes,a.amplitudes)
    np.testing.assert_array_equal(r.profile.sample_axes[0].values,a.sample_axes[0].values)
    print(r.summary())
