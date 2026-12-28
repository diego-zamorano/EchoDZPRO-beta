"""Experimental, bounded vtkPolyData transport without Python pickles.

This module is not connected to scene export. The caller owns the directory
and its cleanup. Unsupported VTK array types fail instead of being discarded.
"""
from pathlib import Path
import json
import os
import re

import numpy as np

from .geometry import SceneError

MAX_BYTES = 256 * 1024**2
MAX_MANIFEST = 16 * 1024**2
MAX_ARRAYS = 4096
MAX_POINTS = 1_000_000
MAX_CELLS = 2_000_000
MAX_STRING_VALUES = 200_000
MAX_STRING_BYTES = 1024**2
_FILENAME = re.compile(r'data-[0-9]{6}\.npy\Z')


def _vtk():
    from vtkmodules.vtkCommonCore import vtkDataArray, vtkStringArray, vtkPoints
    from vtkmodules.vtkCommonDataModel import vtkPolyData, vtkCellArray, vtkDataSetAttributes
    from vtkmodules.util.numpy_support import vtk_to_numpy, numpy_to_vtk, get_numpy_array_type
    return (vtkDataArray, vtkStringArray, vtkPoints, vtkPolyData, vtkCellArray,
            vtkDataSetAttributes, vtk_to_numpy, numpy_to_vtk, get_numpy_array_type)


def write_polydata(data, directory, *, max_bytes=MAX_BYTES, check=None):
    """Write one polydata object to a new directory; no source is changed."""
    (DataArray, StringArray, _, PolyData, _, Attributes, to_numpy, _, _) = _vtk()
    check = check or (lambda: None)
    if type(max_bytes) is not int or not 4096 <= max_bytes <= MAX_BYTES:
        raise SceneError('Invalid polydata transport budget.')
    if not isinstance(data, PolyData) or data.GetPoints() is None:
        raise SceneError('Transport requires vtkPolyData with points.')
    from vtkmodules.vtkCommonDataModel import vtkDataObject
    info=data.GetInformation()
    standard=(('DATA_EXTENT_TYPE',0),('DATA_PIECE_NUMBER',-1),
              ('DATA_NUMBER_OF_PIECES',1),('DATA_NUMBER_OF_GHOST_LEVELS',0))
    if info.GetNumberOfKeys()!=len(standard) or any(
            not info.Has(getattr(vtkDataObject,key)()) or info.Get(getattr(vtkDataObject,key)())!=value
            for key,value in standard):
        raise SceneError('Non-default VTK object information keys are unsupported.')
    if data.GetNumberOfPoints() > MAX_POINTS or data.GetNumberOfCells() > MAX_CELLS:
        raise SceneError('Polydata exceeds transport geometry limits.')
    if data.CheckAttributes() != 0:
        raise SceneError('Polydata attributes have inconsistent tuple counts.')
    root = Path(directory)
    root.mkdir(parents=False, exist_ok=False)
    total = 0
    array_count = 0

    def array(source):
        nonlocal total, array_count
        check()
        array_count += 1
        if array_count > MAX_ARRAYS:
            raise SceneError('Too many polydata arrays.')
        name = source.GetName()
        if name is not None and (not isinstance(name, str) or len(name) > 1024 or '\0' in name):
            raise SceneError('Invalid polydata array name.')
        if source.GetInformation().GetNumberOfKeys():
            raise SceneError('VTK array information keys are unsupported.')
        components = source.GetNumberOfComponents()
        tuples = source.GetNumberOfTuples()
        if not 1 <= components <= 64 or tuples < 0 or tuples > MAX_CELLS:
            raise SceneError('Invalid polydata array dimensions.')
        component_names = [source.GetComponentName(i) for i in range(components)]
        if any(v is not None and (not isinstance(v,str) or len(v)>1024 or '\0' in v) for v in component_names):
            raise SceneError('Invalid VTK component name.')
        record = {'name': name, 'component_names': component_names, 'components': components, 'tuples': tuples,
                  'vtk_type': int(source.GetDataType())}
        numeric = DataArray.SafeDownCast(source)
        if numeric is not None:
            if numeric.GetLookupTable() is not None:
                raise SceneError('VTK array lookup tables are unsupported.')
            # vtkBitArray is packed and numpy conversion does not round-trip its
            # type reliably through numpy_to_vtk; reject it explicitly.
            if source.GetDataType() == 1:
                raise SceneError('Unsupported VTK array type: bit.')
            estimated=tuples*components*source.GetDataTypeSize()
            if estimated>max_bytes-total:
                raise SceneError('Polydata exceeds transport memory budget.')
            try:
                values = np.asarray(to_numpy(numeric))
            except (TypeError, ValueError, AttributeError) as exc:
                raise SceneError('Unsupported numeric VTK array type.') from exc
            if values.dtype.kind not in 'iuf' or not values.dtype.isnative:
                raise SceneError('Unsupported numeric VTK array dtype.')
            values = np.ascontiguousarray(values.reshape(tuples, components))
            total += values.nbytes
            if total > max_bytes:
                raise SceneError('Polydata exceeds transport memory budget.')
            filename = f'data-{array_count:06d}.npy'
            with (root / filename).open('xb') as stream:
                np.save(stream, values, allow_pickle=False)
            record.update(kind='numeric', file=filename)
        elif StringArray.SafeDownCast(source) is not None:
            if tuples * components > MAX_STRING_VALUES:
                raise SceneError('Too many string array values.')
            values=[]
            for i in range(tuples * components):
                check(); value=source.GetValue(i)
                if len(value)>MAX_STRING_BYTES:
                    raise SceneError('VTK string value exceeds transport limit.')
                try:size=len(value.encode('utf-8'))
                except UnicodeError as exc:raise SceneError('Invalid VTK string value.') from exc
                if size>MAX_STRING_BYTES:raise SceneError('VTK string value exceeds transport limit.')
                total+=size
                if total>max_bytes:raise SceneError('Polydata exceeds transport memory budget.')
                values.append(value)
            record.update(kind='string', values=values)
        else:
            raise SceneError(f'Unsupported VTK array type: {source.GetClassName()}.')
        return record

    def fields(source, *, dataset):
        records = []
        original = []
        seen = set()
        for index in range(source.GetNumberOfArrays()):
            value = source.GetAbstractArray(index)
            if value is None:
                raise SceneError('Missing polydata attribute array.')
            name = value.GetName()
            if name is not None and name in seen:
                raise SceneError('Duplicate VTK attribute names are unsupported.')
            if name is not None:
                seen.add(name)
            original.append(value)
            records.append(array(value))
        roles = {}
        if dataset:
            for role in range(Attributes.NUM_ATTRIBUTES):
                active = source.GetAbstractAttribute(role)
                if active is not None:
                    matches = [i for i, value in enumerate(original) if value == active]
                    if len(matches) != 1:
                        raise SceneError('Could not preserve active VTK attribute.')
                    roles[str(role)] = matches[0]
        return {'arrays': records, 'roles': roles}

    manifest = {'version': 1, 'points': array(data.GetPoints().GetData()), 'cells': {},
                'point_data': fields(data.GetPointData(), dataset=True),
                'cell_data': fields(data.GetCellData(), dataset=True),
                'field_data': fields(data.GetFieldData(), dataset=False)}
    for name, cells in (('verts', data.GetVerts()), ('lines', data.GetLines()),
                        ('polys', data.GetPolys()), ('strips', data.GetStrips())):
        manifest['cells'][name] = {'offsets': array(cells.GetOffsetsArray()),
                                   'connectivity': array(cells.GetConnectivityArray())}
    try:encoded = json.dumps(manifest, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode('utf-8')
    except (UnicodeError,ValueError) as exc:raise SceneError('Invalid polydata manifest text.') from exc
    if len(encoded) > MAX_MANIFEST or total + len(encoded) > max_bytes:
        raise SceneError('Polydata manifest exceeds transport budget.')
    check()
    with (root / 'manifest.json').open('xb') as stream:
        stream.write(encoded)
    return root


def read_polydata(directory, *, max_bytes=MAX_BYTES, check=None):
    """Reconstruct validated polydata from untrusted, bounded data files."""
    (DataArray, StringArray, Points, PolyData, CellArray, Attributes,
     _, to_vtk, numpy_type) = _vtk()
    check = check or (lambda: None)
    if type(max_bytes) is not int or not 4096 <= max_bytes <= MAX_BYTES:
        raise SceneError('Invalid polydata transport budget.')
    root = Path(directory)
    manifest_file = root / 'manifest.json'
    if root.is_symlink() or root.is_junction() or manifest_file.is_symlink():
        raise SceneError('Symlinks are not allowed in polydata transport.')
    def unique_pairs(pairs):
        result={}
        for key,value in pairs:
            if key in result:raise ValueError('duplicate JSON key')
            result[key]=value
        return result
    def no_constant(value):
        raise ValueError('non-finite JSON constant')
    try:
        with manifest_file.open('rb') as stream:
            encoded=stream.read(min(MAX_MANIFEST,max_bytes)+1)
        if len(encoded) > min(MAX_MANIFEST, max_bytes):
            raise SceneError('Polydata manifest exceeds transport budget.')
        manifest = json.loads(encoded,object_pairs_hook=unique_pairs,parse_constant=no_constant)
    except (OSError, ValueError, UnicodeError, RecursionError) as exc:
        raise SceneError('Invalid polydata transport manifest.') from exc
    if not isinstance(manifest, dict) or set(manifest) != {'version','points','cells','point_data','cell_data','field_data'} or type(manifest['version']) is not int or manifest['version'] != 1:
        raise SceneError('Invalid polydata transport manifest.')
    total = len(encoded)
    count = 0
    used = set()

    def array(record):
        nonlocal count, total
        check(); count += 1
        if count > MAX_ARRAYS or not isinstance(record, dict):
            raise SceneError('Invalid polydata array record.')
        kind=record.get('kind'); expected={'name','component_names','components','tuples','vtk_type','kind'} | ({'file'} if kind=='numeric' else {'values'} if kind=='string' else set())
        if set(record)!=expected or kind not in ('numeric','string'):
            raise SceneError('Invalid polydata array record.')
        name=record['name']; components=record['components']; tuples=record['tuples']; code=record['vtk_type']
        if ((name is not None and (not isinstance(name,str) or len(name)>1024 or '\0' in name)) or
                type(components) is not int or not 1<=components<=64 or type(tuples) is not int or
                not 0<=tuples<=MAX_CELLS or type(code) is not int):
            raise SceneError('Invalid polydata array dimensions.')
        names=record['component_names']
        if (not isinstance(names,list) or len(names)!=components or
                any(v is not None and (not isinstance(v,str) or len(v)>1024 or '\0' in v) for v in names)):
            raise SceneError('Invalid VTK component name.')
        if kind == 'numeric':
            filename=record['file']
            if not isinstance(filename,str) or not _FILENAME.fullmatch(filename) or filename in used:
                raise SceneError('Invalid or duplicate polydata array file.')
            used.add(filename); path=root/filename
            if path.is_symlink():raise SceneError('Symlinks are not allowed in polydata transport.')
            try:
                expected_dtype=np.dtype(numpy_type(code))
                if code==1 or expected_dtype.kind not in 'iuf':raise ValueError('unsupported type')
                with path.open('rb') as stream:
                    file_size=os.fstat(stream.fileno()).st_size
                    if file_size > max_bytes:raise SceneError('Polydata array exceeds transport budget.')
                    version=np.lib.format.read_magic(stream)
                    if version==(1,0):shape,fortran,dtype=np.lib.format.read_array_header_1_0(stream)
                    elif version==(2,0):shape,fortran,dtype=np.lib.format.read_array_header_2_0(stream)
                    else:raise ValueError('unsupported NPY version')
                    if (shape!=(tuples,components) or fortran or dtype!=expected_dtype or not dtype.isnative or dtype.hasobject):
                        raise ValueError('invalid NPY header')
                    size=tuples*components*dtype.itemsize
                    if stream.tell()+size!=file_size:raise ValueError('invalid NPY length')
                    total+=size
                    if total>max_bytes:raise SceneError('Polydata exceeds transport memory budget.')
                    stream.seek(0); values=np.load(stream,allow_pickle=False)
                result=to_vtk(values.reshape(-1,components),deep=True,array_type=code)
            except SceneError:raise
            except (OSError,ValueError,TypeError,KeyError,OverflowError) as exc:
                raise SceneError('Invalid polydata numeric array.') from exc
        else:
            values=record['values']
            if (code!=13 or not isinstance(values,list) or len(values)!=tuples*components or
                    len(values)>MAX_STRING_VALUES or any(not isinstance(v,str) for v in values)):
                raise SceneError('Invalid polydata string array.')
            for value in values:
                if len(value)>MAX_STRING_BYTES:raise SceneError('VTK string value exceeds transport limit.')
                try:size=len(value.encode('utf-8'))
                except UnicodeError as exc:raise SceneError('Invalid VTK string value.') from exc
                if size>MAX_STRING_BYTES:raise SceneError('VTK string value exceeds transport limit.')
                total+=size
                if total>max_bytes:raise SceneError('Polydata exceeds transport memory budget.')
            result=StringArray();result.SetNumberOfComponents(components);result.SetNumberOfValues(len(values))
            for i,value in enumerate(values):result.SetValue(i,value)
        if name is not None:result.SetName(name)
        for i,value in enumerate(names):
            if value is not None:result.SetComponentName(i,value)
        return result

    def fields(target, record, *, dataset, tuples):
        if not isinstance(record,dict) or set(record)!={'arrays','roles'} or not isinstance(record['arrays'],list) or not isinstance(record['roles'],dict):
            raise SceneError('Invalid polydata attributes.')
        if not dataset and record['roles']:raise SceneError('Invalid field-data attribute roles.')
        seen=set()
        for item in record['arrays']:
            value=array(item)
            if tuples is not None and value.GetNumberOfTuples()!=tuples:
                raise SceneError('Polydata attribute tuple count differs from geometry.')
            name=value.GetName()
            if name is not None and name in seen:raise SceneError('Duplicate VTK attribute names are unsupported.')
            if name is not None:seen.add(name)
            target.AddArray(value)
        for role,index in record['roles'].items():
            if (not isinstance(role,str) or not role.isdigit() or str(int(role))!=role or
                    not 0<=int(role)<Attributes.NUM_ATTRIBUTES or type(index) is not int or
                    not 0<=index<len(record['arrays']) or target.SetActiveAttribute(index,int(role))<0):
                raise SceneError('Invalid active VTK attribute role.')

    points=array(manifest['points'])
    if DataArray.SafeDownCast(points) is None or points.GetNumberOfComponents()!=3 or points.GetNumberOfTuples()>MAX_POINTS:
        raise SceneError('Invalid polydata points.')
    data=PolyData(); vtk_points=Points();vtk_points.SetData(points);data.SetPoints(vtk_points)
    if not isinstance(manifest['cells'],dict) or set(manifest['cells'])!={'verts','lines','polys','strips'}:
        raise SceneError('Invalid polydata cell groups.')
    for name,setter in (('verts',data.SetVerts),('lines',data.SetLines),('polys',data.SetPolys),('strips',data.SetStrips)):
        item=manifest['cells'][name]
        if not isinstance(item,dict) or set(item)!={'offsets','connectivity'}:raise SceneError('Invalid polydata cells.')
        offsets=array(item['offsets']); connectivity=array(item['connectivity'])
        from vtkmodules.util.numpy_support import vtk_to_numpy
        if (DataArray.SafeDownCast(offsets) is None or DataArray.SafeDownCast(connectivity) is None or
                offsets.GetNumberOfComponents()!=1 or connectivity.GetNumberOfComponents()!=1):
            raise SceneError('Invalid polydata cell arrays.')
        a=vtk_to_numpy(offsets);b=vtk_to_numpy(connectivity)
        if (a.dtype.kind not in 'iu' or b.dtype.kind not in 'iu' or a.dtype!=b.dtype or
                not len(a) or a[0]!=0 or a[-1]!=len(b) or np.any(a[1:]<a[:-1]) or
                (len(b) and (np.min(b)<0 or np.max(b)>=data.GetNumberOfPoints())) or
                len(a)-1>MAX_CELLS):raise SceneError('Invalid polydata cell connectivity.')
        cells=CellArray()
        accepted=cells.SetData(offsets,connectivity)
        if (accepted is False or cells.GetNumberOfCells()!=len(a)-1 or
                cells.GetOffsetsArray().GetDataType()!=offsets.GetDataType() or
                cells.GetConnectivityArray().GetDataType()!=connectivity.GetDataType() or
                not np.array_equal(vtk_to_numpy(cells.GetOffsetsArray()),a) or
                not np.array_equal(vtk_to_numpy(cells.GetConnectivityArray()),b)):
            raise SceneError('Unsupported polydata cell storage.')
        setter(cells)
    if data.GetNumberOfCells()>MAX_CELLS:raise SceneError('Polydata exceeds transport geometry limits.')
    fields(data.GetPointData(),manifest['point_data'],dataset=True,tuples=data.GetNumberOfPoints())
    fields(data.GetCellData(),manifest['cell_data'],dataset=True,tuples=data.GetNumberOfCells())
    fields(data.GetFieldData(),manifest['field_data'],dataset=False,tuples=None)
    check()
    return data
