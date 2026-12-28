import numpy as np
import pytest
import os
import hashlib
from pathlib import Path
from echodzpro.domain import Axis, NativeCoordinates, Profile, SourceIdentity
from echodzpro.equidistant import make_equidistant
from echodzpro.readers.io import CancellationToken, Cancelled


def profile(x,mode='Seismics',dtype='float64',mask=None):
    x=np.asarray(x,dtype=float);n=len(x)
    data=np.vstack((np.arange(n),np.arange(n)*10+3,np.arange(n)*100+7)).astype(dtype)
    y=np.where(np.isfinite(x),0.,np.nan)
    return Profile(source=SourceIdentity('a'*64,'input:test'),modality=mode,
        amplitudes=data,valid_mask=np.ones(data.shape,bool) if mask is None else mask,
        record_ids=np.arange(1,n+1),amplitude_unit='count',
        sample_axes=[Axis('two_way_time',np.arange(3.),'ns' if mode!='Seismics' else 'ms')],
        trace_axes=[Axis('acquisition_time',np.arange(n,dtype=float),'s','measured UTC')],
        coordinates=NativeCoordinates(x,y,x_unit='m',y_unit='m',crs='EPSG:32718',
                                      z=np.where(np.isfinite(x),100+x,np.nan),z_unit='m'))


@pytest.mark.parametrize('method',['nearest','linear'])
@pytest.mark.parametrize('modality',['Seismics','GPR','Airborne radar'])
def test_missing_navigation_remains_blank_and_source_unchanged(method,modality):
    p=profile([0,1,2,np.nan,4,5],modality);before=p.amplitudes.copy()
    q=make_equidistant(p,1,method,max_gap_m=50.)
    assert q.profile.shape==(3,6)
    assert q.left.tolist()==[0,1,2,-1,4,5]
    assert not q.profile.valid_mask[:,3].any()
    assert np.isnan(q.profile.coordinates.x[3]) and np.isnan(q.profile.coordinates.y[3])
    assert np.isnan(q.profile.trace_axes[0].values[3])
    np.testing.assert_array_equal(q.profile.amplitudes[:,[0,1,2,4,5]],p.amplitudes[:,[0,1,2,4,5]])
    np.testing.assert_array_equal(p.amplitudes,before)
    assert q.profile.source!=p.source and 'lower bound' in q.note


def test_linear_interpolation_masks_and_coordinates():
    mask=np.ones((3,3),bool);mask[1,1]=False
    p=profile([0,2,4],mask=mask)
    r=make_equidistant(p,1,'linear')
    assert r.left.tolist()==[0,0,1,1,2]
    assert r.right.tolist()==[0,1,1,2,2]
    np.testing.assert_allclose(r.weights,[0,.5,0,.5,0])
    np.testing.assert_allclose(r.profile.amplitudes[0],[0,.5,1,1.5,2])
    assert not r.profile.valid_mask[1,1:4].any()
    np.testing.assert_allclose(r.profile.coordinates.x,np.arange(5))
    np.testing.assert_allclose(r.profile.coordinates.z,100+np.arange(5))
    np.testing.assert_allclose(r.profile.trace_axes[1].values,np.arange(5)/2)
    assert 'interpolated' in r.profile.trace_axes[1].reference


def test_nearest_preserves_large_integer_and_actual_coordinates():
    p=profile([0,2,4],dtype='int64')
    data=np.array([[2**53+1,2**53+3,2**53+5],[3,4,5],[6,7,8]],dtype=np.int64)
    r=make_equidistant(p,1,'nearest',data=data)
    assert r.profile.amplitudes.dtype==np.int64
    np.testing.assert_array_equal(r.profile.amplitudes[0],data[0,[0,0,1,1,2]])
    np.testing.assert_array_equal(r.profile.coordinates.x,[0,0,2,2,4])
    assert 'approximate' in r.note
    with pytest.raises(ValueError,match='precision'):
        make_equidistant(p,1,'linear',data=data)


def test_float64_not_truncated_and_midnight_time_is_not_invented():
    p=profile([0,2,4])
    p=Profile(source=p.source,modality=p.modality,amplitudes=p.amplitudes,
              valid_mask=p.valid_mask,record_ids=p.record_ids,amplitude_unit=p.amplitude_unit,
              sample_axes=p.sample_axes,coordinates=p.coordinates,
              trace_axes=[Axis('acquisition_time',[86399.,0.,1.],'s','UTC seconds of day')])
    data=np.full(p.shape,1.0000000001,dtype=np.float64)
    for method in ('nearest','linear'):
        r=make_equidistant(p,1,method,data=data)
        assert r.profile.amplitudes.dtype==np.float64
        np.testing.assert_array_equal(r.profile.amplitudes,np.full((3,5),1.0000000001))
    t=r.profile.trace_axes[1].values
    assert t[0]==86399 and np.isnan(t[1]) and t[2]==0 and t[3]==.5 and t[4]==1


def test_leading_trailing_and_unverified_jumps_are_nodata():
    p=profile([np.nan,0,1,3,4,np.nan])
    q=make_equidistant(p,.5,'linear',max_gap_m=1.5)
    assert q.left[0]==q.left[-1]==-1
    assert np.isnan(q.nominal_distance[[0,-1]]).all()
    inside=(q.nominal_distance>1)&(q.nominal_distance<3)
    assert inside.any() and (q.left[inside]==-1).all()
    assert not q.profile.valid_mask[:,inside].any()


def test_short_or_zero_gap_keeps_blank_separator():
    for values in ([0,1,np.nan,1.1,2],[0,1,np.nan,1,2]):
        q=make_equidistant(profile(values),2,'nearest')
        assert (q.left<0).any() and (~q.profile.valid_mask.any(axis=0)).any()


def test_missing_crs_budget_and_cancellation(tmp_path):
    p=profile([0,1,2])
    with pytest.raises(ValueError,match='budget'):make_equidistant(p,.001,'linear',budget=100)
    with pytest.raises(ValueError,match='positive'):make_equidistant(p,0,'linear')
    token=CancellationToken();token.cancel()
    with pytest.raises(Cancelled):make_equidistant(p,1,'nearest',token=token)
    q=make_equidistant(p,.5,'linear',cache_directory=tmp_path)
    assert q.profile.shape==(3,5) and not q.profile.amplitudes.flags.writeable


def test_geographic_crs_and_gap_interpolation():
    p=profile([0,1,2,3])
    coords=NativeCoordinates([-73.,-72.99999,np.nan,-72.99997],[-50.,-50.,np.nan,-50.],
                             x_unit='deg',y_unit='deg',crs='EPSG:4326')
    p=Profile(source=p.source,modality=p.modality,amplitudes=p.amplitudes,
              valid_mask=p.valid_mask,record_ids=p.record_ids,amplitude_unit=p.amplitude_unit,
              sample_axes=p.sample_axes,coordinates=coords)
    q=make_equidistant(p,.5,'linear')
    assert q.profile.coordinates.crs=='EPSG:4326'
    assert (q.left<0).any() and np.isnan(q.profile.coordinates.x[q.left<0]).all()
    assert np.isfinite(q.profile.coordinates.x[q.left>=0]).all()
    with pytest.raises(ValueError,match='conflicts'):
        make_equidistant(p,1,'linear',source_crs='EPSG:4269')
    unknown=Profile(source=p.source,modality=p.modality,amplitudes=p.amplitudes,
        valid_mask=p.valid_mask,record_ids=p.record_ids,amplitude_unit=p.amplitude_unit,
        sample_axes=p.sample_axes,coordinates=NativeCoordinates(coords.x,coords.y,x_unit='deg',y_unit='deg'))
    with pytest.raises(ValueError,match='geographic CRS'):make_equidistant(unknown,1,'linear')


def test_product_identity_changes_when_navigation_changes():
    a=profile([0,1,2]);b=profile([100,101,102])
    assert a.source==b.source
    x=make_equidistant(a,1,'nearest');y=make_equidistant(b,1,'nearest')
    np.testing.assert_array_equal(x.profile.amplitudes,y.profile.amplitudes)
    assert x.profile.source!=y.profile.source


@pytest.mark.skipif(not os.getenv('ECHODZPRO_EQUI_TXT'),reason='Real seismic source not configured')
def test_real_todos_los_santos_subset_and_interpolation(tmp_path):
    from echodzpro.readers.bubbles_txt import import_bubbles_txt
    path=Path(os.environ['ECHODZPRO_EQUI_TXT'])
    def digest():
        with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
    before=digest();p=import_bubbles_txt(path,cache_directory=tmp_path).project.entries[0].profile
    near=make_equidistant(p,2.,'nearest',source_crs='EPSG:4326',cache_directory=tmp_path)
    linear=make_equidistant(p,2.,'linear',source_crs='EPSG:4326',cache_directory=tmp_path)
    assert 1<near.profile.shape[1]<p.shape[1] and near.profile.shape==linear.profile.shape
    for j in np.flatnonzero(near.left>=0):
        np.testing.assert_array_equal(near.profile.valid_mask[:,j],p.valid_mask[:,near.left[j]])
        np.testing.assert_array_equal(near.profile.amplitudes[:,j][near.profile.valid_mask[:,j]],
                                      p.amplitudes[:,near.left[j]][near.profile.valid_mask[:,j]])
    assert linear.profile.amplitudes.dtype==np.float64
    assert before==digest()
