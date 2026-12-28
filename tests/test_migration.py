import json
import numpy as np
import pytest
from echodzpro import migration as m, spatial
from echodzpro.processing import Stack
from echodzpro.projects.cut import subset
from test_viewer import profile


@pytest.mark.parametrize("model,offset",[("zero",0),("absolute",24),("relative",24)])
@pytest.mark.parametrize("method",["stack","kirchhoff"])
def test_focus(model,offset,method):
    x=np.arange(-60.,61.,2.)
    t=np.arange(401)*.00125
    v=1680.
    tt=(np.hypot(100,x-offset/2)+np.hypot(100,x+offset/2))/v
    if model=="relative":tt-=offset/v
    q=(t[:,None]-tt)/.00375
    raw=(1-2*q*q)*np.exp(-q*q)
    raw.setflags(write=False)
    y=m.migrate(raw,.00125,x,np.ones(len(x),int),velocity=v,aperture=60,
                model=model,method=method,offset=offset)
    r,c=np.unravel_index(np.nanargmax(y),y.shape)
    assert abs(x[c])<=4 and abs(t[r]-tt[30])<.00375


@pytest.mark.parametrize("method",[m.STACK,m.KIRCHHOFF])
def test_grid(method):
    mask=np.ones((96,262),bool)
    mask[20:30,95]=False
    p=profile(shape=mask.shape,mask=mask)
    before=p.amplitudes.copy()
    options=(1500,3,2,0,0,45,1,.5)
    stack=Stack().add("Gain",2).add(method,options)
    stack.validate_profile(p)
    stack=Stack.load(json.loads(json.dumps(stack.dump())))
    rows,cols=np.arange(96),np.arange(262)
    full=spatial.grid(stack,p,rows,cols)
    assert np.isnan(full[20:30,95]).all()
    selected=np.array([96,90,248,0,261,120])
    np.testing.assert_equal(spatial.grid(stack,p,rows[::5],selected),full[::5,selected])
    post=stack.add(spatial.MEAN,(4,))
    expected=spatial.apply(spatial.MEAN,(4,),4000,full)
    np.testing.assert_equal(spatial.grid(post,p,rows,selected),expected[:,selected])
    cropped=subset(p,list(map(int,p.record_ids[92:102])),stack)
    np.testing.assert_equal(cropped.amplitudes,full[:,92:102])
    hidden=stack.properties(2,visible=False)
    np.testing.assert_equal(spatial.grid(hidden,p,rows,cols),np.where(mask,2*before,np.nan))
    np.testing.assert_equal(p.amplitudes,before)


def test_missing_geometry_and_cancellation():
    p=profile()
    with pytest.raises(ValueError,match="nominal"):
        m.geometry(p,(1480,4,1,0,0,0,0,0))
    def cancel(progress):
        raise InterruptedError
    with pytest.raises(InterruptedError):
        m.migrate(p.amplitudes,.001,np.arange(12),np.ones(12,int),velocity=1500,
                  aperture=4,method="stack",model="zero",offset=0,progress=cancel)


def test_migration_partial_segments():
    x=np.arange(11.)
    seg=np.array([1]*4+[0]+[2]*4+[3]*2)
    a=np.ones((128,len(x)))
    a[:,5:]=10
    a[45,1]=np.nan
    y=m.migrate(a,.001,x,seg,velocity=1500,aperture=20,method="stack",model="zero",offset=0)
    np.testing.assert_equal(a,y)

def test_experimental_double_precision_and_limits():
    rng=np.random.default_rng(258)
    a=rng.normal(size=(128,9)).astype(np.float32)
    t=np.arange(128)/8000
    x=np.arange(9)*.5
    options=dict(velocity=1480,aperture=3,method="experimental",model="zero",offset=0)
    result=m.migrate(a,.000125,x,np.ones(9,int),**options)
    traces=[np.interp(np.hypot(t,2*(xi-x[4])/1480),t,a[:,i],right=np.nan)
            for i,xi in enumerate(x)]
    np.testing.assert_equal(result[:,4],np.nanmean(traces,axis=0).astype(np.float32))
    with pytest.raises(ValueError):
        m.migrate(a,.000125,x,np.ones(9,int),angle=25,**options)

@pytest.mark.parametrize("model,offset", [("zero", 0.), ("absolute", 20.), ("relative", 20.)])
@pytest.mark.parametrize("antialias", [False, True])
def test_kirchhoff_focus_with_nonzero_origin(model, offset, antialias):
    """Independent point diffractor travel times, including acquisition delay."""
    x = np.arange(-50., 51., 2.)
    velocity, depth, dt, origin = 1500., 75., .0005, .04
    t = origin + np.arange(500)*dt
    arrival = (np.hypot(depth, x-offset/2) + np.hypot(depth, x+offset/2))/velocity
    if model == "relative":
        arrival -= offset/velocity
    q = (t[:, None]-arrival)/.002
    data = (1-2*q*q)*np.exp(-q*q)
    result = m.migrate(data, dt, x, np.ones(len(x), dtype=int), velocity=velocity,
                       aperture=40., method="kirchhoff", model=model, offset=offset,
                       origin=origin, antialias=antialias)
    r, c = np.unravel_index(np.nanargmax(result), result.shape)
    assert abs(x[c]) <= 2.
    assert abs(t[r]-arrival[len(x)//2]) <= .001


def test_seismic_migration_does_not_cross_known_gps_gap_with_nominal_spacing():
    from echodzpro.domain import Axis, NativeCoordinates, Profile, SourceIdentity
    coords = NativeCoordinates([0., 1., 2., np.nan, 4., 5., 6.],
                               [0., 0., 0., np.nan, 0., 0., 0.], x_unit="m", y_unit="m")
    p = Profile(source=SourceIdentity("a"*64, "test"), modality="Seismics",
                amplitudes=np.ones((64, 7)), record_ids=np.arange(7),
                amplitude_unit="counts", coordinates=coords,
                sample_axes=[Axis("two_way_time", np.arange(64)*.125, "ms")])
    x, segments, _, _ = m.geometry(p, (1500., 10., 2., 0., 0., 0., 0., 1.))
    np.testing.assert_equal(segments, [1, 1, 1, 2, 3, 3, 3])
    assert x[4]-x[2] == 2.

@pytest.mark.parametrize("coordinates", ["none", "missing"])
def test_seismic_nominal_spacing_without_gps_remains_usable(coordinates):
    from echodzpro.domain import Axis, NativeCoordinates, Profile, SourceIdentity
    c = None if coordinates == "none" else NativeCoordinates(
        np.full(7, np.nan), np.full(7, np.nan), x_unit="m", y_unit="m")
    p = Profile(source=SourceIdentity("a"*64, "test"), modality="Seismics",
                amplitudes=np.ones((64, 7)), record_ids=np.arange(7),
                amplitude_unit="counts", coordinates=c,
                sample_axes=[Axis("two_way_time", np.arange(64)*.125, "ms")])
    _, segments, _, _ = m.geometry(p, (1500., 10., 2., 0., 0., 0., 0., 1.))
    np.testing.assert_equal(segments, np.ones(7))
