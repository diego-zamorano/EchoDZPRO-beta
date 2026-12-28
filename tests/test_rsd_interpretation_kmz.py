import csv, io, json, zipfile
from xml.etree import ElementTree as ET
import numpy as np
import pytest
from echodzpro.domain import Axis, NativeCoordinates, Profile, SourceIdentity
from echodzpro.domain.profile import PingDepth
from echodzpro.picking import PickingCatalog, Pick
from echodzpro.products import export_interpretation, FIELDS
from echodzpro.annotations import Mark
from echodzpro.readers.io import CancellationToken,Cancelled


def profile(n=20, *, alternating=False):
    x=np.linspace(179.7,179.9,n);y=np.full(n,-50.)
    x[n//2:]=np.linspace(-179.9,-179.7,n-n//2)
    x[5]=np.nan;y[5]=np.nan
    bottom=np.full(n,3.);bottom[3]=np.nan
    if alternating:bottom[1::2]=np.nan
    return Profile(source=SourceIdentity('b'*64,'rsd:20:1'),modality='Traditional',
        amplitudes=np.ones((11,n),dtype='uint16'),record_ids=np.arange(n)*2+10,amplitude_unit='counts',
        ping_depth=PingDepth(np.zeros(n),np.full(n,10.),np.full(n,11),bottom),
        coordinates=NativeCoordinates(x,y,x_unit='deg',y_unit='deg',crs='EPSG:4326'),
        sample_axes=[Axis('depth',np.arange(11),'m')])


def test_rsd_kmz_lines_keep_rows_gaps_colors_and_waypoints(tmp_path):
    p=profile();catalog=PickingCatalog(p).add();catalog=catalog.edit(2,[(p.key_at(j),Pick(2.)) for j in range(1,8) if j!=4])
    marks=(Mark('waypoint','#FF0000',((2.,1.),),'My waypoint'),)
    path=export_interpretation(p,tmp_path/'test.kmz',catalog=catalog,marks=marks)
    with zipfile.ZipFile(path) as z:
        root=ET.fromstring(z.read('doc.kml'));info=json.loads(z.read('metadata.json'))
        rows=list(csv.DictReader(io.TextIOWrapper(z.open('interpretation.csv'),encoding='utf8',newline='')))
    assert tuple(rows[0])==FIELDS
    bottom=[r for r in rows if r['kind']=='bottom'];horizon=[r for r in rows if r['kind']=='horizon']
    assert len(bottom)==20 and len(horizon)==40
    assert bottom[3]['value']=='' and bottom[5]['x']==''
    assert bottom[2]['value']=='3.0' and bottom[2]['record_id']=='14' and bottom[2]['provenance']=='instrument'
    points=root.findall('.//{*}Point'); assert len(points)==1
    assert root.find(".//{*}Placemark[{*}name='My waypoint']") is not None
    styles={e.get('id'):e for e in root.findall('.//{*}Style')}
    assert styles['recorded-bottom'].findtext('{*}LineStyle/{*}color')=='ff008CFF'
    h=catalog.get(2);rgb=h.color;assert styles['horizon-2'].findtext('{*}LineStyle/{*}color')=='ff'+rgb[5:7]+rgb[3:5]+rgb[1:3]
    for line in root.findall('.//{*}LineString'):
        assert line.findtext('{*}altitudeMode')=='clampToGround'
        coords=[tuple(map(float,v.split(','))) for v in line.findtext('{*}coordinates').split()]
        assert all(len(c)==2 for c in coords)
        assert all(abs(a[0]-b[0])<=180 for a,b in zip(coords,coords[1:]))
    # Missing recorded bottom at ping 3 and missing GPS at ping 5 must split.
    groups=root.findall(".//{*}Placemark[{*}name='Recorded bottom']/{*}MultiGeometry/{*}LineString")
    lines=[[tuple(map(float,v.split(','))) for v in e.findtext('{*}coordinates').split()] for e in groups]
    assert len(lines)==3 and [len(v) for v in lines]==[3,4,10]
    assert info['isolated_track_points']>=1 and info['exported']==18+5+1
    assert info['omitted']==2+35


def test_large_alternating_tracks_do_not_create_pins(tmp_path):
    p=profile(20_000,alternating=True);path=export_interpretation(p,tmp_path/'large.kmz')
    with zipfile.ZipFile(path) as z:
        root=ET.fromstring(z.read('doc.kml'));info=json.loads(z.read('metadata.json'))
        with z.open('interpretation.csv') as f: rows=list(csv.DictReader(io.TextIOWrapper(f,encoding='utf8')))
    assert len(rows)==20_000 and info['exported']==10_000 and info['isolated_track_points']==10_000
    assert len(root.findall('.//{*}Placemark'))==0
    assert len(root.findall('.//{*}Point'))==0


def test_individual_horizon_kmz_retains_point_behavior(tmp_path):
    p=profile();catalog=PickingCatalog(p).add();catalog=catalog.edit(2,[(p.key_at(j),Pick(2.)) for j in (0,1,2)])
    path=export_interpretation(p,tmp_path/'single.kmz',catalog=catalog,horizon_id=2,percent=100)
    with zipfile.ZipFile(path) as z:
        root=ET.fromstring(z.read('doc.kml'));assert 'interpretation.csv' not in z.namelist()
    assert len(root.findall('.//{*}Point'))==3


def test_cancel_rsd_kmz_is_atomic(tmp_path):
    p=profile();token=CancellationToken();token.cancel()
    with pytest.raises(Cancelled):export_interpretation(p,tmp_path/'cancel.kmz',token=token)
    assert not list(tmp_path.iterdir())
