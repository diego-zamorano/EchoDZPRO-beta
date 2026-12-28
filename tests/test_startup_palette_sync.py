"""Regression for release 1.19.2: display-only palette and common acquisition windows."""
from pathlib import Path
import numpy as np
import pytest
from test_rsd_index import record,head,write
from test_rsd_decode import metadata
from echodzpro.readers.traditional import import_rsd
from echodzpro.ui.viewer import geometry
from echodzpro.ui.paired import PairView, transfer_acquisition_view, _record_axis
from echodzpro.ui.palettes import PALETTE_NAMES,palette
from echodzpro.exports import rgba,export_profile_png

def acquisition(tmp_path):
    # Irregular cadence, unequal channel sizes and ambiguous repeated times.
    spec=[(20,1,0),(9,4,0),(11,2,0),(13,3,0),(20,1,1),
          (20,1,2),(9,4,2),(11,2,2),(13,3,2),(13,3,3),
          (20,1,4),(9,4,4),(11,2,4),(20,1,5),(20,1,6),
          (9,4,6),(13,3,6),(11,2,6),(20,1,7),(9,4,8),
          (11,2,8),(13,3,8),(20,1,9),(20,1,10)]
    path=write(tmp_path,head()+b"".join(record(ch,b,ns=4,width=3 if b in (2,3) else 2,tick=t,extra=metadata()) for ch,b,t in spec))
    profiles={e.profile.source.stream:e.profile for e in import_rsd(path).project.entries}
    return [profiles[k] for k in ("rsd:20:1","rsd:9:4","rsd:11:2","rsd:13:3")]

def test_palette_names_and_inverse():
    assert len(PALETTE_NAMES)>=10 and len(set(PALETTE_NAMES))==len(PALETTE_NAMES)
    assert "Inverse grayscale" not in PALETTE_NAMES and "Amber" in PALETTE_NAMES
    for name in PALETTE_NAMES:
        lut=palette(name)
        assert lut.shape==(256,3) and lut.dtype==np.uint8
        np.testing.assert_array_equal(palette(name,True),lut[::-1])
        assert not np.array_equal(lut,palette(name,True))

def test_export_inverse_matches_display(tmp_path):
    import json
    from PIL import Image
    a=np.array([[0.,1.,np.nan]])
    out=rgba(a,"Amber",(0,1),inverse=True)
    assert np.array_equal(out[0,0,:3],palette("Amber")[-1])
    assert np.array_equal(out[0,1,:3],palette("Amber")[0])
    assert out[0,2,3]==0
    p,*_=acquisition(tmp_path)
    raw=p.amplitudes.copy()
    dest=tmp_path/"inverse.png"
    export_profile_png(p,dest,palette_name="Blue",inverse=True)
    with Image.open(dest) as im:
        info=json.loads(im.info["EchoDZPRO"])
        assert info["palette"]=="Blue" and info["palette_inverse"] is True
    np.testing.assert_array_equal(raw,p.amplitudes)

def test_common_record_window_across_modalities(tmp_path):
    t,c,port,star=acquisition(tmp_path)
    pair=PairView.create(port,star)
    gt,gc,gs=geometry(t),geometry(c),pair.geometry
    initial=((2.,5.5),(1.,4.))
    clear=transfer_acquisition_view(t,c,gt,gc,initial)
    side=transfer_acquisition_view(c,port,gc,gs,clear,new_pair=pair)
    back=transfer_acquisition_view(port,t,gs,gt,side,old_pair=pair,target_saved=initial)
    # Test independently via interpolation on original byte positions.
    expected=np.interp(initial[0],np.arange(t.shape[1]),t.record_ids)
    actual=np.interp(clear[0],gc.x.origin+gc.x.step*np.arange(c.shape[1]),c.record_ids)
    np.testing.assert_allclose(actual,expected,atol=1e-7,rtol=0)
    records=[min(int(p.record_ids[j]) for p,j in zip((port,star),r) if j>=0) for r in pair.rows]
    np.testing.assert_allclose(np.interp(side[1],np.arange(len(records)),records),expected,atol=1e-7,rtol=0)
    np.testing.assert_allclose(back,initial,atol=1e-7,rtol=0)

def test_reverse_transfer_and_cached_side_range(tmp_path):
    t,c,port,star=acquisition(tmp_path)
    pair=PairView.create(port,star);gt,gs=geometry(t),pair.geometry
    ranges=((2.,5.5),(1.,4.))
    saved=((-3.,3.),gs.y.bounds)
    side=transfer_acquisition_view(t,port,gt,gs,ranges,new_pair=pair,target_saved=saved)
    assert side[0]==pytest.approx(saved[0])
    assert transfer_acquisition_view(port,t,gs,gt,gs.bounds,old_pair=pair)[0]==pytest.approx(gt.x.bounds)
    # All native pulses remain present after changing views.
    for k,p in enumerate(pair.profiles):
        assert sorted(pair.rows[:,k][pair.rows[:,k]>=0])==list(range(p.shape[1]))

def test_splash_asset_and_metadata():
    from PIL import Image
    root=Path(__file__).resolve().parents[1]
    with Image.open(root/"echodzpro/ui/sonar_symbol.png") as im:
        assert im.mode=="RGBA" and im.width>70 and im.height>60
        assert np.asarray(im)[...,3].max()>200
    source=(root/"echodzpro/ui/splash.py").read_text(encoding="utf-8")
    assert "Diego Zamorano and Andrés Rivera" in source
    assert "University of Chile · 2026" in source and "__version__" in source
    assert "EchoDZPRO.spec" in (root/"Build_Windows.bat").read_text()
    assert "sonar_symbol.png" in (root/"EchoDZPRO.spec").read_text()

def test_sonardzpro_tables():
    import hashlib
    expected = {
        "Thermal": "d99342504f87498bede16322d16f6acb1a8a1575449be4765e07249a59380f7a",
        "SonarDZPRO Seismic": "0c432882912ca01778cd991c3b4068201e3a440098403033c9df966137594d61",
    }
    for name,digest in expected.items():
        assert hashlib.sha256(palette(name).tobytes()).hexdigest()==digest
