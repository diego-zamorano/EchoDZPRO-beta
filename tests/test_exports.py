import io,json,zipfile
from xml.etree import ElementTree as ET
import numpy as np
import pytest
from PIL import Image
import rasterio,shapefile
from echodzpro.domain import Profile,SourceIdentity,NativeCoordinates,Axis,AxisKind,Modality
from echodzpro.domain.profile import PingDepth
from echodzpro.picking import PickingCatalog,Pick
from echodzpro.exports import project_sidevu,export_plan,export_profile_png,export_track,manual_depth
from echodzpro.readers import CancellationToken,Cancelled
from echodzpro.projects.storage import fingerprint

def profile(beam=2,crs='EPSG:32618',missing=False):
    x=500000+np.arange(5,dtype=float);y=np.full(5,5000000.)
    if missing:x[2]=np.nan
    p=Profile(source=SourceIdentity('a'*64,f'rsd:20:{beam}'),modality=Modality.SIDEVU if beam in (2,3) else Modality.TRADITIONAL,amplitudes=np.tile(np.arange(6,dtype=np.uint16)[:,None],(1,5)),record_ids=np.arange(5)+20,amplitude_unit='unsigned 16-bit counts',coordinates=NativeCoordinates(x,y,x_unit='m',y_unit='m',crs=crs),trace_axes=[Axis(AxisKind.ACQUISITION_TIME,np.arange(5),'s')],ping_depth=PingDepth([0]*5,[5]*5,[6]*5,[3]*5))
    return p
@pytest.mark.parametrize('beam,sign',[(2,1),(3,-1)])
def test_project_known_geometry(beam,sign):
    p=profile(beam);before=fingerprint(p)
    plan=project_sidevu(p,target_crs='EPSG:32618',resolution=1)
    rows,cols=np.where(np.isfinite(plan.data));x,y=rasterio.transform.xy(plan.transform,rows,cols)
    assert np.all((np.asarray(y)-5000000)*sign>0)
    assert set(plan.data[np.isfinite(plan.data)])=={4,5}
    assert np.isnan(plan.data).any() and fingerprint(p)==before

@pytest.mark.parametrize("beam,sign",[(2,1),(3,-1)])
def test_depth_grid(tmp_path,beam,sign):
    from rasterio.transform import from_origin
    import hashlib
    depth=tmp_path/"depth.tif"
    values=np.full((12,6),3.,np.float32)
    values[:,2]=-9999
    values[:,4]=4.
    with rasterio.open(depth,"w",driver="GTiff",count=1,width=6,height=12,
                       transform=from_origin(500000,5000006,1,1),crs="EPSG:32618",
                       nodata=-9999,dtype="float32") as dst:
        dst.write(values,1)
        dst.set_band_unit(1,"m")
    p=profile(beam)
    with pytest.raises(ValueError,match="DEPTH_REFERENCE"):
        project_sidevu(p,target_crs="EPSG:32618",resolution=1,depth_grid=depth)
    with rasterio.open(depth,"r+") as dst:
        dst.update_tags(DEPTH_REFERENCE="TRANSDUCER")
    with pytest.raises(ValueError,match="projected CRS"):
        project_sidevu(p,target_crs="EPSG:32617",resolution=1,depth_grid=depth)
    plan=project_sidevu(p,target_crs="EPSG:32618",resolution=1,depth_grid=depth)
    assert plan.info["pings_used"]==4
    assert plan.info["depth_source"]==hashlib.sha256(depth.read_bytes()).hexdigest()
    out=export_plan(plan,tmp_path/"result.tif")
    with rasterio.open(out) as ds:
        assert np.isfinite(ds.read(1)).sum()==15
        for col,expected in [(0,[3,3,4,5]),(4,[4,4,5,np.nan]),(2,[np.nan]*4)]:
            samples=[ds.read(1)[ds.index(500000+col,5000000+sign*g)] for g in (.5,1.5,2.5,3.5)]
            np.testing.assert_equal(samples,expected)
        np.testing.assert_equal(ds.read_masks(1)>0,np.isfinite(plan.data))


def test_manual_depth():
    p=profile();q=profile(1);cat=PickingCatalog(q).edit_bottom([(q.key_at(1),Pick(2)),(q.key_at(3),Pick(2))])
    np.testing.assert_equal(manual_depth(p,cat),[np.nan,2,np.nan,2,np.nan])
    plan=project_sidevu(p,target_crs='EPSG:32618',catalog=cat,resolution=1)
    assert plan.info['pings_used']==2

def test_selected_horizon_for_sidevu():
    p=profile(); q=profile(1)
    cat=PickingCatalog(q).edit_bottom([(q.key_at(i),Pick(3)) for i in range(5)])
    cat=cat.add('Alternate bottom').edit(2,[(q.key_at(i),Pick(2)) for i in (1,3)])
    np.testing.assert_equal(manual_depth(p,cat,2),[np.nan,2,np.nan,2,np.nan])
    plan=project_sidevu(p,target_crs='EPSG:32618',catalog=cat,horizon_id=2,resolution=1)
    assert plan.info['pings_used']==2
    assert plan.info['depth_horizon_id']==2 and plan.info['depth_horizon_name']=='Alternate bottom'
    assert plan.info['depth_method']=='P2 exact unique clock match'

def test_picking_nearest_clock_keeps_gaps_and_tolerance():
    p=profile(); original=profile(1)
    q=Profile(source=original.source,modality=original.modality,amplitudes=original.amplitudes,
              record_ids=original.record_ids,amplitude_unit=original.amplitude_unit,
              coordinates=original.coordinates,ping_depth=original.ping_depth,
              trace_axes=[Axis(AxisKind.ACQUISITION_TIME,[.02,1.02,2.02,3.02,4.02],'s')])
    cat=PickingCatalog(q).edit_bottom([(q.key_at(i),Pick(2)) for i in (0,2,4)])
    np.testing.assert_equal(manual_depth(p,cat,tolerance_ms=40),[2,np.nan,2,np.nan,2])
    np.testing.assert_equal(manual_depth(p,cat,tolerance_ms=10),[np.nan]*5)
    with pytest.raises(ValueError):manual_depth(p,cat,tolerance_ms=-1)

def test_crs_budget_cancel():
    p=profile(crs=None)
    with pytest.raises(ValueError,match='Source CRS unknown'):project_sidevu(p,target_crs='EPSG:32618')
    with pytest.raises(ValueError,match='projected metre'):project_sidevu(p,target_crs='EPSG:4326',source_crs='EPSG:32618')
    with pytest.raises(ValueError,match='pixels'):project_sidevu(p,target_crs='EPSG:32618',source_crs='EPSG:32618',max_pixels=1)
    t=CancellationToken();t.cancel()
    with pytest.raises(Cancelled):project_sidevu(p,target_crs='EPSG:32618',token=t)

def test_export_roundtrip(tmp_path):
    p=profile();plan=project_sidevu(p,target_crs='EPSG:32618',resolution=1)
    for ext in ['png','tif','kmz']:
        path=export_plan(plan,tmp_path/f'plan.{ext}')
        if ext=='png':
            with Image.open(path) as im:
                assert im.mode=='RGBA';np.testing.assert_equal(np.array(im)[:,:,3]>0,np.isfinite(plan.data));assert json.loads(im.info['EchoDZPRO'])['stream']==p.source.stream
        elif ext=='tif':
            with rasterio.open(path) as ds:
                assert ds.crs.to_epsg()==32618 and ds.transform==plan.transform
                np.testing.assert_equal(ds.read(1),plan.data);np.testing.assert_equal(ds.read_masks(1)>0,np.isfinite(plan.data))
        else:
            with zipfile.ZipFile(path) as z:
                assert z.testzip() is None;root=ET.fromstring(z.read('doc.kml'));assert root.find('.//{*}GroundOverlay') is not None
                im=Image.open(io.BytesIO(z.read('plan.png')));assert im.mode=='RGBA' and np.array(im)[:,:,3].max()==255
    assert len(list(tmp_path.iterdir()))==3

def test_track_roundtrip(tmp_path):
    p=profile(crs=None,missing=True)
    path=export_track(p,tmp_path/'gps.zip')
    with zipfile.ZipFile(path) as z:
        assert 'track.prj' not in z.namelist();assert json.loads(z.read('metadata.json'))['output_crs'] is None
        r=shapefile.Reader(shp=io.BytesIO(z.read('pings.shp')),shx=io.BytesIO(z.read('pings.shx')),dbf=io.BytesIO(z.read('pings.dbf')))
        assert [v[0] for v in r.records()]==['20','21','23','24']
        r=shapefile.Reader(shp=io.BytesIO(z.read('track.shp')),shx=io.BytesIO(z.read('track.shx')),dbf=io.BytesIO(z.read('track.dbf')));assert len(r)==2
    with pytest.raises(ValueError):export_track(p,tmp_path/'gps.kmz')
    with zipfile.ZipFile(export_track(p,tmp_path/'gps.kmz',source_crs='EPSG:32618')) as z:
        root=ET.fromstring(z.read('doc.kml'));assert len(root.findall('.//{*}LineString'))==2

def test_profile_png_and_no_overwrite(tmp_path):
    p=profile(1);path=tmp_path/'p.png';export_profile_png(p,path)
    with Image.open(path) as im:assert im.size==(5,6) and im.mode=='RGBA'
    old=path.read_bytes()
    with pytest.raises(FileExistsError):export_profile_png(p,path)
    assert path.read_bytes()==old
    t=CancellationToken();t.cancel()
    with pytest.raises(Cancelled):export_profile_png(p,tmp_path/'cancel.png',token=t)
    assert not (tmp_path/'cancel.png').exists()
