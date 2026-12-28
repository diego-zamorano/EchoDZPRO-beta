import csv
import zipfile
from xml.etree import ElementTree as ET

import numpy as np
import pytest
from pyproj import Geod
from scipy.io import loadmat

from echodzpro.annotations import Mark
from echodzpro.domain import Axis, AxisKind, Modality, NativeCoordinates, Profile, SourceIdentity
from echodzpro.domain.profile import PingDepth
from echodzpro.products import export_interpretation


def sonar_profile(mask=None):
    return Profile(source=SourceIdentity('a'*64, 'rsd:20:2'), modality=Modality.SIDEVU,
                   amplitudes=np.ones((6,5), dtype=np.uint16), record_ids=np.arange(5)+20,
                   amplitude_unit='counts', valid_mask=mask,
                   coordinates=NativeCoordinates(np.full(5,-75.), -50.+np.arange(5)*.00001,
                                                 x_unit='deg', y_unit='deg', crs='EPSG:4326'),
                   trace_axes=[Axis(AxisKind.ACQUISITION_TIME,np.arange(5),'s')],
                   ping_depth=PingDepth([0]*5,[5]*5,[6]*5,[3]*5))


def test_real_ground_exports_use_geographic_coordinates(tmp_path):
    p=sonar_profile()
    mark=Mark('ground','#ff0000',((-4.,2.),),'target')
    # Northbound, side 2 points left; flat bottom at 3 m and slant range 4 m.
    lon,lat,_=Geod(ellps='WGS84').fwd(-75.,-49.99998,-90.,np.sqrt(7.))
    expected=np.array([lon,lat])
    csv_path=tmp_path/'interpretation.csv'
    export_interpretation(p,csv_path,marks=(mark,),source_crs='EPSG:4326')
    with csv_path.open(encoding='utf-8-sig',newline='') as stream:
        row=next(r for r in csv.DictReader(stream) if r['kind']=='ground')
    np.testing.assert_allclose([float(row['x']),float(row['y'])],expected,rtol=0,atol=1e-8)
    assert (row['x_unit'],row['y_unit'],row['source_crs'])==('deg','deg','EPSG:4326')
    mat_path=tmp_path/'interpretation.mat'
    export_interpretation(p,mat_path,marks=(mark,),source_crs='EPSG:4326')
    m=loadmat(mat_path,simplify_cells=True)['interpretation']
    j=np.flatnonzero(np.asarray(m['kind'])=='ground')[0]
    np.testing.assert_allclose([m['x'][j],m['y'][j]],expected,rtol=0,atol=1e-8)
    assert (m['x_unit'][j],m['y_unit'][j],m['source_crs'][j])==('deg','deg','EPSG:4326')
    kmz_path=tmp_path/'interpretation.kmz'
    export_interpretation(p,kmz_path,marks=(mark,),source_crs='EPSG:4326')
    with zipfile.ZipFile(kmz_path) as archive:
        root=ET.fromstring(archive.read('doc.kml'))
        point=next(node for node in root.iter() if node.tag.endswith('Point'))
        coords=next(node.text for node in point.iter() if node.tag.endswith('coordinates'))
    np.testing.assert_allclose(np.array(coords.split(',')[:2],float),expected,rtol=0,atol=1e-8)


def test_ground_export_rejects_masked_native_sample(tmp_path):
    mask=np.ones((6,5),bool); mask[4,2]=False
    with pytest.raises(ValueError,match='valid native SideVu'):
        export_interpretation(sonar_profile(mask),tmp_path/'missing.csv',
                              marks=(Mark('ground','#ff0000',((-4.,2.),),'target'),),
                              source_crs='EPSG:4326')

