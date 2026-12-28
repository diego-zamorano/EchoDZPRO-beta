"""Verify scene archives reject unsupported or inconsistent display offsets."""
import json
from zipfile import ZIP_DEFLATED, ZipFile

import pytest

pytest.importorskip('vtkmodules')
from echodzpro.scene3d.export_scene import export_scene
from echodzpro.scene3d.geometry import SceneError
from echodzpro.scene3d.import_scene import load_scene
from echodzpro.scene3d.vertical_offset_archive import validate_offset_record
from test_scene3d_export_scene import layer
from test_scene3d_vertical_offset_archive import make_offset_layer


def _rewrite_manifest(path, mutate):
    with ZipFile(path) as source:
        entries={item.filename:source.read(item.filename) for item in source.infolist()}
    manifest=json.loads(entries['manifest.json']);mutate(manifest)
    entries['manifest.json']=json.dumps(manifest,allow_nan=True).encode('utf-8')
    with ZipFile(path,'w',ZIP_DEFLATED) as target:
        for name,data in entries.items():target.writestr(name,data)


@pytest.mark.parametrize('mutate',[
    lambda m:m['layers'][0]['visual_vertical_offset'].__setitem__('offset_m',7.),
    lambda m:m['layers'][0].__setitem__('visual_vertical_offset',None),
    lambda m:m['layers'][0].__setitem__('parent_visual_matrix',[[1,0,0,0],[0,1,0,0],[0,0,1,0],[0,0,0,1]]),
    lambda m:m['layers'][0]['visual_matrix'][2].__setitem__(0,.1),
    lambda m:m['camera'].__setitem__('vertical_exaggeration',3.),
    lambda m:m['layers'][0].__setitem__('provenance','unsubstantiated'),
])
def test_import_rejects_tampered_offset_without_modifying_archive(tmp_path,mutate):
    item,camera=make_offset_layer();path=tmp_path/'scene.zip'
    export_scene([item],path,horizontal_reference='local',camera=camera)
    _rewrite_manifest(path,mutate);before=path.read_bytes()
    with pytest.raises(SceneError):load_scene(path)
    assert path.read_bytes()==before
    assert list(tmp_path.iterdir())==[path]


def test_export_rejects_parent_and_null_without_replacing_destination(tmp_path):
    item,camera=make_offset_layer();path=tmp_path/'scene.zip';path.write_bytes(b'previous')
    item['parent_visual_matrix']=[[1,0,0,0],[0,1,0,0],[0,0,1,0],[0,0,0,1]]
    with pytest.raises(SceneError,match='Parent transforms'):
        export_scene([item],path,horizontal_reference='local',camera=camera)
    assert path.read_bytes()==b'previous'
    item['parent_visual_matrix']=None;item['visual_vertical_offset']=None
    with pytest.raises(SceneError,match='metadata'):
        export_scene([item],path,horizontal_reference='local',camera=camera)
    assert path.read_bytes()==b'previous'
    assert list(tmp_path.iterdir())==[path]


def test_multiple_unparented_parts_keep_separate_measurement_identities(tmp_path):
    first,camera=make_offset_layer();second,_=make_offset_layer()
    path=tmp_path/'multiple.zip'
    export_scene([first,second],path,horizontal_reference='local',camera=camera)
    manifest,parts=load_scene(path)
    one,_=validate_offset_record(parts[0][0],manifest['camera'],layer_key='import-part-1')
    two,_=validate_offset_record(parts[1][0],manifest['camera'],layer_key='import-part-2')
    frame={'frame_id':'native','vertical_reference':'relative','provenance':'synthetic',
           'vertical_exaggeration':2.,'vertical_origin_m':0.}
    assert one.measurement_frame(frame)['frame_id']!=two.measurement_frame(frame)['frame_id']
    assert [mesh.GetPoint(1) for _,mesh in parts]==[first['data'].GetPoint(1),second['data'].GetPoint(1)]


def test_preexisting_scene_without_optional_offset_still_roundtrips(tmp_path):
    item=layer();path=tmp_path/'old.zip'
    export_scene([item],path,horizontal_reference='local',camera={})
    manifest,parts=load_scene(path)
    assert 'visual_vertical_offset' not in parts[0][0]
    assert validate_offset_record(parts[0][0],manifest['camera'],layer_key='import-part-1') is None
