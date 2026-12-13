"""Full acquisition checks against frozen Dickson references."""
import hashlib
import os
from pathlib import Path
import numpy as np
import pytest
from scipy.io import loadmat
from echodzpro import gains
from echodzpro.readers.bubbles_txt import read_bubbles_txt
from echodzpro.readers.seismic_extended import read_extended


def test_independent_point_reflector_and_bandpass():
    from echodzpro.seismic_diagnostics import fit_hyperbola
    from echodzpro import filters1d
    # Two-way propagation to a point 75 m below a zero-offset survey.
    offset = np.array([0.,-85.,-60.,-20.,20.,60.,85.])
    time_s = 2*np.hypot(offset,75.)/1500.
    fit = fit_hyperbola(np.c_[offset,time_s],(1000,2500),0,"zero",1/8000,True)
    assert abs(fit["velocity"]-1500) < .1
    assert fit["rmse_ms"] < .01
    t = np.arange(8000)/8000
    tones = np.cos(2*np.pi*t[:,None]*[40,400,1200])
    out = filters1d.apply("FFT Band-pass",(100,700,10),8000,tones)
    gain = np.linalg.norm(out[800:-800],axis=0)/np.linalg.norm(tones[800:-800],axis=0)
    np.testing.assert_allclose(gain,[0,1,0],atol=.01)
    assert np.corrcoef(tones[800:-800,1],out[800:-800,1])[0,1] > .999


@pytest.mark.parametrize("suffix", [".txt", ".SGY", ".bin"])
def test_dickson_full(suffix):
    if not os.getenv("ECHODZPRO_DICKSON_REFERENCE"):
        pytest.skip("Requires Dickson reference029 and local acquisitions")
    root = Path(os.environ["ECHODZPRO_DICKSON_REFERENCE"])
    directory = Path(os.environ["ECHODZPRO_TEST_TXT"]).parent
    manifest = {}
    for line in (root / "inputs.sha256").read_text().splitlines():
        digest, name = line.split(maxsplit=1)
        manifest[name] = digest.lower()
    def verify(path):
        with path.open("rb") as f:
            assert hashlib.file_digest(f, "sha256").hexdigest() == manifest[path.name]
    path, = directory.glob("*" + suffix)
    verify(path)
    if suffix == ".txt":
        p = read_bubbles_txt(path).profile
        ref = loadmat(root / "dickson.mat")
        np.testing.assert_array_equal(p.amplitudes, ref["samples"])
        np.testing.assert_array_equal(p.record_ids, ref["ids"].ravel())
        np.testing.assert_array_equal(gains.apply("AGC-Gain", (10,3), 8000, p.amplitudes), ref["g"])
        np.testing.assert_array_equal(p.amplitudes, ref["samples"])
    elif suffix == ".SGY":
        p = read_extended(path, crs="EPSG:32718")
        ref = loadmat(root / "sgy.mat")
        np.testing.assert_array_equal(p.amplitudes, ref["x"])
        np.testing.assert_array_equal(np.c_[p.coordinates.x, p.coordinates.y], ref["xy"])
    else:
        csv, = directory.glob("*_UTM.csv")
        verify(csv)
        p = read_extended(path, samples_per_trace=7920, sample_rate_hz=8000,
                          csv_path=csv, crs="EPSG:32718")
        values = np.memmap(path, mode="r", dtype="<f4").reshape(8287,7920)
        for start in range(0,8287,128):
            np.testing.assert_array_equal(p.amplitudes[:,start:start+128], values[start:start+128].T)
        c = p.coordinates
        assert c.crs == "EPSG:32718"
        np.testing.assert_array_equal(np.c_[c.x,c.y,c.z,np.arange(1,8288)], np.loadtxt(csv,delimiter=","))
        verify(csv)
    verify(path)


@pytest.mark.parametrize("stamp,reverse", [("14-25-39",True),("14-31-04",False),("14-43-52",False)])
def test_reflex_relation(stamp, reverse):
    from pyproj import Transformer
    from echodzpro.readers.seismic_extended import reflex_info
    if not os.getenv("ECHODZPRO_REFLEX_DIRECTORY"):
        pytest.skip("Requires local paired Bubbles and ReflexW files")
    folder = Path(os.environ["ECHODZPRO_REFLEX_DIRECTORY"])
    def one(suffix):
        file, = folder.glob("*" + stamp + suffix)
        return file
    paths = [one(s) for s in (".DAT",".PAR",".bin","_LatLon.csv","_UTM.csv")]
    def hashes():
        result = []
        for path in paths:
            with path.open("rb") as stream:
                result.append(hashlib.file_digest(stream,"sha256").digest())
        return result
    before = hashes()
    dat, _, binary, ll, utm = paths
    info = reflex_info(dat)
    ns, nt = info["ns"], info["nt"]
    assert info["dtype"] == "<f4"
    assert info["dt"] == pytest.approx(.125)
    raw = np.memmap(binary,mode="r",dtype="<f4").reshape(nt,ns)
    profile = read_extended(dat,csv_path="")
    # Diagnostic relation only. Never apply it as a calibration to either source.
    aligned = raw[::-1] if reverse else raw
    assert not np.array_equal(raw, raw[::-1])
    for start in range(0,nt,128):
        block = aligned[start:start+128]
        np.testing.assert_array_equal(profile.amplitudes[:,start:start+128].T,
                                      block.view(">i4").astype("<f4"))
    geo = np.loadtxt(ll,delimiter=",")
    projected = np.loadtxt(utm,delimiter=",")
    np.testing.assert_array_equal(geo[:,2:],projected[:,2:])
    np.testing.assert_array_equal(geo[:,3],np.arange(1,nt+1))
    x,y = Transformer.from_crs(4326,32718,always_xy=True).transform(geo[:,1],geo[:,0])
    error = np.hypot(x-projected[:,0],y-projected[:,1])
    assert error.max() < .01
    assert before == hashes()
    print(stamp, nt, ns, reverse, error.max())

@pytest.mark.parametrize("stamp,start", [("14-25-39",11166), ("14-43-52",12504)])
def test_reflex_overlap_clock_independent(stamp, start):
    """Locate each short BIN independently of CSV, then check both GPS exports."""
    directory = os.getenv("ECHODZPRO_REFLEX_DIRECTORY")
    if not directory:
        pytest.skip("Requires paired Dickson exports and long Bubbles profile")
    folder = Path(directory)
    def one(time, suffix):
        path, = folder.glob("*"+time+suffix)
        return path
    def fingerprints():
        result = {}
        for time in ("14-31-04", stamp):
            for suffix in (".bin", "_UTM.csv", "_LatLon.csv"):
                path = one(time,suffix)
                with path.open("rb") as stream:
                    result[path] = hashlib.file_digest(stream,"sha256").hexdigest()
        return result
    before = fingerprints()
    def samples(time):
        return np.memmap(one(time,".bin"),mode="r",dtype="<f4").reshape(-1,3920)
    merged, short = samples("14-31-04"), samples(stamp)
    assert merged.shape == (13639,3920) and short.shape == (669,3920)
    # Every retained trace must have exactly one match, without assuming order.
    index = {}
    for i, trace in enumerate(merged):
        index.setdefault(hashlib.sha256(trace).digest(), []).append(i)
    hits = [index.get(hashlib.sha256(trace).digest(), []) for trace in short]
    assert hits[0] == []
    assert hits[1:] == [[i] for i in range(start+1, start+669)]
    section = merged[start:start+669]
    np.testing.assert_array_equal(short[1:].view("<u4"), section[1:].view("<u4"))
    assert np.ptp(short[0]) == np.ptp(section[0]) == 0
    assert short[0,0] != section[0,0]
    for suffix in ("_LatLon.csv","_UTM.csv"):
        long_xyz = np.loadtxt(one("14-31-04",suffix), delimiter=",")[:, :3]
        xyz = np.loadtxt(one(stamp,suffix), delimiter=",")[:, :3]
        starts = np.flatnonzero(np.all(long_xyz == xyz[0],axis=1))
        assert [i for i in starts if np.array_equal(long_xyz[i:i+669],xyz)] == [start]
        assert np.count_nonzero(np.all(long_xyz[start:start+669] == xyz[::-1],axis=1)) == 1
    assert fingerprints() == before
