"""Portable, transactional archive of a 3D snapshot and its native layers."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile

from .geometry import SceneError
from .export_vtp import export_vtp
from .import_scene import (MAX_ARCHIVE_BYTES, MAX_LAYER_BYTES, MAX_EXPANDED_BYTES,
                           MAX_MANIFEST_BYTES, _vtp_preflight)


def export_scene(layers, path, *, horizontal_reference, camera, check=None,
                 max_output_bytes=MAX_ARCHIVE_BYTES, reserve_bytes=16*1024**2):
    """Write native VTP parts plus explicit visual transforms, never bake VE.

    Each part is an independent layer so incompatible vertical references do
    not become an apparently common physical datum. This is an interchange
    archive, not an EchoDZPRO project. Cancellation is checked between VTK
    operations; each individual VTK write/read is not interruptible. Before
    replacing the destination, the archive is checked against the built-in
    reader's per-layer, expanded-data, manifest and total-size limits.
    """
    from vtkmodules.vtkCommonDataModel import vtkPolyData
    check=check or (lambda:None)
    if not isinstance(horizontal_reference,str) or not horizontal_reference.strip():
        raise SceneError('A horizontal reference is required.')
    if not isinstance(layers,list) or not 1<=len(layers)<=1000:
        raise SceneError('A nonempty bounded list of layers is required.')
    if not isinstance(camera,dict): raise SceneError('Camera metadata is required.')
    if type(max_output_bytes) is not int or max_output_bytes<4096 or type(reserve_bytes) is not int or reserve_bytes<0:
        raise SceneError('Invalid scene export storage budget.')
    target=Path(path)
    if target.suffix.lower()!='.zip': raise SceneError('Scene export filename must end in .zip.')
    estimate=0;texture_total=0
    from .vertical_offset_archive import validate_offset_record
    for index,item in enumerate(layers):
        check()
        if not isinstance(item,dict) or not isinstance(item.get('data'),vtkPolyData):
            raise SceneError('Every scene part must contain vtkPolyData.')
        for key in ('name','group','vertical_reference','provenance'):
            if not isinstance(item.get(key),str) or not item[key].strip() or len(item[key])>4096:
                raise SceneError('Every scene part needs reference and provenance metadata.')
        if not isinstance(item.get('attribution',''),str) or len(item.get('attribution',''))>4096:
            raise SceneError('Invalid scene attribution.')
        # Each VTP part has its own identity; a shared filename or matrix
        # cannot establish a common physical or measurement reference.
        validate_offset_record(item,camera,layer_key=f'export-part-{index+1}')
        if item.get('texture') is not None:
            from .texture_payload import validate_rgba_texture
            from vtkmodules.util.numpy_support import vtk_to_numpy
            import numpy as np
            _,_,rgba=validate_rgba_texture(item['texture'])
            uv=item['data'].GetPointData().GetTCoords()
            if uv is None or uv.GetNumberOfComponents()!=2 or uv.GetNumberOfTuples()!=item['data'].GetNumberOfPoints():
                raise SceneError('Scene texture coordinates are missing.')
            coordinates=vtk_to_numpy(uv)
            if not np.isfinite(coordinates).all() or np.any((coordinates<0)|(coordinates>1)):
                raise SceneError('Invalid scene texture coordinates.')
            texture_total+=len(rgba)
            if texture_total>64*1024**2:raise SceneError('Scene textures exceed the memory budget.')
        estimate+=max(4096,int(item['data'].GetActualMemorySize())*2048)
    estimate+=texture_total
    output_limit=min(max_output_bytes,MAX_ARCHIVE_BYTES)
    if estimate>output_limit or shutil.disk_usage(target.parent).free<estimate*2+reserve_bytes:
        raise SceneError('Insufficient storage budget for scene export.')
    temp=None
    try:
        with tempfile.TemporaryDirectory(prefix='.echodzpro-scene-',dir=target.parent) as directory:
            coordinate_description=('native, unplaced metres except Measurements, which use scene-frame metres'
                                    if any(item['group']=='Measurements' for item in layers)
                                    else 'native, unplaced metres')
            root=Path(directory); manifest={'format':'EchoDZPRO 3D scene interchange','version':1,
                'horizontal_reference':horizontal_reference,'coordinates':coordinate_description,
                'transforms':'display only; not a physical datum conversion',
                'camera':camera,'layers':[]}
            with tempfile.NamedTemporaryFile(prefix='.echodzpro-',suffix='.zip',dir=target.parent,delete=False) as stream:
                temp=Path(stream.name)
            expanded_total=0;uncompressed_total=0
            with ZipFile(temp,'w',ZIP_DEFLATED,compresslevel=5) as archive:
                for index,item in enumerate(layers):
                    check();name=f'layers/{index+1:04d}.vtp';part=root/f'{index+1:04d}.vtp'
                    export_vtp(item['data'],part,horizontal_reference=horizontal_reference,
                               vertical_reference=item['vertical_reference'],provenance=item['provenance'],
                               check=check,max_output_bytes=max_output_bytes,reserve_bytes=reserve_bytes)
                    part_size=part.stat().st_size
                    uncompressed_total+=part_size
                    if part_size>MAX_LAYER_BYTES or uncompressed_total>MAX_ARCHIVE_BYTES:
                        raise SceneError('Scene layer exceeds the reopenable archive byte budget; reduce the profile or terrain coverage.')
                    check()
                    _,expanded=_vtp_preflight(part.read_bytes(),max_expanded=MAX_EXPANDED_BYTES)
                    expanded_total+=expanded
                    if expanded_total>MAX_EXPANDED_BYTES:
                        raise SceneError('Scene exceeds the reopenable archive memory budget; reduce the loaded scene data.')
                    with part.open('rb') as stream:digest=hashlib.file_digest(stream,'sha256').hexdigest()
                    archive.write(part,name)
                    metadata={key:value for key,value in item.items() if key not in ('data','texture')}
                    if item.get('texture') is not None:
                        from .texture_payload import validate_rgba_texture
                        width,height,rgba=validate_rgba_texture(item['texture'])
                        tex_name=f'textures/{index+1:04d}.rgba'
                        uncompressed_total+=len(rgba);expanded_total+=len(rgba)
                        if uncompressed_total>MAX_ARCHIVE_BYTES or expanded_total>MAX_EXPANDED_BYTES:
                            raise SceneError('Scene textures exceed the reopenable memory budget.')
                        archive.writestr(tex_name,rgba)
                        metadata['texture']={'file':tex_name,'width':width,'height':height,
                                             'sha256':hashlib.sha256(rgba).hexdigest()}
                    metadata.update(file=name,sha256=digest)
                    manifest['layers'].append(metadata)
                    part.unlink();check()
                manifest_bytes=json.dumps(manifest,ensure_ascii=False,allow_nan=False,indent=2).encode('utf-8')
                if len(manifest_bytes)>MAX_MANIFEST_BYTES:
                    raise SceneError('Scene manifest exceeds the reopenable archive byte budget.')
                archive.writestr('manifest.json',manifest_bytes)
            if temp.stat().st_size>output_limit:raise SceneError('Scene archive exceeds its reopenable byte budget.')
            check()
            with ZipFile(temp) as archive:
                if archive.testzip() is not None:raise SceneError('Scene archive failed integrity verification.')
                restored=json.loads(archive.read('manifest.json'))
                if restored!=manifest:raise SceneError('Scene manifest failed read-back verification.')
                for item in manifest['layers']:
                    check()
                    with archive.open(item['file']) as stream:
                        if hashlib.file_digest(stream,'sha256').hexdigest()!=item['sha256']:
                            raise SceneError('Scene layer failed read-back verification.')
                    if 'texture' in item:
                        texture=item['texture']
                        with archive.open(texture['file']) as stream:
                            if hashlib.file_digest(stream,'sha256').hexdigest()!=texture['sha256']:
                                raise SceneError('Scene texture failed read-back verification.')
            check();os.replace(temp,target);temp=None
    finally:
        if temp is not None:temp.unlink(missing_ok=True)
    return target
