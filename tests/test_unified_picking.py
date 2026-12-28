import numpy as np
import pytest
from echodzpro.domain import Profile,Axis,SourceIdentity,NativeCoordinates
from echodzpro.picking import PickingCatalog,Provenance
from echodzpro.picking.unified import *
from echodzpro.picking.files import save_picking,load_picking
from echodzpro.ui.viewer import geometry
from echodzpro.ui.session import Session
from echodzpro.projects import Entry,Project

def profile(sign=1,unit="ms",gaps=False,stream="bubbles:txt"):
    n=101; ns=201; x=np.arange(n); d=np.arange(ns)*.25
    truth=20+2*np.sin(x*np.pi/100)
    rng=np.random.default_rng(123);a=rng.normal(0,.08,(ns,n))
    a+=sign*5*np.exp(-((d[:,None]-truth)/.25)**2)
    a-=sign*2*np.exp(-((d[:,None]-truth-1)/.3)**2)
    # a locally stronger but discontinuous distractor
    a[:,30:60]+=sign*8*np.exp(-((d[:,None]-truth[None,30:60]-5)/.25)**2)
    mask=np.ones_like(a,bool)
    if gaps:mask[:,65:68]=False;a[:,75:78]=0
    return Profile(source=SourceIdentity("d"*64,stream),modality="Seismics",amplitudes=a.astype(np.float32),
        record_ids=np.arange(1,n+1),amplitude_unit="counts",valid_mask=mask,
        sample_axes=[Axis("two_way_time",d if unit=="ms" else d/1000,unit)],
        coordinates=NativeCoordinates(np.linspace(-73,-73.01,n),np.linspace(-50,-50.01,n),x_unit="deg",y_unit="deg")),truth

@pytest.mark.parametrize("sign",[1,-1])
def test_signed_viterbi(sign):
    p,truth=profile(sign,gaps=True)
    anchors=[(0,80),(50,88),(100,80)]
    c=apply_updates(PickingCatalog(p),1,smart_anchors(p,anchors))
    v,prov,_=c.project(1)
    np.testing.assert_array_equal(v[[0,50,100]],[20,22,20])
    assert np.isnan(v[65:68]).all() and np.isnan(v[75:78]).all()
    assert np.isfinite(v).sum()>=90
    assert np.nanmedian(abs(v-truth))<.2
    assert np.nanmax(abs(v-truth))<.75
    assert prov[50]==Provenance.MANUAL and prov[10]==Provenance.SMART
    assert not p.amplitudes.flags.writeable

def test_manual_seconds_and_missing():
    p,_=profile(unit="s",gaps=True)
    assert display_factor(p,geometry(p))==1000.
    out=manual_segment(p,[(0,80),(50,88),(100,80)])
    c=apply_updates(PickingCatalog(p),1,out)
    y=c.project(1)[0]
    assert np.isnan(y[65:68]).all()
    np.testing.assert_array_equal(y[[0,50,100]],[20,22,20])
    assert np.all(np.diff(y[:51])>=0)
    with pytest.raises(ValueError,match="large"):manual_segment(p,[(0,80),(100,80)],max_traces=10)

def test_session_and_epick(tmp_path):
    p,_=profile(); s=Session();s.attach(Project([Entry.create("1",tmp_path/"a.txt",p)]))
    before=s.active.catalog
    expected=(p.source,1,before)
    s.apply_picks(manual_segment(p,[(0,80),(50,88)]),expected=expected)
    c=s.active.catalog
    assert c.get(1).picks
    with pytest.raises(ValueError,match="context"):s.apply_picks((),expected=expected)
    s.execute("add");s.apply_picks(manual_segment(p,[(0,84),(50,92)]))
    c=s.active.catalog
    path=tmp_path/"a.epick";save_picking(c,path)
    loaded=load_picking(p,path)
    for h in c.horizons:np.testing.assert_equal(loaded.project(h.id)[0],c.project(h.id)[0])
    s.execute("undo");assert not s.active.catalog.get(2).picks
    s.execute("redo");assert s.active.catalog.get(2).picks
    q,_=profile(-1)
    with pytest.raises(ValueError):load_picking(q,path)

def test_legacy_mat_roundtrip_and_reject(tmp_path):
    from echodzpro.picking.legacy_mat import save_mat,load_mat
    from scipy.io import loadmat,savemat
    p,_=profile();src=tmp_path/"a.txt";src.write_bytes(b"source")
    c=apply_updates(PickingCatalog(p),1,manual_segment(p,[(0,80),(50,88)]))
    mat=tmp_path/"pick.mat";save_mat(c,1,src,mat)
    loaded=load_mat(PickingCatalog(p),1,src,mat)
    np.testing.assert_equal(loaded.project(1)[0],c.project(1)[0])
    obj=loadmat(mat,simplify_cells=True)["pick"];obj["latlon"][0,0]+=1
    savemat(mat,{"pick":obj})
    with pytest.raises(ValueError,match="GPS"):load_mat(PickingCatalog(p),1,src,mat)
    src.write_bytes(b"changed source")
    with pytest.raises(ValueError,match="mismatch"):load_mat(PickingCatalog(p),1,src,mat)

def test_sidevu_remains_disabled():
    from echodzpro.ui.demo import demo_project
    p=demo_project()[0].entries[3].profile
    assert display_factor(p,geometry(p)) is None
    with pytest.raises(ValueError):manual_segment(p,[(0,2)])

def test_real_bubbles_unified(tmp_path):
    import os,hashlib
    from echodzpro.readers.bubbles_txt import read_bubbles_txt
    path=os.environ.get("ECHODZPRO_TEST_TXT")
    if not path:pytest.skip("ECHODZPRO_TEST_TXT not supplied")
    p=read_bubbles_txt(path).profile
    before=hashlib.sha256(p.amplitudes).digest()
    # Automatically selected test anchors, not validated geological picks.
    # Max positive amplitude in 50–100 ms, over a small contiguous interval.
    d=axis(p);k=np.flatnonzero((d>=50)&(d<=100))
    anchors=[(j,int(k[np.argmax(p.amplitudes[k,j])])) for j in (0,20,40)]
    out=smart_anchors(p,anchors,seismic_config=SeismicDetection(polarity="Positive",corridor_ms=10))
    c=apply_updates(PickingCatalog(p),1,out)
    for j,i in anchors:assert c.get(1).picks[p.key_at(j)].value==d[i]
    path=tmp_path/"real.epick";save_picking(c,path)
    np.testing.assert_equal(load_picking(p,path).project(1)[0],c.project(1)[0])
    assert hashlib.sha256(p.amplitudes).digest()==before
    print("Real TXT test interval:",len(c.get(1).picks),"supported picks of",len(out))

def test_dat_production_picking(tmp_path):
    from test_bubbles_dat import make
    from echodzpro.readers.bubbles_dat import read_bubbles_dat
    path,_=make(tmp_path)
    p=read_bubbles_dat(path,sample_rate_hz=8000)
    c=apply_updates(PickingCatalog(p),1,manual_segment(p,[(0,0),(p.shape[1]-1,1)]))
    assert c.get(1).picks[p.key_at(0)].value==0.
    assert c.get(1).picks[p.key_at(p.shape[1]-1)].value==.125
    path=tmp_path/"dat.epick";save_picking(c,path)
    np.testing.assert_equal(load_picking(p,path).project(1)[0],c.project(1)[0])


def test_reflector_dickson_matlab_reference():
    import os
    from pathlib import Path
    from scipy.io import loadmat
    from echodzpro.readers.bubbles_txt import read_bubbles_txt
    from echodzpro.picking.reflector import track

    folder=os.environ.get("ECHODZPRO_SMART_REFERENCE")
    if not folder or not os.environ.get("ECHODZPRO_TEST_TXT"):
        pytest.skip("Dickson and smartTrack288 reference required")
    source=loadmat(Path(folder)/"input.mat")
    expected=loadmat(Path(folder)/"output.mat")
    p=read_bubbles_txt(os.environ["ECHODZPRO_TEST_TXT"]).profile
    np.testing.assert_array_equal(p.amplitudes[:,300:601],source["a"])
    # The first pass still follows the MATLAB reference. Production follows
    # it with a separate, anchor-phase alignment stage.
    values, inferred = track(p.amplitudes[:,300:601], .125, np.array([0,150,300]),
                             np.array([746,897,907]) * .125)
    np.testing.assert_allclose(values,expected["v"][0],rtol=0,atol=1e-9)
    np.testing.assert_array_equal(inferred,expected["weak"][0])


def test_reflector_alignment_recovers_anchor_phase():
    from echodzpro.picking.reflector import align_waveform

    dt = .125
    columns = np.arange(201)
    truth = 20. + 2. * np.sin(columns * np.pi / 200.)
    relative = np.arange(400)[:, None] * dt - truth
    samples = np.exp(-(relative / 1.7)**2) * np.cos(2.1 * relative)
    anchors = np.array([0, 200])
    times = truth[anchors]
    coarse = truth + 2.4 * np.tanh(columns / 12.) * np.tanh((200 - columns) / 12.)
    weak = (columns >= 85) & (columns <= 115)
    samples[:, weak] = np.nan
    refined = align_waveform(samples, dt, anchors, times, coarse, weak, 5., 21)
    np.testing.assert_array_equal(refined[anchors], times)
    assert np.max(abs(refined[40:65] - truth[40:65])) < .25
    assert refined[100] == coarse[100]
    assert np.max(abs(np.diff(refined[:85], n=2))) < .3
    assert np.max(abs(np.diff(refined[116:], n=2))) < .3


def test_reflector_manual_dickson_reference():
    import os
    from echodzpro.picking.unified import reflector_segment
    from echodzpro.processing import Stack
    from echodzpro.readers.bubbles_txt import read_bubbles_txt

    data = os.environ.get("ECHODZPRO_SMART_MANUAL_TXT")
    picking = os.environ.get("ECHODZPRO_SMART_MANUAL_EPICK")
    if not data or not picking:
        pytest.skip("Requires Dickson acquisition and its manual .epick")
    p = read_bubbles_txt(data).profile
    expected = load_picking(p,picking).project(1)[0][:2001]
    ids = [0, 1000, 2000]
    anchors = [(j, round(expected[j] / .125)) for j in ids]
    stack = Stack().add("FFT Band-pass", (100,700,20))
    config = SeismicDetection(polarity="Reflector", contrast=.30, corridor_ms=5.)
    segment = reflector_segment(p,anchors,config,stack)
    values = np.array([pick.value for _, pick in segment])
    np.testing.assert_array_equal(values[ids], [i * .125 for _, i in anchors])
    assert [key for key, _ in segment] == [p.key_at(j) for j in range(2001)]
    error = abs(values - expected)
    assert np.median(error) <= .3
    assert np.quantile(error,.90) <= 1.5


def test_manual_linear_last_anchor_wins():
    p,_=profile()
    segment=manual_segment(p,[(4,80),(6,70),(8,80),(6,88)])
    np.testing.assert_array_equal([pick.value for _,pick in segment],[20,21,22,21,20])
