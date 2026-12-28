import numpy as np
import pytest
from scipy.optimize import minimize_scalar

from echodzpro.airborne_migration import AIR_VELOCITY, _path_time, airborne_migration, geometry
from echodzpro.domain import Axis, Profile, SourceIdentity
from echodzpro.readers.io import CancellationToken, Cancelled


def profile(crop=0):
    x=np.arange(-8.,9.)
    time=np.arange(350,dtype=float)*2.+40.
    v,h,z,surface=.168,15.,8.4,100.
    def path(d):
        r=minimize_scalar(lambda q: np.hypot(q,h)/AIR_VELOCITY + np.hypot(abs(d)-q,z)/v,
                          bounds=(0,abs(d)), method='bounded')
        return r.fun if d else h/AIR_VELOCITY + z/v
    arrival=np.array([surface+2*(path(d)-h/AIR_VELOCITY) for d in x])
    u=(time[:,None]-arrival)/4.
    a=(1-2*u*u)*np.exp(-u*u)
    a[300:,3]=np.nan
    p=Profile(source=SourceIdentity('a'*64,'air:synthetic'),modality='Airborne radar',
              amplitudes=a[crop:],record_ids=np.arange(len(x)),amplitude_unit='counts',
              sample_axes=[Axis('two_way_time',time[crop:],'ns')],
              trace_axes=[Axis('distance',x-x[0],'m')])
    return p,np.full(len(x),surface),dict(ice_velocity=v,height_m=h,aperture_m=8.,max_gap_m=2.)


def test_two_medium_fermat_and_limit():
    for d in (0.,1.,10.,40.):
        h,z,v=15.,8.4,.168
        if d:
            expected=minimize_scalar(lambda q: np.hypot(q,h)/AIR_VELOCITY + np.hypot(d-q,z)/v,
                                     bounds=(0,d),method='bounded').fun
        else: expected=h/AIR_VELOCITY+z/v
        assert _path_time(d,np.array([z]),h,v)[0] == pytest.approx(expected,abs=1e-8)
        assert _path_time(d,np.array([z]),0.,v)[0] == pytest.approx(np.hypot(d,z)/v)


def test_focus_and_original_time_after_vertical_crop():
    p,surface,params=profile()
    cropped,s2,_=profile(40)
    original=p.amplitudes.copy()
    out=airborne_migration(p,p.amplitudes,surface,**params)
    out2=airborne_migration(cropped,cropped.amplitudes,s2,**params)
    i,j=np.unravel_index(np.nanargmax(out),out.shape)
    i2,j2=np.unravel_index(np.nanargmax(out2),out2.shape)
    assert j==j2==8
    assert p.sample_axes[0].values[i] == cropped.sample_axes[0].values[i2] == 200.
    assert np.isnan(out[300:,3]).all()
    np.testing.assert_equal(p.amplitudes,original)


def test_surface_gaps_cancel_and_budget():
    p,surface,params=profile()
    surface[8]=np.nan
    out=airborne_migration(p,p.amplitudes,surface,**params)
    assert np.isnan(out[:,8]).all()
    token=CancellationToken(); token.cancel()
    with pytest.raises(Cancelled): airborne_migration(p,p.amplitudes,surface,**params,check=token.check)
    with pytest.raises(ValueError, match='surface time'):
        geometry(p, 100., **params)
    with pytest.raises(ValueError, match='ice velocity'):
        geometry(p,surface,**{**params,'ice_velocity':1.})


def test_reflex_delays_must_be_verified():
    import struct
    p,surface,params=profile()
    headers=bytearray(154*p.shape[1])
    struct.pack_into('<f',headers,34,2.5)
    delayed=Profile(source=SourceIdentity('b'*64,'air:reflex:00'),modality='Airborne radar',
                    amplitudes=p.amplitudes,record_ids=p.record_ids,amplitude_unit='counts',
                    sample_axes=p.sample_axes,trace_axes=p.trace_axes,
                    trace_headers=bytes(headers),companion_sha256='c'*64)
    with pytest.raises(ValueError,match='per-trace delay'):
        geometry(delayed,surface,**params)
