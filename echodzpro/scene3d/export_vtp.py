"""Transactional VTK PolyData export with explicit reference metadata."""
import json
import os
from pathlib import Path
import tempfile
import shutil

from .geometry import SceneError


def export_vtp(polydata, path, *, horizontal_reference, vertical_reference,
               provenance, check=None, max_points=1_000_000, max_cells=2_000_000,
               max_output_bytes=1024**3, reserve_bytes=16*1024**2):
    """Export raw physical coordinates, never actor transforms or display scaling.

    The caller supplies native scene coordinates, already expressed in metres,
    and is responsible for their shared frame. Metadata is embedded in VTK
    field data. Cancellation before the atomic replacement leaves any existing
    target unchanged. VTK's write itself is not interruptible.
    """
    from vtkmodules.vtkCommonCore import vtkDataArray, vtkStringArray
    from vtkmodules.vtkCommonDataModel import vtkPolyData
    from vtkmodules.vtkIOXML import vtkXMLPolyDataWriter
    from vtkmodules.vtkIOXML import vtkXMLPolyDataReader
    if not isinstance(polydata,vtkPolyData):
        raise SceneError('Expected native vtkPolyData geometry.')
    for value in (horizontal_reference,vertical_reference,provenance):
        if not isinstance(value,str) or not value.strip() or len(value)>4096:
            raise SceneError('Explicit bounded horizontal, vertical and provenance metadata are required.')
    if (type(max_points) is not int or type(max_cells) is not int or max_points<1 or max_cells<1
            or polydata.GetNumberOfPoints()>max_points or polydata.GetNumberOfCells()>max_cells):
        raise SceneError('Export exceeds the geometry budget.')
    import numpy as np
    from vtkmodules.util.numpy_support import vtk_to_numpy
    if (polydata.GetPoints() is None or not polydata.GetNumberOfPoints()
            or not np.isfinite(vtk_to_numpy(polydata.GetPoints().GetData())).all()):
        raise SceneError('Export requires finite physical coordinates.')
    if (type(max_output_bytes) is not int or max_output_bytes<4096 or
            type(reserve_bytes) is not int or reserve_bytes<0):
        raise SceneError('Invalid export storage budget.')
    check=check or (lambda:None);check()
    for cells in (polydata.GetVerts(),polydata.GetLines(),polydata.GetPolys(),polydata.GetStrips()):
        check()
        offsets=vtk_to_numpy(cells.GetOffsetsArray())
        indices=vtk_to_numpy(cells.GetConnectivityArray())
        if (len(offsets)!=cells.GetNumberOfCells()+1 or offsets[0]!=0 or
                offsets[-1]!=len(indices) or np.any(np.diff(offsets)<0) or
                (len(indices) and (np.min(indices)<0 or np.max(indices)>=polydata.GetNumberOfPoints()))):
            raise SceneError('Export contains invalid cell connectivity.')
    if polydata.CheckAttributes()!=0:
        raise SceneError('Export has inconsistent point or cell attributes.')
    target=Path(path)
    if target.suffix.lower()!='.vtp':raise SceneError('Export filename must end in .vtp.')
    estimated=max(4096,int(polydata.GetActualMemorySize())*2048)
    if estimated>max_output_bytes or shutil.disk_usage(target.parent).free<estimated+reserve_bytes:
        raise SceneError('Insufficient storage budget for export.')
    check()
    copy=vtkPolyData();copy.DeepCopy(polydata)
    meta=vtkStringArray();meta.SetName('EchoDZPRO_metadata_json')
    meta.InsertNextValue(json.dumps({'horizontal_reference':horizontal_reference.strip(),
        'vertical_reference':vertical_reference.strip(),'provenance':provenance.strip(),
        'coordinate_units':'m','display_exaggeration_applied':False},ensure_ascii=False))
    copy.GetFieldData().RemoveArray(meta.GetName());copy.GetFieldData().AddArray(meta)
    check();temp=None
    try:
        with tempfile.NamedTemporaryFile(prefix='.echodzpro-',suffix='.vtp',dir=target.parent,delete=False) as stream:
            temp=Path(stream.name)
        writer=vtkXMLPolyDataWriter();writer.SetFileName(str(temp));writer.SetInputData(copy)
        writer.SetDataModeToBinary()
        if writer.Write()!=1:raise SceneError('VTK could not write the export.')
        check()
        if temp.stat().st_size>max_output_bytes:raise SceneError('Export exceeds its byte budget.')
        reader=vtkXMLPolyDataReader();reader.SetFileName(str(temp));reader.Update()
        result=reader.GetOutput()
        read_meta=result.GetFieldData().GetAbstractArray(meta.GetName())
        if (reader.GetErrorCode()!=0 or result.GetNumberOfPoints()!=copy.GetNumberOfPoints()
                or result.GetNumberOfCells()!=copy.GetNumberOfCells()
                or read_meta is None or read_meta.GetValue(0)!=meta.GetValue(0)
                or not np.array_equal(vtk_to_numpy(result.GetPoints().GetData()),
                                      vtk_to_numpy(copy.GetPoints().GetData()))):
            raise SceneError('VTK export failed read-back verification.')
        for original,restored in zip((copy.GetVerts(),copy.GetLines(),copy.GetPolys(),copy.GetStrips()),
                                     (result.GetVerts(),result.GetLines(),result.GetPolys(),result.GetStrips())):
            check()
            if (not np.array_equal(vtk_to_numpy(original.GetOffsetsArray()),vtk_to_numpy(restored.GetOffsetsArray()))
                    or not np.array_equal(vtk_to_numpy(original.GetConnectivityArray()),vtk_to_numpy(restored.GetConnectivityArray()))):
                raise SceneError('VTK export cell read-back mismatch.')
        for original,restored in ((copy.GetPointData(),result.GetPointData()),
                                  (copy.GetCellData(),result.GetCellData()),
                                  (copy.GetFieldData(),result.GetFieldData())):
            check()
            if original.GetNumberOfArrays()!=restored.GetNumberOfArrays():
                raise SceneError('VTK export attribute read-back mismatch.')
            for index in range(original.GetNumberOfArrays()):
                check()
                a=original.GetAbstractArray(index); b=restored.GetAbstractArray(index)
                if (a is None or b is None or a.GetName()!=b.GetName() or a.GetDataType()!=b.GetDataType()
                        or a.GetNumberOfComponents()!=b.GetNumberOfComponents()
                        or a.GetNumberOfTuples()!=b.GetNumberOfTuples()):
                    raise SceneError('VTK export attribute read-back mismatch.')
                numeric_a=vtkDataArray.SafeDownCast(a); numeric_b=vtkDataArray.SafeDownCast(b)
                if numeric_a is not None and numeric_b is not None:
                    if not np.array_equal(vtk_to_numpy(numeric_a),vtk_to_numpy(numeric_b),equal_nan=True):
                        raise SceneError('VTK export attribute values changed on read-back.')
                elif any(a.GetVariantValue(i).ToString()!=b.GetVariantValue(i).ToString()
                         for i in range(a.GetNumberOfValues())):
                    raise SceneError('VTK export attribute values changed on read-back.')
        check();os.replace(temp,target);temp=None
    finally:
        if temp is not None:temp.unlink(missing_ok=True)
    return target
