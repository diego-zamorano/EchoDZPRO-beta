import json
import pytest

vtk=pytest.importorskip('vtkmodules')
from vtkmodules.vtkCommonCore import vtkDoubleArray, vtkPoints, vtkStringArray
from vtkmodules.vtkCommonDataModel import vtkCellArray, vtkPolyData
from vtkmodules.vtkIOXML import vtkXMLPolyDataReader
from echodzpro.scene3d.export_vtp import export_vtp


def mesh():
    p=vtkPoints();p.InsertNextPoint(0,0,0);p.InsertNextPoint(3,4,-5)
    lines=vtkCellArray();lines.InsertNextCell(2);lines.InsertCellPoint(0);lines.InsertCellPoint(1)
    data=vtkPolyData();data.SetPoints(p);data.SetLines(lines);return data


def test_vtp_roundtrip_preserves_coordinates_and_metadata(tmp_path):
    data=mesh();path=tmp_path/'profile.vtp'
    export_vtp(data,path,horizontal_reference='local metric',vertical_reference='relative zero',provenance='test')
    reader=vtkXMLPolyDataReader();reader.SetFileName(str(path));reader.Update()
    output=reader.GetOutput();assert output.GetPoint(1)==pytest.approx((3,4,-5))
    metadata=json.loads(output.GetFieldData().GetAbstractArray('EchoDZPRO_metadata_json').GetValue(0))
    assert metadata['vertical_reference']=='relative zero' and not metadata['display_exaggeration_applied']
    assert data.GetFieldData().GetAbstractArray('EchoDZPRO_metadata_json') is None


def test_cancellation_preserves_existing_target(tmp_path):
    path=tmp_path/'profile.vtp';path.write_bytes(b'original')
    calls=[]
    def check():
        calls.append(1)
        if len(calls)==8:raise RuntimeError('cancelled')
    with pytest.raises(RuntimeError,match='cancelled'):
        export_vtp(mesh(),path,horizontal_reference='local',vertical_reference='relative',provenance='test',check=check)
    assert path.read_bytes()==b'original' and list(tmp_path.iterdir())==[path]


def test_invalid_connectivity_and_storage_are_rejected(tmp_path,monkeypatch):
    from collections import namedtuple
    import echodzpro.scene3d.export_vtp as module
    data=mesh();data.GetLines().Reset();data.GetLines().InsertNextCell(2)
    data.GetLines().InsertCellPoint(0);data.GetLines().InsertCellPoint(42)
    path=tmp_path/'profile.vtp'
    with pytest.raises(ValueError,match='connectivity'):
        export_vtp(data,path,horizontal_reference='local',vertical_reference='relative',provenance='test')
    usage=namedtuple('usage','total used free')
    monkeypatch.setattr(module.shutil,'disk_usage',lambda _:usage(10,9,1))
    with pytest.raises(ValueError,match='storage'):
        export_vtp(mesh(),path,horizontal_reference='local',vertical_reference='relative',provenance='test')
    assert not path.exists()


@pytest.mark.parametrize('kind',['point','cell','field'])
def test_arrays_roundtrip_and_detect_tampered_scalar(tmp_path,monkeypatch,kind):
    import vtkmodules.vtkIOXML as io
    data=mesh()
    amplitude=vtkDoubleArray();amplitude.SetName('amplitude');amplitude.InsertNextValue(1.25);amplitude.InsertNextValue(float('nan'))
    data.GetPointData().AddArray(amplitude)
    quality=vtkDoubleArray();quality.SetName('quality');quality.InsertNextValue(7.5)
    data.GetCellData().AddArray(quality)
    labels=vtkStringArray();labels.SetName('labels');labels.InsertNextValue('référence')
    data.GetFieldData().AddArray(labels)
    path=tmp_path/'profile.vtp'
    export_vtp(data,path,horizontal_reference='local',vertical_reference='relative',provenance='test')
    original_bytes=path.read_bytes()
    actual_reader=io.vtkXMLPolyDataReader
    class TamperReader:
        def __init__(self):self.reader=actual_reader()
        def SetFileName(self,name):self.reader.SetFileName(name)
        def Update(self):
            self.reader.Update();result=self.reader.GetOutput()
            if kind=='point':result.GetPointData().GetArray('amplitude').SetValue(0,999.)
            elif kind=='cell':result.GetCellData().GetArray('quality').SetValue(0,999.)
            else:result.GetFieldData().GetAbstractArray('labels').SetValue(0,'changed')
        def GetOutput(self):return self.reader.GetOutput()
        def GetErrorCode(self):return self.reader.GetErrorCode()
    monkeypatch.setattr(io,'vtkXMLPolyDataReader',TamperReader)
    with pytest.raises(ValueError,match='values changed'):
        export_vtp(data,path,horizontal_reference='local',vertical_reference='relative',provenance='test')
    assert path.read_bytes()==original_bytes
