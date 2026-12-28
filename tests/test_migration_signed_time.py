import numpy as np
import pytest
from echodzpro.migration import migrate


@pytest.mark.parametrize('method',['stack','kirchhoff'])
@pytest.mark.parametrize('antialias',[False,True])
def test_signed_origin_equals_physical_crop(method,antialias):
    dt=.001; x=np.arange(7,dtype=float); origin=-.002
    time=origin+np.arange(90)*dt
    data=np.zeros((90,7),float)
    for j in range(7):
        travel=np.hypot(.04,2*(x[j]-3)/1500)
        data[:,j]=np.exp(-((time-travel)/.002)**2)
    data[:2]=9999
    data[12:16,2]=np.nan
    seg=np.array([1,1,1,1,1,1,1])
    kw=dict(velocity=1500,aperture=4,method=method,model='zero',offset=0,antialias=antialias)
    with pytest.raises(ValueError):migrate(data,dt,x,seg,origin=origin,**kw)
    out=migrate(data,dt,x,seg,origin=origin,allow_negative_origin=True,**kw)
    ref=migrate(data[2:],dt,x,seg,origin=0,**kw)
    assert np.isnan(out[:2]).all()
    np.testing.assert_allclose(out[2:],ref,equal_nan=True,atol=1e-6)
    assert np.isnan(out[12:16,2]).all()


def test_negative_unaligned_origin_and_isolated_segment():
    a=np.ones((8,4));seg=np.array([1,1,1,0]);x=np.arange(4.)
    out=migrate(a,.001,x,seg,velocity=1500,aperture=2,method='stack',
                model='zero',offset=0,origin=-.0015,allow_negative_origin=True)
    assert np.isnan(out[:2]).all()
    np.testing.assert_equal(out[2:,3],1.)


def test_signed_recipe_persistence_and_geometry():
    from echodzpro.processing import Stack
    from echodzpro import migration,spatial
    from echodzpro.domain import NativeCoordinates
    from test_segy_delay_model import profile
    p=profile(segy_delays_ms=[-7,-5,-3],segy_native_samples=5,
              coordinates=NativeCoordinates([0,.00001,.00002],[0,0,0],x_unit='deg',y_unit='deg'))
    params=(1500,10,10,0,0,0,0,0,4326)
    stack=Stack().add(migration.SIGNED_STACK,params)
    stack.validate_profile(p)
    restored=Stack.load(stack.dump());assert restored==stack
    out=spatial.grid(restored,p,np.arange(10),np.arange(3))
    assert np.isnan(out[:7]).all()
    with pytest.raises(ValueError):
        Stack().add(migration.SIGNED_STACK,(*params[:8],0)).validate_profile(p)
    with pytest.raises(ValueError,match='coordinate reference'):
        Stack().add(migration.SIGNED_STACK,(*params[:7],1,0)).validate_profile(p)
