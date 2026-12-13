"""Real model execution; synthetic fixtures, no GUI or file-reader claims."""
from dataclasses import FrozenInstanceError
import hashlib
import shutil
import numpy as np
import pytest
from echodzpro.domain import Axis, AxisKind, Modality, NativeCoordinates, Profile, SourceIdentity, TraceKey

S = SourceIdentity(hashlib.sha256(b'original fixture').hexdigest(), 'channel:1')


def make(**overrides):
    data = dict(source=S, modality=Modality.SEISMICS,
                amplitudes=np.array([[1., 2., np.nan], [-999., 0., 6.]], dtype=np.float32),
                record_ids=[9, 12, 44], amplitude_unit='counts',
                sample_axes=[Axis('two_way_time', [0., .125], 'ms', 'record start')],
                trace_axes=[Axis('distance', [0., 7., np.nan], 'm'), Axis('acquisition_time', [1, 2, 3], 's', 'relative to acquisition start')],
                coordinates=NativeCoordinates([11., np.nan, 14.], [21., 22., 23.], x_unit='unknown', y_unit='unknown'),
                valid_mask=[[True, True, False], [False, True, True]])
    data.update(overrides)
    return Profile(**data)


@pytest.mark.parametrize('mode', list(Modality))
def test_shared_modalities(mode):
    p = make(modality=mode)
    assert p.modality == mode and p.shape == (2, 3)
    assert p.amplitudes.dtype == np.float32
    assert p.amplitudes[1, 0] == -999 and not p.valid_mask[1, 0]


def test_file_identity_independent_of_path(tmp_path):
    a, b = tmp_path/'source.dat', tmp_path/'copy.dat'
    a.write_bytes(b'original fixture')
    shutil.copyfile(a, b)
    assert SourceIdentity.from_file(a, stream='channel:1') == S == SourceIdentity.from_file(b, stream='channel:1')
    assert SourceIdentity.from_file(b, stream='channel:2') != S
    b.write_bytes(b'changed')
    assert SourceIdentity.from_file(b, stream='channel:1') != S


@pytest.mark.parametrize('digest', ['x'*64, 'F'*64, '0'*63, None])
def test_bad_source_digest(digest):
    with pytest.raises(ValueError): SourceIdentity(digest, 'channel')


def test_immutable_input_and_outputs():
    a = np.arange(6, dtype='>i2').reshape(2,3)
    ids = np.array([9,12,44]); mask = np.ones_like(a,dtype=bool)
    x = np.array([1.,2.,3.]); sample = np.array([0.,1.])
    p = make(amplitudes=a, record_ids=ids, valid_mask=mask,
             sample_axes=[Axis('two_way_time', sample, 's')],
             coordinates=NativeCoordinates(x, x, x_unit='m', y_unit='m'))
    raw_bytes = a.tobytes(); a[:] = 42; ids[:] = 0; mask[:] = False; x[:] = 0; sample[:] = 0
    assert p.amplitudes.tobytes() == raw_bytes and p.amplitudes.dtype.str == '>i2'
    assert p.record_ids.tolist() == [9,12,44] and p.valid_mask.all()
    assert p.coordinates.x.tolist() == [1,2,3] and p.sample_axes[0].values.tolist() == [0,1]
    for arr in [p.amplitudes, p.record_ids, p.valid_mask, p.coordinates.x, p.sample_axes[0].values]:
        assert not arr.flags.writeable
        with pytest.raises(ValueError): arr.setflags(write=True)
        with pytest.raises(ValueError): arr.flat[0] = 0
        base = arr
        while isinstance(base, np.ndarray):
            with pytest.raises(ValueError): base.setflags(write=True)
            base = base.base
        assert isinstance(base, bytes)
    view = p.amplitudes; view.shape = (6,)
    assert p.amplitudes.shape == (2,3)
    with pytest.raises(FrozenInstanceError): p.amplitude_unit = 'm'


def test_missing_not_zero_or_inferred_sentinel():
    p = make(valid_mask=None)
    assert p.valid_mask.tolist() == [[True, True, False],[True, True, True]]
    assert p.amplitudes[1,0] == -999 and p.amplitudes[1,1] == 0
    p2 = make(amplitudes=[[np.inf, -np.inf, 0], [1, 2, 3]], valid_mask=None)
    assert p2.valid_mask.tolist() == [[False,False,True],[True,True,True]]
    assert np.isposinf(p2.amplitudes[0,0])


def test_missing_coordinates_and_axes_remain_missing():
    p = make(sample_axes=(), trace_axes=(), coordinates=None)
    assert p.coordinates is None and p.sample_axes == p.trace_axes == ()
    q = make()
    assert q.coordinates.crs is None and q.coordinates.z is None
    assert q.coordinates.horizontal_valid.tolist() == [True,False,True]
    assert np.isnan(q.trace_axes[0].values[2])


def test_native_coordinates_not_reprojected_or_inferred():
    c = NativeCoordinates([-73.1,-73.2, np.nan], [-50.8,-50.9,np.nan], x_unit='degree', y_unit='degree', crs=None, z=[12,13,14], z_unit='m')
    p = make(coordinates=c)
    assert p.coordinates.crs is None and p.coordinates.vertical_reference is None
    np.testing.assert_equal(p.coordinates.x, [-73.1,-73.2,np.nan])
    assert p.coordinates.z.tolist() == [12,13,14]


def test_stable_keys_and_trace_association_after_reorder():
    p = make(); keys = [p.key_at(i) for i in range(3)]
    q = p.take_traces([2,0]); assert q.record_ids.tolist() == [44,9]
    assert q.key_at(0) == keys[2] and q.key_at(1) == keys[0]
    assert q.position_of(keys[0]) == 1 and q.position_of(keys[1]) is None
    assert q.position_of(TraceKey(SourceIdentity(S.sha256,'channel:2'),44)) is None
    np.testing.assert_equal(q.amplitudes, p.amplitudes[:,[2,0]])
    np.testing.assert_equal(q.valid_mask, p.valid_mask[:,[2,0]])
    np.testing.assert_equal(q.trace_axes[0].values, [np.nan,0])
    np.testing.assert_equal(q.coordinates.x,[14,11])
    np.testing.assert_equal(q.coordinates.y,[23,21])
    assert q.sample_axes == p.sample_axes
    assert p.record_ids.tolist() == [9,12,44]


@pytest.mark.parametrize('overrides', [
    {'record_ids':[1,1,2]}, {'record_ids':[1,2]}, {'record_ids':[1.,2.,3.]},
    {'record_ids':[1,True,3]}, {'record_ids':[-1,2,3]},
    {'record_ids':np.array([0,1,2**63],dtype=np.uint64)},
    {'record_ids':np.ma.array([1,2,3],mask=[0,1,0])},
    {'amplitudes':np.zeros((0,3))}, {'amplitudes':np.zeros(3)},
    {'amplitudes':np.zeros((2,3),dtype=complex)},
    {'amplitudes':np.ma.array(np.ones((2,3)),mask=False)},
    {'amplitude_unit':''}, {'modality':'Unknown sensor'}, {'modality':'Airborne Radar'},
    {'valid_mask':np.ones((2,3),dtype=int)}, {'valid_mask':np.ones((2,3),dtype=bool)},
    {'valid_mask':np.zeros((1,3),dtype=bool)},
    {'sample_axes':[Axis('distance',[0,2,3],'m')]},
    {'sample_axes':[Axis('two_way_time',[0,0],'ms')]},
    {'sample_axes':[Axis('acquisition_time',[0,1],'s')]},
    {'sample_axes':[Axis('depth',[0,1],'m'),Axis('depth',[0,1],'m')]},
    {'trace_axes':[Axis('two_way_time',[0,1,2],'ms')]},
    {'coordinates':NativeCoordinates([1],[2],x_unit='m',y_unit='m')},
])
def test_invalid_profile_rejected(overrides):
    with pytest.raises((TypeError,ValueError)): make(**overrides)


@pytest.mark.parametrize('args', [('depth',[0,1],'ms'), ('two_way_time',[0,1],'m'), ('depth',[0,np.inf],'m'), ('sample_index',[0.,1.],'1'), ('sample_index',[-1,0],'1')])
def test_invalid_axes(args):
    with pytest.raises(ValueError): Axis(*args)


def test_descending_axis_and_large_integer_time_preserved():
    p = make(sample_axes=[Axis('slant_range', [100, 50], 'm')], trace_axes=[Axis('acquisition_time',np.array([2**53+1,2**53+2,2**53+3],dtype=np.int64),'ns','native epoch')])
    assert p.trace_axes[0].values[0] == 2**53+1
    assert p.sample_axes[0].values.tolist() == [100,50]


@pytest.mark.parametrize('kwargs', [{'z':[1]}, {'z_unit':'m'}, {'vertical_reference':'unknown'}, {'z':[1,2],'z_unit':'m'}, {'x_unit':''}])
def test_invalid_coordinates(kwargs):
    args = {'x_unit':'m','y_unit':'m'}; args.update(kwargs)
    with pytest.raises(ValueError): NativeCoordinates([1],[2],**args)


@pytest.mark.parametrize('positions', [[],[0,0],[-1],[3],[0.2],[True]])
def test_bad_selection(positions):
    with pytest.raises((ValueError,IndexError,TypeError)): make().take_traces(positions)


def test_deterministic_large_synthetic_profile():
    # No benchmark threshold, no claims about real acquisition files.
    a = np.arange(512*2048,dtype=np.float32).reshape(512,2048)
    p = Profile(source=S, modality='Traditional', amplitudes=a, record_ids=np.arange(2048,dtype=np.int64)*2, amplitude_unit='unknown')
    assert p.shape == a.shape and p.amplitudes.tobytes() == a.tobytes()
    assert p.valid_mask.all()
    for i in range(2048): assert p.position_of(p.key_at(i)) == i
    q = p.take_traces([2047,0,512]); np.testing.assert_array_equal(q.amplitudes,a[:,[2047,0,512]])


def test_parity_status_implemented_requirements():
    from echodzpro.inventory import load_inventory
    _, requirements, _ = load_inventory()
    assert {r["id"] for r in requirements if r["estado_python"] == "implementado"} == ({"C03", "C14", "P01", "S01", "S02", "S03"} | {f"F{i:02d}" for i in range(1,15)})


def test_disk_profile_snapshots(tmp_path):
    from echodzpro.domain import Profile, SourceIdentity
    from echodzpro.domain.arrays import FrozenArray

    source = np.arange(100, dtype=">f4").reshape(10, 10)
    samples = source[::-2, 1::2]
    expected = samples.copy()
    valid = np.ones(samples.shape, dtype=bool)
    disk_samples = FrozenArray(samples, ndim=2, kinds="f", directory=tmp_path, block_bytes=12)
    disk_mask = FrozenArray(valid, ndim=2, kinds="b", directory=tmp_path, block_bytes=3)
    profile = Profile(source=SourceIdentity("a"*64, "demo"), modality="Seismics",
                      amplitudes=disk_samples, valid_mask=disk_mask,
                      record_ids=range(5), amplitude_unit="counts")
    source.fill(0)
    valid.fill(False)
    np.testing.assert_array_equal(profile.amplitudes, expected)
    assert profile.amplitudes.dtype == expected.dtype
    assert profile.valid_mask.all()
    assert profile._amplitudes is disk_samples and profile._valid is disk_mask
    with pytest.raises(ValueError):
        profile.amplitudes.setflags(write=True)
