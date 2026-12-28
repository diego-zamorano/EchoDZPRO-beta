import json
import numpy as np
import pytest

vtk = pytest.importorskip('vtkmodules.vtkCommonCore')

from echodzpro.scene3d.geometry import SceneError
from echodzpro.scene3d.polydata_transport import read_polydata, write_polydata
from vtkmodules.vtkCommonCore import vtkPoints, vtkStringArray, vtkBitArray, vtkVariantArray
from vtkmodules.vtkCommonDataModel import vtkPolyData, vtkCellArray, vtkDataSetAttributes
from vtkmodules.util.numpy_support import numpy_to_vtk, numpy_to_vtkIdTypeArray, vtk_to_numpy


def sample():
    data=vtkPolyData(); points=vtkPoints()
    points.SetData(numpy_to_vtk(np.array([[0,0,0],[1,0,1],[1,2,0],[2,1,2],[3,2,1]],dtype=np.float64),deep=True))
    data.SetPoints(points)
    for setter,indices in ((data.SetVerts,[[0]]),(data.SetLines,[[1,2,3]]),
                           (data.SetPolys,[[0,1,2,3]]),(data.SetStrips,[[0,1,3,4]])):
        cells=vtkCellArray()
        for cell in indices:
            cells.InsertNextCell(len(cell))
            for index in cell:cells.InsertCellPoint(index)
        setter(cells)
    def add(target,name,values):
        a=numpy_to_vtk(np.asarray(values),deep=True);a.SetName(name);target.AddArray(a);return a
    scalars=add(data.GetPointData(),'amplitude',np.array([0.,-1.,2.,np.nan,3.],dtype=np.float32))
    uv=add(data.GetPointData(),'UV',np.array([[0,0],[1,0],[1,1],[0,1],[.5,.5]],dtype=np.float32))
    uv.SetComponentName(0,'easting');uv.SetComponentName(1,'northing')
    add(data.GetCellData(),'quality',np.array([1,2,3,4],dtype=np.int16))
    data.GetPointData().SetScalars(scalars);data.GetPointData().SetTCoords(uv)
    text=vtkStringArray();text.SetName('reference');text.InsertNextValue('WGS84 / hielo ñ');text.InsertNextValue('')
    data.GetFieldData().AddArray(text)
    return data


def test_round_trip_geometry_arrays_and_active_roles(tmp_path):
    source=sample();original=vtk_to_numpy(source.GetPoints().GetData()).copy()
    path=write_polydata(source,tmp_path/'transport');restored=read_polydata(path)
    np.testing.assert_array_equal(vtk_to_numpy(restored.GetPoints().GetData()),original)
    for getter in ('GetVerts','GetLines','GetPolys','GetStrips'):
        a,b=getattr(source,getter)(),getattr(restored,getter)()
        for method in ('GetOffsetsArray','GetConnectivityArray'):
            np.testing.assert_array_equal(vtk_to_numpy(getattr(a,method)()),vtk_to_numpy(getattr(b,method)()))
    for getter in ('GetPointData','GetCellData','GetFieldData'):
        a,b=getattr(source,getter)(),getattr(restored,getter)()
        assert a.GetNumberOfArrays()==b.GetNumberOfArrays()
        for i in range(a.GetNumberOfArrays()):
            aa,bb=a.GetAbstractArray(i),b.GetAbstractArray(i)
            assert (aa.GetName(),aa.GetDataType(),aa.GetNumberOfComponents(),aa.GetNumberOfTuples()) == (bb.GetName(),bb.GetDataType(),bb.GetNumberOfComponents(),bb.GetNumberOfTuples())
            if aa.IsA('vtkStringArray'):
                assert [aa.GetValue(j) for j in range(aa.GetNumberOfValues())]==[bb.GetValue(j) for j in range(bb.GetNumberOfValues())]
            else:np.testing.assert_array_equal(vtk_to_numpy(aa),vtk_to_numpy(bb))
    assert restored.GetPointData().GetScalars().GetName()=='amplitude'
    assert restored.GetPointData().GetTCoords().GetName()=='UV'
    assert restored.GetPointData().GetTCoords().GetComponentName(0)=='easting'
    assert restored.GetPointData().GetTCoords().GetComponentName(1)=='northing'
    np.testing.assert_array_equal(vtk_to_numpy(source.GetPoints().GetData()),original)


@pytest.mark.parametrize('bad', ['../outside.npy','data-000001.npy/../../other','/absolute.npy'])
def test_untrusted_paths_are_rejected(tmp_path,bad):
    path=write_polydata(sample(),tmp_path/'transport')
    target=path/'manifest.json';m=json.loads(target.read_text(encoding='utf-8'))
    m['points']['file']=bad;target.write_text(json.dumps(m),encoding='utf-8')
    with pytest.raises(SceneError,match='array file'):read_polydata(path)


def test_truncated_numeric_data_is_rejected(tmp_path):
    path=write_polydata(sample(),tmp_path/'transport')
    m=json.loads((path/'manifest.json').read_text(encoding='utf-8'))
    p=path/m['points']['file'];p.write_bytes(p.read_bytes()[:-1])
    with pytest.raises(SceneError,match='numeric array'):read_polydata(path)


@pytest.mark.parametrize('array_type',[vtkBitArray,vtkVariantArray])
def test_unsupported_arrays_fail_explicitly(tmp_path,array_type):
    data=sample(); value=array_type();value.SetName('unsupported');value.SetNumberOfValues(5)
    data.GetPointData().AddArray(value)
    with pytest.raises(SceneError,match='Unsupported VTK array type'):
        write_polydata(data,tmp_path/'transport')


def test_invalid_cell_indices_rejected_on_read(tmp_path):
    path=write_polydata(sample(),tmp_path/'transport')
    m=json.loads((path/'manifest.json').read_text(encoding='utf-8'))
    f=path/m['cells']['lines']['connectivity']['file']
    a=np.load(f,allow_pickle=False);a[0,0]=999
    with f.open('wb') as stream:np.save(stream,a,allow_pickle=False)
    with pytest.raises(SceneError,match='connectivity'):read_polydata(path)


@pytest.mark.parametrize('dtype', ['int8','uint8','int16','uint16','int32','uint32','int64','uint64','float32','float64'])
def test_supported_numeric_types_keep_vtk_type_and_values(tmp_path,dtype):
    data=sample();values=np.arange(5,dtype=dtype);a=numpy_to_vtk(values,deep=True);a.SetName('test-'+dtype)
    data.GetPointData().AddArray(a)
    result=read_polydata(write_polydata(data,tmp_path/'transport'))
    b=result.GetPointData().GetArray(a.GetName())
    assert b.GetDataType()==a.GetDataType()
    np.testing.assert_array_equal(vtk_to_numpy(b),values)


def test_unsupported_array_lookup_table_is_not_silently_dropped(tmp_path):
    from vtkmodules.vtkCommonCore import vtkLookupTable
    data=sample(); data.GetPointData().GetScalars().SetLookupTable(vtkLookupTable())
    with pytest.raises(SceneError,match='lookup tables are unsupported'):
        write_polydata(data,tmp_path/'transport')


def test_manifest_duplicate_keys_and_nonfinite_values_are_rejected(tmp_path):
    path=write_polydata(sample(),tmp_path/'transport');target=path/'manifest.json'
    original=target.read_text(encoding='utf-8')
    target.write_text(original.replace('"version":1','"version":1,"version":1',1),encoding='utf-8')
    with pytest.raises(SceneError,match='manifest'):read_polydata(path)
    target.write_text(original.replace('"version":1','"version":NaN',1),encoding='utf-8')
    with pytest.raises(SceneError,match='manifest'):read_polydata(path)


def test_pickle_array_payload_is_never_loaded(tmp_path):
    path=write_polydata(sample(),tmp_path/'transport')
    m=json.loads((path/'manifest.json').read_text(encoding='utf-8'))
    p=path/m['points']['file']
    with p.open('wb') as stream:np.save(stream,np.array([['unsafe']],dtype=object),allow_pickle=True)
    with pytest.raises(SceneError,match='numeric array'):read_polydata(path)


def test_export_reader_preserves_transported_geometry(tmp_path):
    from echodzpro.scene3d.export_vtp import export_vtp
    from vtkmodules.vtkIOXML import vtkXMLPolyDataReader
    data=sample(); transported=read_polydata(write_polydata(data,tmp_path/'transport'))
    path=export_vtp(transported,tmp_path/'section.vtp',horizontal_reference='local meters',
                    vertical_reference='relative meters',provenance='synthetic test')
    reader=vtkXMLPolyDataReader();reader.SetFileName(str(path));reader.Update()
    restored=reader.GetOutput()
    assert restored.GetNumberOfPoints()==data.GetNumberOfPoints()
    assert restored.GetNumberOfCells()==data.GetNumberOfCells()
    np.testing.assert_array_equal(vtk_to_numpy(restored.GetPointData().GetTCoords()),
                                  vtk_to_numpy(data.GetPointData().GetTCoords()))


def test_32_bit_cell_storage_preserved(tmp_path):
    data=sample()
    for name in ('GetVerts','GetLines','GetPolys','GetStrips'):
        assert getattr(data,name)().ConvertTo32BitStorage()
    restored=read_polydata(write_polydata(data,tmp_path/'transport'))
    for name in ('GetVerts','GetLines','GetPolys','GetStrips'):
        before,after=getattr(data,name)(),getattr(restored,name)()
        assert before.GetOffsetsArray().GetDataType()==after.GetOffsetsArray().GetDataType()
        assert before.GetConnectivityArray().GetDataType()==after.GetConnectivityArray().GetDataType()


def test_vtk_information_metadata_rejected_explicitly(tmp_path):
    from vtkmodules.vtkCommonDataModel import vtkDataObject
    from vtkmodules.vtkCommonCore import vtkDataArray
    data=sample();data.GetInformation().Set(vtkDataObject.DATA_TIME_STEP(),2.5)
    with pytest.raises(SceneError,match='object information keys are unsupported'):
        write_polydata(data,tmp_path/'one')
    data=sample();data.GetPointData().GetScalars().GetInformation().Set(vtkDataArray.UNITS_LABEL(),'dB')
    with pytest.raises(SceneError,match='array information keys are unsupported'):
        write_polydata(data,tmp_path/'two')


def test_invalid_active_attribute_role_is_rejected(tmp_path):
    path=write_polydata(sample(),tmp_path/'transport');p=path/'manifest.json'
    m=json.loads(p.read_text(encoding='utf-8'));m['point_data']['roles']['999']=0
    p.write_text(json.dumps(m),encoding='utf-8')
    with pytest.raises(SceneError,match='active VTK attribute role'):read_polydata(path)


def test_symlink_array_is_rejected(tmp_path):
    path=write_polydata(sample(),tmp_path/'transport')
    m=json.loads((path/'manifest.json').read_text(encoding='utf-8'))
    p=path/m['points']['file'];outside=tmp_path/'outside.npy';outside.write_bytes(p.read_bytes());p.unlink()
    try:p.symlink_to(outside)
    except OSError:pytest.skip('Symbolic link creation is unavailable')
    with pytest.raises(SceneError,match='Symlinks'):read_polydata(path)
