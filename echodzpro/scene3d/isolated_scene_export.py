"""Experimental process-isolated scene export; not wired to the 3D viewer.

The process exchanges JSON, NPY and raw RGBA in a caller-owned private
temporary directory. No pickle, source-project code or user-supplied commands
are loaded. The child writes inside that directory; only a successful child
can cause the parent to atomically replace the requested destination.
"""
from pathlib import Path
import json
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import time

from .geometry import SceneError
from .import_scene import MAX_ARCHIVE_BYTES, MAX_LAYER_BYTES, MAX_EXPANDED_BYTES, MAX_MANIFEST_BYTES
from .polydata_transport import MAX_BYTES, read_polydata, write_polydata
from .texture_payload import validate_rgba_texture

MAX_FILES=8192
MAX_LAYERS=1000
MAX_TEXTURE_BYTES=64*1024**2
MAX_WORK_BYTES=2*1024**3


def _decode_json(raw):
    def pairs(items):
        result={}
        for key,value in items:
            if key in result:raise ValueError('duplicate key')
            result[key]=value
        return result
    def constant(value):raise ValueError('non-finite value')
    try:
        return json.loads(raw,object_pairs_hook=pairs,parse_constant=constant)
    except (ValueError,UnicodeError,RecursionError) as exc:
        raise SceneError('Invalid scene transport manifest.') from exc


def _load_json(path, limit):
    if path.is_symlink():raise SceneError('Symlinks are not allowed in scene transport.')
    try:
        with path.open('rb') as stream:raw=stream.read(limit+1)
        if len(raw)>limit:raise SceneError('Scene transport manifest exceeds budget.')
        return _decode_json(raw)
    except OSError as exc:raise SceneError('Invalid scene transport manifest.') from exc


def _write_json(path,value):
    try:raw=json.dumps(value,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode('utf-8')
    except (TypeError,ValueError,UnicodeError,RecursionError) as exc:
        raise SceneError('Scene metadata must be bounded JSON data.') from exc
    if len(raw)>MAX_MANIFEST_BYTES:raise SceneError('Scene transport manifest exceeds budget.')
    with path.open('xb') as stream:stream.write(raw)


def _tree_size(root, *, max_bytes):
    """Bound private transport files and reject symlinks/junctions."""
    total=0; count=0
    for path in root.rglob('*'):
        count+=1
        if count>MAX_FILES:raise SceneError('Scene transport has too many files.')
        if path.is_symlink() or path.is_junction():
            raise SceneError('Links are not allowed in scene transport.')
        if path.is_file():
            total+=path.stat().st_size
            if total>max_bytes:raise SceneError('Scene transport exceeds byte budget.')
        elif not path.is_dir():raise SceneError('Unsupported scene transport entry.')
    return total,count


def _prepare(root,layers,horizontal_reference,camera,*,max_transfer_bytes,check,progress):
    from vtkmodules.vtkCommonDataModel import vtkPolyData
    if (not isinstance(layers,list) or not 1<=len(layers)<=MAX_LAYERS or
            not isinstance(horizontal_reference,str) or not horizontal_reference.strip() or
            len(horizontal_reference)>4096 or not isinstance(camera,dict)):
        raise SceneError('Invalid scene transport metadata.')
    manifest={'version':1,'horizontal_reference':horizontal_reference,'camera':camera,'layers':[]}
    texture_total=0;used=0;file_count=0
    for index,item in enumerate(layers):
        check()
        if not isinstance(item,dict) or not isinstance(item.get('data'),vtkPolyData):
            raise SceneError('Every scene part must contain vtkPolyData.')
        geometry=f'poly-{index:06d}'
        remaining=max_transfer_bytes-used
        if remaining<4096:raise SceneError('Scene transport exceeds byte budget.')
        write_polydata(item['data'],root/geometry,max_bytes=remaining,check=check)
        size,count=_tree_size(root/geometry,max_bytes=remaining)
        used+=size;file_count+=count+1
        if file_count>=MAX_FILES:raise SceneError('Scene transport has too many files.')
        metadata={key:value for key,value in item.items() if key not in ('data','texture')}
        if any(not isinstance(key,str) for key in metadata):raise SceneError('Invalid scene layer metadata.')
        texture=None
        if item.get('texture') is not None:
            width,height,rgba=validate_rgba_texture(item['texture'])
            texture_total+=len(rgba)
            if texture_total>MAX_TEXTURE_BYTES:raise SceneError('Scene textures exceed transport budget.')
            used+=len(rgba);file_count+=1
            if used>max_transfer_bytes or file_count>=MAX_FILES:
                raise SceneError('Scene transport exceeds byte or file budget.')
            name=f'texture-{index:06d}.rgba'
            with (root/name).open('xb') as stream:stream.write(rgba)
            texture={'file':name,'width':width,'height':height}
        manifest['layers'].append({'geometry':geometry,'metadata':metadata,'texture':texture})
        if progress:progress('prepare',index+1,len(layers))
    _write_json(root/'input.json',manifest)
    used+=(root/'input.json').stat().st_size;file_count+=1
    if used>max_transfer_bytes or file_count>MAX_FILES:
        raise SceneError('Scene transport exceeds byte or file budget.')
    check()
    return used


def _child(root, *, max_transfer_bytes):
    """Validate and reconstruct the private scene, then run the VTK exporter."""
    if root.is_symlink() or root.is_junction() or not root.is_dir():
        raise SceneError('Invalid scene transport directory.')
    _tree_size(root,max_bytes=max_transfer_bytes)
    manifest=_load_json(root/'input.json',MAX_MANIFEST_BYTES)
    if (not isinstance(manifest,dict) or set(manifest)!={'version','horizontal_reference','camera','layers'} or
            type(manifest['version']) is not int or manifest['version']!=1 or
            not isinstance(manifest['horizontal_reference'],str) or not manifest['horizontal_reference'].strip() or
            len(manifest['horizontal_reference'])>4096 or not isinstance(manifest['camera'],dict) or
            not isinstance(manifest['layers'],list) or not 1<=len(manifest['layers'])<=MAX_LAYERS):
        raise SceneError('Invalid scene transport metadata.')
    layers=[]; texture_total=0
    for index,record in enumerate(manifest['layers']):
        if (not isinstance(record,dict) or set(record)!={'geometry','metadata','texture'} or
                record['geometry']!=f'poly-{index:06d}' or not isinstance(record['metadata'],dict) or
                'data' in record['metadata'] or 'texture' in record['metadata']):
            raise SceneError('Invalid scene layer transport record.')
        item=dict(record['metadata'])
        item['data']=read_polydata(root/record['geometry'],max_bytes=max_transfer_bytes)
        texture=record['texture']
        if texture is not None:
            if (not isinstance(texture,dict) or set(texture)!={'file','width','height'} or
                    texture['file']!=f'texture-{index:06d}.rgba' or
                    type(texture['width']) is not int or type(texture['height']) is not int or
                    min(texture['width'],texture['height'])<2 or
                    texture['width']*texture['height']>240_000):
                raise SceneError('Invalid scene texture transport record.')
            size=texture['width']*texture['height']*4
            texture_total+=size
            if texture_total>MAX_TEXTURE_BYTES:raise SceneError('Scene textures exceed transport budget.')
            path=root/texture['file']
            if path.is_symlink():raise SceneError('Symlinks are not allowed in scene transport.')
            try:
                with path.open('rb') as stream:rgba=stream.read(size+1)
            except OSError as exc:raise SceneError('Missing scene texture.') from exc
            if len(rgba)!=size:raise SceneError('Invalid scene texture length.')
            item['texture']={'width':texture['width'],'height':texture['height'],'rgba':rgba}
            validate_rgba_texture(item['texture'])
        layers.append(item)
    from .export_scene import export_scene
    return export_scene(layers,root/'result.zip',horizontal_reference=manifest['horizontal_reference'],
                        camera=manifest['camera'],reserve_bytes=0)


def _verify_archive(path,check):
    """Bound and verify ZIP data in the parent without running a VTK reader."""
    from zipfile import ZipFile,BadZipFile
    from .import_scene import _vtp_preflight
    try:
        with ZipFile(path) as archive:
            infos=archive.infolist();names=[info.filename for info in infos]
            if len(infos)>2*MAX_LAYERS+1 or len(set(names))!=len(names) or 'manifest.json' not in names:
                raise SceneError('Invalid isolated scene archive entries.')
            if archive.getinfo('manifest.json').file_size>MAX_MANIFEST_BYTES:
                raise SceneError('Isolated scene manifest exceeds budget.')
            manifest=_decode_json(archive.read('manifest.json'))
            if (not isinstance(manifest,dict) or manifest.get('format')!='EchoDZPRO 3D scene interchange' or
                    type(manifest.get('version')) is not int or manifest['version']!=1 or
                    not isinstance(manifest.get('horizontal_reference'),str) or not manifest['horizontal_reference'].strip() or
                    not isinstance(manifest.get('camera'),dict) or not isinstance(manifest.get('layers'),list) or
                    not 1<=len(manifest['layers'])<=MAX_LAYERS):
                raise SceneError('Invalid isolated scene manifest.')
            expected={'manifest.json'};expanded_total=0;disk_total=0;texture_total=0
            for index,item in enumerate(manifest['layers']):
                check()
                if not isinstance(item,dict):raise SceneError('Invalid isolated scene layer.')
                name=f'layers/{index+1:04d}.vtp'
                if item.get('file')!=name or name not in names:raise SceneError('Invalid isolated scene layer identity.')
                if any(not isinstance(item.get(k),str) or not 0<len(item[k])<=4096 for k in ('name','group','vertical_reference','provenance')):
                    raise SceneError('Invalid isolated scene layer metadata.')
                info=archive.getinfo(name);disk_total+=info.file_size
                if info.file_size>MAX_LAYER_BYTES or disk_total>MAX_ARCHIVE_BYTES:
                    raise SceneError('Isolated scene layer exceeds budget.')
                raw=archive.read(info)
                if hashlib.sha256(raw).hexdigest()!=item.get('sha256'):
                    raise SceneError('Isolated scene layer checksum mismatch.')
                _,expanded=_vtp_preflight(raw,max_expanded=MAX_EXPANDED_BYTES)
                expanded_total+=expanded
                if expanded_total>MAX_EXPANDED_BYTES:raise SceneError('Isolated scene exceeds memory budget.')
                expected.add(name)
                texture=item.get('texture')
                if texture is not None:
                    tex_name=f'textures/{index+1:04d}.rgba'
                    if (not isinstance(texture,dict) or texture.get('file')!=tex_name or tex_name not in names or
                            type(texture.get('width')) is not int or type(texture.get('height')) is not int or
                            min(texture['width'],texture['height'])<2 or texture['width']*texture['height']>240_000):
                        raise SceneError('Invalid isolated scene texture identity.')
                    info=archive.getinfo(tex_name);size=texture['width']*texture['height']*4
                    texture_total+=size;disk_total+=size;expanded_total+=size
                    if (info.file_size!=size or texture_total>MAX_TEXTURE_BYTES or disk_total>MAX_ARCHIVE_BYTES or
                            expanded_total>MAX_EXPANDED_BYTES):raise SceneError('Isolated scene texture exceeds budget.')
                    if hashlib.sha256(archive.read(info)).hexdigest()!=texture.get('sha256'):
                        raise SceneError('Isolated scene texture checksum mismatch.')
                    expected.add(tex_name)
            if set(names)!=expected:raise SceneError('Unexpected isolated scene archive entries.')
    except SceneError:raise
    except (OSError,BadZipFile,KeyError,ValueError,UnicodeError) as exc:
        raise SceneError('Invalid isolated scene archive.') from exc


def export_scene_isolated(layers,path,*,horizontal_reference,camera,check=None,progress=None,
                          max_transfer_bytes=MAX_EXPANDED_BYTES,max_work_bytes=1024**3,
                          reserve_bytes=256*1024**2):
    """Experimental synchronous API intended to run in a cancellable worker.

    Its own child performs all VTK writer/reader operations. The input must
    already be an immutable snapshot. `check` raises on cancellation, including
    while the child is running. `progress(stage, done, total)` is optional.
    The current launcher support is intentionally source-Python only.
    """
    from vtkmodules.vtkCommonDataModel import vtkPolyData
    check=check or (lambda:None)
    if (type(max_transfer_bytes) is not int or not 4096<=max_transfer_bytes<=MAX_EXPANDED_BYTES or
            type(max_work_bytes) is not int or not 16384<=max_work_bytes<=MAX_WORK_BYTES or
            type(reserve_bytes) is not int or reserve_bytes<0):
        raise SceneError('Invalid isolated export budgets.')
    if getattr(sys,'frozen',False):
        raise SceneError('The packaged child launcher is not integrated yet.')
    target=Path(path)
    if target.suffix.lower()!='.zip' or not target.parent.is_dir():
        raise SceneError('Scene export requires a ZIP filename in an existing folder.')
    if not isinstance(layers,list) or not 1<=len(layers)<=MAX_LAYERS:
        raise SceneError('A nonempty bounded list of layers is required.')
    estimate=0
    for item in layers:
        check()
        if not isinstance(item,dict) or not isinstance(item.get('data'),vtkPolyData):
            raise SceneError('Every scene part must contain vtkPolyData.')
        estimate+=max(4096,int(item['data'].GetActualMemorySize())*1024)
        if item.get('texture') is not None:estimate+=len(validate_rgba_texture(item['texture'])[2])
        if estimate>max_transfer_bytes:raise SceneError('Scene exceeds transport memory budget.')
    # Allow room for parent snapshots, child reconstruction and export copies.
    if estimate*4>max_work_bytes or shutil.disk_usage(target.parent).free<estimate*5+reserve_bytes:
        raise SceneError('Insufficient isolated export memory or disk budget.')
    child=None
    with tempfile.TemporaryDirectory(prefix='.echodzpro-isolated-',dir=target.parent) as directory:
        root=Path(directory)
        try:
            transferred=_prepare(root,layers,horizontal_reference,camera,max_transfer_bytes=max_transfer_bytes,
                                 check=check,progress=progress)
            if transferred*4>max_work_bytes or shutil.disk_usage(target.parent).free<transferred*4+reserve_bytes:
                raise SceneError('Insufficient isolated export memory or disk budget.')
            check()
            command=[sys.executable,'-m','echodzpro.scene3d.isolated_scene_export','--child',str(root),str(max_transfer_bytes)]
            flags=getattr(subprocess,'CREATE_NO_WINDOW',0) if os.name=='nt' else 0
            child=subprocess.Popen(command,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL,creationflags=flags)
            if progress:progress('export',0,1)
            while child.poll() is None:
                check();time.sleep(.05)
            check()
            if child.returncode!=0:
                status=_load_json(root/'status.json',8192) if (root/'status.json').is_file() else {}
                message=status.get('error','Child process failed.') if isinstance(status,dict) else 'Child process failed.'
                raise SceneError('Isolated scene export failed: '+str(message)[:2000])
            result=root/'result.zip'
            if result.is_symlink() or not result.is_file() or result.stat().st_size>MAX_ARCHIVE_BYTES:
                raise SceneError('Isolated scene export produced no valid archive.')
            _verify_archive(result,check)
            if progress:progress('export',1,1)
            check();os.replace(result,target)
            return target
        finally:
            if child is not None and child.poll() is None:
                child.terminate()
                try:child.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    child.kill();child.wait()


def _main(argv):
    if len(argv)!=3 or argv[0]!='--child':return 2
    root=Path(argv[1])
    try:
        budget=int(argv[2])
        if not 4096<=budget<=MAX_EXPANDED_BYTES:raise SceneError('Invalid child transport budget.')
        _child(root,max_transfer_bytes=budget)
    except Exception as exc:
        try:_write_json(root/'status.json',{'error':str(exc)[:2000]})
        except Exception:pass
        return 1
    return 0


if __name__=='__main__':
    raise SystemExit(_main(sys.argv[1:]))
