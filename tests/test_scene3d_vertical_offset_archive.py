import json
import numpy as np
import pytest
from zipfile import ZipFile

pytest.importorskip('vtkmodules')
from echodzpro.scene3d.geometry import SceneError
from echodzpro.scene3d.export_scene import export_scene
from echodzpro.scene3d.import_scene import load_scene
from echodzpro.scene3d.vertical_offset import VerticalDisplayOffset
from echodzpro.scene3d.vertical_offset_archive import display_offset_notice,offset_record,validate_offset_record
from test_scene3d_export_scene import layer


def make_offset_layer(offset=3.25,base=10.,ve=2.):
    data=layer();op=VerticalDisplayOffset('logical-layer',offset)
    data['visual_vertical_offset']=offset_record(op,base_z_m=base)
    data['visual_matrix']=[[1.,0.,0.,0.],[0.,1.,0.,0.],[0.,0.,ve,op.position_z(base_z_m=base,vertical_exaggeration=ve)],[0.,0.,0.,1.]]
    data['provenance']+='; '+display_offset_notice(offset,base)
    return data,{'vertical_exaggeration':ve}


def test_archive_roundtrip_preserves_optional_record_matrix_and_native_geometry(tmp_path):
    original,camera=make_offset_layer();point=original['data'].GetPoint(1)
    validate_offset_record(original,camera,layer_key='layer-1')
    path=tmp_path/'scene.zip'
    export_scene([original],path,horizontal_reference='local CRS',camera=camera)
    archive_before=path.read_bytes();manifest,parts=load_scene(path)
    stored,mesh=parts[0]
    op,base=validate_offset_record(stored,manifest['camera'],layer_key='layer-1')
    assert (op.offset_m,base)==(3.25,10.)
    assert mesh.GetPoint(1)==point and original['data'].GetPoint(1)==point
    native=np.array([*point,1.]);matrix=np.asarray(stored['visual_matrix'])
    assert (matrix@native)[2]==pytest.approx((point[2]+10.+3.25)*2.)
    assert path.read_bytes()==archive_before
    with ZipFile(path) as archive:
        manifest_in_zip=json.loads(archive.read('manifest.json'))
        assert manifest_in_zip['layers'][0]['visual_vertical_offset']==original['visual_vertical_offset']


def test_cancelled_export_and_import_preserve_existing_files(tmp_path):
    original,camera=make_offset_layer();path=tmp_path/'scene.zip';path.write_bytes(b'previous')
    def cancel():raise RuntimeError('cancelled')
    with pytest.raises(RuntimeError,match='cancelled'):
        export_scene([original],path,horizontal_reference='local',camera=camera,check=cancel)
    assert path.read_bytes()==b'previous' and list(tmp_path.iterdir())==[path]
    export_scene([original],path,horizontal_reference='local',camera=camera)
    before=path.read_bytes()
    with pytest.raises(RuntimeError,match='cancelled'):load_scene(path,check=cancel)
    assert path.read_bytes()==before and list(tmp_path.iterdir())==[path]


def test_cancellation_after_export_has_begun_keeps_destination(tmp_path):
    item,camera=make_offset_layer();path=tmp_path/'scene.zip';path.write_bytes(b'previous')
    calls=[]
    def cancel():
        calls.append(1)
        if len(calls)==15:raise RuntimeError('cancelled after staging')
    with pytest.raises(RuntimeError,match='cancelled after staging'):
        export_scene([item],path,horizontal_reference='local',camera=camera,check=cancel)
    assert len(calls)==15 and path.read_bytes()==b'previous'
    assert list(tmp_path.iterdir())==[path]


def test_no_optional_record_is_compatible_with_old_archive():
    item,camera=make_offset_layer();del item['visual_vertical_offset']
    assert validate_offset_record(item,camera,layer_key='layer-1') is None


@pytest.mark.parametrize('mutation',[
    lambda a:a['visual_vertical_offset'].__setitem__('offset_m',7.),
    lambda a:a['visual_vertical_offset'].__setitem__('base_z_m',float('nan')),
    lambda a:a['visual_vertical_offset'].__setitem__('offset_m',True),
    lambda a:a['visual_vertical_offset'].__setitem__('version',True),
    lambda a:a['visual_vertical_offset'].__setitem__('kind','elevation'),
    lambda a:a['visual_matrix'][2].__setitem__(0,.1),
    lambda a:a['visual_matrix'][2].__setitem__(2,3.),
    lambda a:a['visual_matrix'][2].__setitem__(3,0.),
    lambda a:a.__setitem__('parent_visual_matrix',[[1.,0,0,0],[0,1.,0,0],[0,0,1.,0],[0,0,0,1.]]),
    lambda a:a.__setitem__('provenance','native only'),
])
def test_metadata_or_matrix_mismatch_is_rejected(mutation):
    item,camera=make_offset_layer();mutation(item)
    with pytest.raises(SceneError):validate_offset_record(item,camera,layer_key='layer-1')


def test_exporter_rejects_offset_without_matching_matrix(tmp_path):
    item,camera=make_offset_layer();item['visual_vertical_offset']['offset_m']=99.
    path=tmp_path/'scene.zip';path.write_bytes(b'previous')
    with pytest.raises(SceneError,match='matrix'):
        export_scene([item],path,horizontal_reference='local',camera=camera)
    assert path.read_bytes()==b'previous'


def test_imported_layers_need_distinct_explicit_measurement_identities():
    item,camera=make_offset_layer()
    first,_=validate_offset_record(item,camera,layer_key='archive-1')
    second,_=validate_offset_record(item,camera,layer_key='archive-2')
    frame={'frame_id':'native','vertical_reference':'relative','provenance':'synthetic',
           'vertical_exaggeration':2.,'vertical_origin_m':0.}
    assert first.measurement_frame(frame)['frame_id']!=second.measurement_frame(frame)['frame_id']
    with pytest.raises(SceneError):validate_offset_record(item,camera,layer_key='')
