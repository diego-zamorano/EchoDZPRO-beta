"""Read bounded EchoDZPRO 3D interchange snapshots without touching projects."""
import base64
import hashlib
import json
from pathlib import Path
import re
import struct
import tempfile
from xml.etree import ElementTree
from zipfile import ZipFile, BadZipFile

import numpy as np
from .geometry import SceneError

MAX_ARCHIVE_BYTES=512*1024**2
MAX_LAYER_BYTES=32*1024**2
MAX_EXPANDED_BYTES=256*1024**2
MAX_MANIFEST_BYTES=2*1024**2


def _vtp_preflight(data, *, max_expanded=128*1024**2):
    """Bound the binary VTK arrays before handing an XML document to VTK."""
    if b'<!DOCTYPE' in data.upper() or b'<!ENTITY' in data.upper():
        raise SceneError('Unsupported XML declarations in scene layer.')
    try: root=ElementTree.fromstring(data)
    except (ElementTree.ParseError,ValueError) as exc:raise SceneError('Invalid VTP XML.') from exc
    if (root.tag!='VTKFile' or root.get('type')!='PolyData' or
            root.get('byte_order')!='LittleEndian' or root.get('header_type')!='UInt32' or
            root.get('compressor')!='vtkZLibDataCompressor'):
        raise SceneError('Unsupported VTP encoding.')
    pieces=root.findall('./PolyData/Piece')
    if len(pieces)!=1:raise SceneError('A scene layer must have one VTP piece.')
    try:
        counts=[int(pieces[0].get('NumberOf'+name,'')) for name in ('Points','Verts','Lines','Strips','Polys')]
    except ValueError as exc:raise SceneError('Invalid VTP piece sizes.') from exc
    if counts[0]<1 or counts[0]>1_000_000 or any(v<0 for v in counts[1:]) or sum(counts[1:])>2_000_000:
        raise SceneError('Scene layer exceeds geometry budget.')
    arrays=list(root.iter('DataArray'))+list(root.iter('Array'))
    if len(arrays)>256:raise SceneError('Too many VTP arrays.')
    expanded=0
    for array in arrays:
        if array.get('format')!='binary':raise SceneError('Only inline binary VTP arrays are supported.')
        try:
            components=int(array.get('NumberOfComponents','1'))
            tuples=int(array.get('NumberOfTuples','0'))
        except ValueError as exc:raise SceneError('Invalid VTP array dimensions.') from exc
        if not 1<=components<=256 or not 0<=tuples<=2_000_000:
            raise SceneError('VTP array dimensions exceed budget.')
        text=''.join((array.text or '').split())
        try:
            header=base64.b64decode(text[:16],validate=True)
            if len(header)<12:raise ValueError('short VTK header')
            blocks,size,last=struct.unpack('<III',header[:12])
        except (ValueError,TypeError,struct.error) as exc:raise SceneError('Invalid VTP array header.') from exc
        if blocks>8192 or size>max_expanded or (blocks and (not size or last>size)):
            raise SceneError('VTP array exceeds memory budget.')
        expanded+=(blocks-1)*size+last if blocks else 0
        if expanded>max_expanded:raise SceneError('VTP arrays exceed memory budget.')
    return counts,expanded


def load_scene(path,*,check=None,max_archive_bytes=MAX_ARCHIVE_BYTES,max_layer_bytes=MAX_LAYER_BYTES,
               max_expanded_bytes=MAX_EXPANDED_BYTES):
    """Verify and load a scene as independent native VTK parts and metadata.

    Paths inside the ZIP are never extracted. Archive bytes, XML declarations,
    decompression sizes, checksums, geometry, and reference metadata are
    validated before returning anything to the GUI. VTK calls are bounded but
    are not themselves interruptible.
    """
    from vtkmodules.vtkIOXML import vtkXMLPolyDataReader
    from vtkmodules.vtkCommonDataModel import vtkPolyData
    from vtkmodules.util.numpy_support import vtk_to_numpy
    check=check or (lambda:None);check();source=Path(path)
    if source.stat().st_size>max_archive_bytes:raise SceneError('Scene archive exceeds byte budget.')
    try:
        with ZipFile(source) as archive:
            entries=archive.infolist();names=[x.filename for x in entries]
            if len(names)!=len(set(names)) or len(names)>2001 or 'manifest.json' not in names:
                raise SceneError('Invalid scene archive entries.')
            if archive.getinfo('manifest.json').file_size>MAX_MANIFEST_BYTES:
                raise SceneError('Scene manifest exceeds byte budget.')
            manifest=json.loads(archive.read('manifest.json'))
            if (not isinstance(manifest,dict) or manifest.get('format')!='EchoDZPRO 3D scene interchange'
                    or manifest.get('version')!=1 or not isinstance(manifest.get('horizontal_reference'),str)
                    or not isinstance(manifest.get('camera'),dict) or not isinstance(manifest.get('layers'),list)
                    or not 1<=len(manifest['layers'])<=1000):
                raise SceneError('Unsupported scene manifest.')
            expected={'manifest.json'};decoded=[];expanded_total=0;disk_total=0;texture_total=0
            with tempfile.TemporaryDirectory(prefix='echodzpro-import-') as directory:
                for index,item in enumerate(manifest['layers']):
                    check()
                    if not isinstance(item,dict):raise SceneError('Invalid scene layer metadata.')
                    from .vertical_offset_archive import validate_offset_record
                    validate_offset_record(item,manifest['camera'],layer_key=f'import-part-{index+1}')
                    name=item.get('file');digest=item.get('sha256')
                    if (name!=f'layers/{index+1:04d}.vtp' or name not in names or
                            not isinstance(digest,str) or re.fullmatch('[0-9a-f]{64}',digest) is None):
                        raise SceneError('Invalid scene layer identity.')
                    for key in ('name','group','vertical_reference','provenance'):
                        if not isinstance(item.get(key),str) or not 0<len(item[key])<=4096:
                            raise SceneError('Scene layer reference metadata is missing.')
                    if not isinstance(item.get('attribution',''),str) or len(item.get('attribution',''))>4096:
                        raise SceneError('Invalid scene attribution.')
                    info=archive.getinfo(name);disk_total+=info.file_size
                    if info.file_size>max_layer_bytes or disk_total>max_archive_bytes:
                        raise SceneError('Scene layer exceeds byte budget.')
                    data=archive.read(info)
                    if hashlib.sha256(data).hexdigest()!=digest:raise SceneError('Scene layer checksum mismatch.')
                    counts,expanded=_vtp_preflight(data,max_expanded=max_expanded_bytes)
                    expanded_total+=expanded
                    if expanded_total>max_expanded_bytes:raise SceneError('Scene exceeds memory budget.')
                    temp=Path(directory)/'layer.vtp';temp.write_bytes(data);check()
                    reader=vtkXMLPolyDataReader();reader.SetFileName(str(temp));reader.Update()
                    mesh=reader.GetOutput()
                    if (reader.GetErrorCode()!=0 or mesh.GetNumberOfPoints()!=counts[0] or
                            mesh.GetNumberOfCells()!=sum(counts[1:]) or mesh.GetPoints() is None or
                            not np.isfinite(vtk_to_numpy(mesh.GetPoints().GetData())).all() or mesh.CheckAttributes()!=0):
                        raise SceneError('Invalid scene layer geometry.')
                    meta=mesh.GetFieldData().GetAbstractArray('EchoDZPRO_metadata_json')
                    if meta is None:raise SceneError('Scene layer is missing VTP provenance.')
                    original=json.loads(meta.GetValue(0))
                    if (original.get('horizontal_reference')!=manifest['horizontal_reference'].strip() or
                            original.get('vertical_reference')!=item['vertical_reference'].strip() or
                            original.get('provenance')!=item['provenance'].strip() or
                            original.get('display_exaggeration_applied') is not False):
                        raise SceneError('Scene layer provenance mismatch.')
                    for cells in (mesh.GetVerts(),mesh.GetLines(),mesh.GetPolys(),mesh.GetStrips()):
                        offsets=vtk_to_numpy(cells.GetOffsetsArray());ids=vtk_to_numpy(cells.GetConnectivityArray())
                        if (len(offsets)!=cells.GetNumberOfCells()+1 or offsets[0]!=0 or offsets[-1]!=len(ids)
                                or np.any(np.diff(offsets)<0) or (len(ids) and (ids.min()<0 or ids.max()>=counts[0]))):
                            raise SceneError('Invalid scene cell connectivity.')
                    decoded_item=dict(item)
                    if item.get('texture') is not None:
                        from .texture_payload import validate_rgba_texture,MAX_TEXTURE_PIXELS
                        spec=item['texture']
                        if not isinstance(spec,dict):raise SceneError('Invalid scene texture identity.')
                        tex_name=spec.get('file');tex_digest=spec.get('sha256')
                        if (tex_name!=f'textures/{index+1:04d}.rgba' or tex_name not in names or
                                not isinstance(tex_digest,str) or re.fullmatch('[0-9a-f]{64}',tex_digest) is None):
                            raise SceneError('Invalid scene texture identity.')
                        tex_info=archive.getinfo(tex_name)
                        width,height=spec.get('width'),spec.get('height')
                        if (type(width) is not int or type(height) is not int or min(width,height)<2 or
                                width*height>MAX_TEXTURE_PIXELS or tex_info.file_size!=width*height*4):
                            raise SceneError('Invalid or oversized scene texture.')
                        disk_total+=tex_info.file_size;expanded_total+=tex_info.file_size;texture_total+=tex_info.file_size
                        if disk_total>max_archive_bytes or expanded_total>max_expanded_bytes or texture_total>64*1024**2:
                            raise SceneError('Scene textures exceed the memory budget.')
                        rgba=archive.read(tex_info)
                        if hashlib.sha256(rgba).hexdigest()!=tex_digest:raise SceneError('Scene texture checksum mismatch.')
                        validate_rgba_texture({'width':width,'height':height,'rgba':rgba})
                        uv=mesh.GetPointData().GetTCoords()
                        if uv is None or uv.GetNumberOfComponents()!=2 or uv.GetNumberOfTuples()!=counts[0]:
                            raise SceneError('Scene texture coordinates are missing.')
                        uv_array=vtk_to_numpy(uv)
                        if not np.isfinite(uv_array).all() or np.any((uv_array<0)|(uv_array>1)):
                            raise SceneError('Invalid scene texture coordinates.')
                        decoded_item['_texture_rgba']=rgba;expected.add(tex_name)
                    copy=vtkPolyData();copy.DeepCopy(mesh);decoded.append((decoded_item,copy));expected.add(name)
                if set(names)!=expected:raise SceneError('Unexpected scene archive entries.')
            check();return manifest,decoded
    except (BadZipFile,KeyError,json.JSONDecodeError,UnicodeDecodeError) as exc:
        raise SceneError('Invalid scene archive.') from exc
