import json
import os
import zipfile
import numpy as np
import pytest

pytest.importorskip('vtkmodules')
from echodzpro.scene3d.geometry import SceneError
from echodzpro.scene3d.isolated_scene_export import export_scene_isolated
from echodzpro.scene3d.import_scene import load_scene
from vtkmodules.util.numpy_support import vtk_to_numpy
from test_scene3d_polydata_transport import sample


def layer(name='line'):
    return {'data':sample(),'name':name,'group':'Seismic curtains',
            'vertical_reference':'relative depth','provenance':'synthetic test',
            'visible':True,'opacity':.75,'visual_matrix':[[1,0,0,0],[0,1,0,0],[0,0,2,0],[0,0,0,1]],
            'texture':{'width':2,'height':2,'rgba':bytes(range(16))},
            'attribution':'test imagery'}


def test_child_roundtrip_preserves_geometry_texture_and_scene_metadata(tmp_path):
    source=layer();before=vtk_to_numpy(source['data'].GetPoints().GetData()).copy()
    path=tmp_path/'scene.zip';updates=[]
    export_scene_isolated([source],path,horizontal_reference='local coordinates',
                          camera={'vertical_exaggeration':2.},progress=lambda *args:updates.append(args))
    manifest,parts=load_scene(path)
    meta,data=parts[0]
    assert manifest['camera']=={'vertical_exaggeration':2.}
    assert manifest['horizontal_reference']=='local coordinates'
    assert meta['name']=='line' and meta['visual_matrix']==source['visual_matrix']
    assert meta['opacity']==.75 and meta['attribution']=='test imagery'
    assert meta['_texture_rgba']==bytes(range(16))
    assert data.GetNumberOfCells()==source['data'].GetNumberOfCells()
    np.testing.assert_array_equal(vtk_to_numpy(data.GetPoints().GetData()),before)
    np.testing.assert_array_equal(vtk_to_numpy(data.GetPointData().GetTCoords()),
                                  vtk_to_numpy(source['data'].GetPointData().GetTCoords()))
    assert data.GetFieldData().GetAbstractArray('reference').GetValue(0)=='WGS84 / hielo ñ'
    np.testing.assert_array_equal(vtk_to_numpy(source['data'].GetPoints().GetData()),before)
    assert updates==[('prepare',1,1),('export',0,1),('export',1,1)]
    assert list(tmp_path.iterdir())==[path]


def test_cancel_before_commit_preserves_existing_file_and_cleans_temp(tmp_path):
    from echodzpro.readers.io import Cancelled
    path=tmp_path/'scene.zip';path.write_bytes(b'previous scene')
    stage=[]
    def progress(kind,done,total):stage.append((kind,done))
    def check():
        if ('export',0) in stage:raise Cancelled('test cancelled')
    with pytest.raises(Cancelled):
        export_scene_isolated([layer()],path,horizontal_reference='local',camera={},check=check,progress=progress)
    assert path.read_bytes()==b'previous scene' and list(tmp_path.iterdir())==[path]


def test_child_error_preserves_existing_file_and_cleans_temp(tmp_path):
    path=tmp_path/'scene.zip';path.write_bytes(b'previous scene');bad=layer();del bad['provenance']
    with pytest.raises(SceneError,match='Isolated scene export failed'):
        export_scene_isolated([bad],path,horizontal_reference='local',camera={})
    assert path.read_bytes()==b'previous scene' and list(tmp_path.iterdir())==[path]


def test_rejected_memory_and_unsupported_attributes_do_not_replace(tmp_path):
    from vtkmodules.vtkCommonCore import vtkBitArray
    path=tmp_path/'scene.zip';path.write_bytes(b'previous scene')
    with pytest.raises(SceneError,match='budget'):
        export_scene_isolated([layer()],path,horizontal_reference='local',camera={},max_work_bytes=16384)
    item=layer();array=vtkBitArray();array.SetName('bit');array.SetNumberOfValues(5);item['data'].GetPointData().AddArray(array)
    with pytest.raises(SceneError,match='Unsupported VTK array type'):
        export_scene_isolated([item],path,horizontal_reference='local',camera={})
    assert path.read_bytes()==b'previous scene' and list(tmp_path.iterdir())==[path]


def test_progress_failure_never_occurs_after_destination_replaced(tmp_path):
    path=tmp_path/'scene.zip';path.write_bytes(b'previous scene')
    def progress(stage,done,total):
        if stage=='export' and done==1:raise RuntimeError('UI disconnected')
    with pytest.raises(RuntimeError,match='UI disconnected'):
        export_scene_isolated([layer()],path,horizontal_reference='local',camera={},progress=progress)
    assert path.read_bytes()==b'previous scene' and list(tmp_path.iterdir())==[path]


def test_cancel_terminates_a_live_child_before_removing_private_directory(tmp_path,monkeypatch):
    import echodzpro.scene3d.isolated_scene_export as module
    from echodzpro.readers.io import Cancelled
    class Child:
        terminated=False;waited=False
        def poll(self):return -1 if self.terminated else None
        def terminate(self):self.terminated=True
        def wait(self,timeout=None):self.waited=True;return -1
    child=Child();monkeypatch.setattr(module.subprocess,'Popen',lambda *a,**k:child)
    stage=[];path=tmp_path/'scene.zip';path.write_bytes(b'previous scene')
    def check():
        if stage:raise Cancelled('cancel live child')
    def progress(kind,done,total):
        if kind=='export':stage.append(kind)
    with pytest.raises(Cancelled):
        export_scene_isolated([layer()],path,horizontal_reference='local',camera={},check=check,progress=progress)
    assert child.terminated and child.waited
    assert path.read_bytes()==b'previous scene' and list(tmp_path.iterdir())==[path]


def test_multiple_layers_keep_distinct_references_and_visibility(tmp_path):
    first=layer('first');second=layer('second');second['texture']=None
    second.update(vertical_reference='surveyed EGM2008',visible=False,opacity=.3,
                  provenance='separate datum',annotation_label='P1')
    path=export_scene_isolated([first,second],tmp_path/'scene.zip',horizontal_reference='local',
                               camera={'vertical_exaggeration':3.,'position':[1.,2.,3.]})
    manifest,parts=load_scene(path)
    assert manifest['camera']['position']==[1.,2.,3.]
    assert len(parts)==2 and parts[0][0]['vertical_reference']=='relative depth'
    assert parts[1][0]['vertical_reference']=='surveyed EGM2008'
    assert not parts[1][0]['visible'] and parts[1][0]['opacity']==.3
    assert parts[1][0]['annotation_label']=='P1' and parts[1][0].get('texture') is None


def test_no_disk_space_or_invalid_texture_leaves_destination_untouched(tmp_path,monkeypatch):
    from types import SimpleNamespace
    import echodzpro.scene3d.isolated_scene_export as module
    path=tmp_path/'scene.zip';path.write_bytes(b'previous scene')
    original=module.shutil.disk_usage
    monkeypatch.setattr(module.shutil,'disk_usage',lambda _:SimpleNamespace(free=0))
    with pytest.raises(SceneError,match='disk budget'):
        export_scene_isolated([layer()],path,horizontal_reference='local',camera={})
    monkeypatch.setattr(module.shutil,'disk_usage',original)
    item=layer();item['texture']['rgba']=b'bad'
    with pytest.raises(SceneError,match='texture'):
        export_scene_isolated([item],path,horizontal_reference='local',camera={})
    assert path.read_bytes()==b'previous scene' and list(tmp_path.iterdir())==[path]


def test_archive_verifier_rejects_checksum_and_unexpected_files(tmp_path):
    from echodzpro.scene3d.isolated_scene_export import _verify_archive
    path=export_scene_isolated([layer()],tmp_path/'good.zip',horizontal_reference='local',camera={})
    with zipfile.ZipFile(path) as original:
        entries={entry.filename:original.read(entry) for entry in original.infolist()}
    manifest=json.loads(entries['manifest.json']);manifest['layers'][0]['sha256']='0'*64
    entries['manifest.json']=json.dumps(manifest).encode()
    bad=tmp_path/'bad.zip'
    with zipfile.ZipFile(bad,'w') as archive:
        for name,data in entries.items():archive.writestr(name,data)
    with pytest.raises(SceneError,match='checksum'):_verify_archive(bad,lambda:None)
    with zipfile.ZipFile(path,'a') as archive:archive.writestr('unexpected.txt','no')
    with pytest.raises(SceneError,match='Unexpected'):_verify_archive(path,lambda:None)


def test_packaged_child_is_rejected_until_launcher_is_integrated(tmp_path,monkeypatch):
    import sys
    monkeypatch.setattr(sys,'frozen',True,raising=False)
    path=tmp_path/'scene.zip'
    with pytest.raises(SceneError,match='packaged child launcher'):
        export_scene_isolated([layer()],path,horizontal_reference='local',camera={})
    assert not path.exists()


def test_child_rejects_modified_transport_paths_and_reserved_metadata(tmp_path):
    from echodzpro.scene3d.isolated_scene_export import _prepare,_child
    root=tmp_path/'private';root.mkdir()
    _prepare(root,[layer()],'local',{},max_transfer_bytes=10*1024**2,check=lambda:None,progress=None)
    path=root/'input.json';original=json.loads(path.read_text(encoding='utf-8'))
    altered=json.loads(json.dumps(original));altered['layers'][0]['geometry']='../outside'
    path.write_text(json.dumps(altered),encoding='utf-8')
    with pytest.raises(SceneError,match='layer transport record'):_child(root,max_transfer_bytes=10*1024**2)
    altered=json.loads(json.dumps(original));altered['layers'][0]['metadata']['data']='external'
    path.write_text(json.dumps(altered),encoding='utf-8')
    with pytest.raises(SceneError,match='layer transport record'):_child(root,max_transfer_bytes=10*1024**2)
    assert not (root/'result.zip').exists()


def test_parent_verification_failure_preserves_existing_destination(tmp_path,monkeypatch):
    import echodzpro.scene3d.isolated_scene_export as module
    path=tmp_path/'scene.zip';path.write_bytes(b'previous scene')
    def reject(*args):raise SceneError('simulated invalid child archive')
    monkeypatch.setattr(module,'_verify_archive',reject)
    with pytest.raises(SceneError,match='simulated invalid child archive'):
        export_scene_isolated([layer()],path,horizontal_reference='local',camera={})
    assert path.read_bytes()==b'previous scene' and list(tmp_path.iterdir())==[path]
