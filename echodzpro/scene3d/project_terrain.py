"""Data-only, bounded persistent terrain mesh snapshots (no Python pickles)."""
from dataclasses import dataclass
from pathlib import Path
from zipfile import ZipFile, ZIP_STORED
import hashlib, math
import numpy as np

MAX_RESOURCE_BYTES=256*1024**2
MAX_POINTS=1_000_000
MAX_FACES=2_000_000

@dataclass(frozen=True)
class TerrainSnapshot:
    arrays: dict
    metadata: dict


def _mesh(vertices,faces):
    v=np.asarray(vertices);f=np.asarray(faces)
    if v.ndim!=2 or v.shape[1]!=3 or not 1<=len(v)<=MAX_POINTS or v.dtype.kind!='f':raise ValueError('Invalid saved terrain vertices.')
    if f.ndim!=2 or f.shape[1]!=3 or len(f)>MAX_FACES or f.dtype.kind not in 'iu':raise ValueError('Invalid saved terrain triangles.')
    if np.isinf(v).any() or (len(f) and (np.min(f)<0 or np.max(f)>=len(v))):raise ValueError('Invalid saved terrain mesh.')
    for start in range(0,len(f),65536):
        if not np.isfinite(v[f[start:start+65536]]).all():raise ValueError('Invalid saved terrain mesh.')
    return v,f


def capture(window):
    """Snapshot native DEM and its actual display triangles/colors in GUI thread."""
    from vtkmodules.util.numpy_support import vtk_to_numpy
    terrain=window._terrain_data
    if terrain is None:return None
    matches=[(row,actor,opacity) for row,actor,opacity in window._scene_layers if row.parent() is not None and row.parent().text(0)=='Terrain']
    if len(matches)!=1:raise ValueError('Terrain scene identity is ambiguous.')
    row,visual,opacity=matches[0];parts=getattr(visual,'parts',())
    if not 1<=len(parts)<=2:raise ValueError('Terrain visual parts cannot be preserved.')
    estimated=np.asarray(terrain.vertices).nbytes+np.asarray(terrain.faces).nbytes
    for part in parts:
        mapper=part.GetMapper();data=mapper.GetInput() if mapper else None
        if data is None:raise ValueError('Terrain visual geometry unavailable.')
        estimated+=int(data.GetNumberOfPoints())*32+int(data.GetNumberOfPolys())*32
    if estimated>MAX_RESOURCE_BYTES:raise ValueError('Terrain exceeds project resource memory budget.')
    arrays={'vertices':np.array(terrain.vertices,copy=True),'faces':np.array(terrain.faces,copy=True)}
    _mesh(arrays['vertices'],arrays['faces'])
    meta={'source':terrain.source,'vertical_reference':terrain.vertical_reference,'warnings':list(terrain.warnings),
          'shape':list(terrain.shape),'style':getattr(window,'_terrain_style','neutral'),
          'satellite':bool(getattr(window,'_terrain_satellite',False)),
          'overlay_height':getattr(window,'_visual_overlay_height',None),
          'visible':bool(visual.GetVisibility()),'opacity':int(opacity.value()),'parts':[]}
    for i,part in enumerate(parts):
        if part.GetTexture() is not None:raise ValueError('Terrain texture object is not supported for project save.')
        mapper=part.GetMapper();data=mapper.GetInput() if mapper else None
        if data is None or data.GetPoints() is None:raise ValueError('Terrain visual geometry unavailable.')
        vertices=np.array(vtk_to_numpy(data.GetPoints().GetData()),copy=True)
        packed=np.asarray(vtk_to_numpy(data.GetPolys().GetData()))
        if packed.size%4 or np.any(packed.reshape(-1,4)[:,0]!=3):raise ValueError('Terrain contains non-triangular cells.')
        faces=np.array(packed.reshape(-1,4)[:,1:],dtype=np.int64,copy=True)
        _mesh(vertices,faces);arrays[f'v{i}']=vertices;arrays[f'f{i}']=faces
        colors=data.GetPointData().GetScalars() if mapper.GetScalarVisibility() else None
        if colors is not None:
            rgba=np.array(vtk_to_numpy(colors),copy=True)
            if rgba.dtype!=np.uint8 or rgba.shape!=(len(vertices),4):raise ValueError('Terrain colors are not RGBA bytes.')
            arrays[f'c{i}']=rgba
        prop=part.GetProperty();meta['parts'].append({'colored':colors is not None,'representation':int(prop.GetRepresentation()),
                'color':list(map(float,prop.GetColor())),'line_width':float(prop.GetLineWidth())})
    if sum(a.nbytes for a in arrays.values())>MAX_RESOURCE_BYTES:raise ValueError('Terrain exceeds project resource memory budget.')
    return TerrainSnapshot(arrays,meta)


def write(snapshot,path,*,check=lambda:None):
    """Stream arrays to private staging archive and return exact identity."""
    from numpy.lib.format import write_array
    path=Path(path)
    if path.exists() or path.is_symlink():raise FileExistsError('Terrain staging file exists.')
    if not isinstance(snapshot,TerrainSnapshot):raise ValueError('Invalid terrain snapshot.')
    try:
        with ZipFile(path,'x',ZIP_STORED,allowZip64=True) as z:
            for name,array in snapshot.arrays.items():
                check()
                with z.open(name+'.npy','w',force_zip64=True) as f:write_array(f,np.ascontiguousarray(array),allow_pickle=False)
        check()
        size=path.stat().st_size
        if size>MAX_RESOURCE_BYTES:raise ValueError('Terrain resource exceeds project byte budget.')
        h=hashlib.sha256()
        with path.open('rb') as f:
            while True:
                check();chunk=f.read(1024*1024)
                if not chunk:break
                h.update(chunk)
        digest=h.hexdigest()
        return {'path':str(path),'sha256':digest,'bytes':size,'metadata':snapshot.metadata}
    except BaseException:
        path.unlink(missing_ok=True);raise


def _verify_descriptor(record):
    import re
    if not isinstance(record,dict) or set(record)!={'path','sha256','bytes','metadata'}:raise ValueError('Invalid terrain resource descriptor.')
    if not isinstance(record['path'],str) or not record['path'] or '\x00' in record['path'] or len(record['path'])>32768:raise ValueError('Invalid terrain resource path.')
    if not isinstance(record['sha256'],str) or not re.fullmatch('[0-9a-f]{64}',record['sha256']):raise ValueError('Invalid terrain resource digest.')
    if type(record['bytes']) is not int or not 1<=record['bytes']<=MAX_RESOURCE_BYTES:raise ValueError('Invalid terrain resource size.')
    m=record['metadata']; keys={'source','vertical_reference','warnings','shape','style','satellite','overlay_height','visible','opacity','parts'}
    if not isinstance(m,dict) or set(m)!=keys:raise ValueError('Invalid terrain display metadata.')
    if any(not isinstance(m[k],str) or not m[k].strip() or len(m[k])>4096 for k in ('source','vertical_reference','style')):raise ValueError('Invalid terrain source or style.')
    if m['style'] not in ('neutral','elevation','wireframe','satellite'):raise ValueError('Unsupported terrain display style.')
    if not isinstance(m['warnings'],list) or len(m['warnings'])>100 or any(not isinstance(s,str) or len(s)>4096 for s in m['warnings']):raise ValueError('Invalid terrain warnings.')
    if not isinstance(m['shape'],list) or len(m['shape'])!=2 or any(type(x) is not int or x<0 or x>1_000_000 for x in m['shape']):raise ValueError('Invalid terrain grid shape.')
    if type(m['satellite']) is not bool or type(m['visible']) is not bool or type(m['opacity']) is not int or not 0<=m['opacity']<=100:raise ValueError('Invalid terrain visibility.')
    h=m['overlay_height']
    if h is not None and (type(h) not in (int,float) or not math.isfinite(h) or abs(h)>1e12):raise ValueError('Invalid terrain overlay.')
    if not isinstance(m['parts'],list) or not 1<=len(m['parts'])<=2:raise ValueError('Invalid terrain part count.')
    for p in m['parts']:
        if not isinstance(p,dict) or set(p)!={'colored','representation','color','line_width'} or type(p['colored']) is not bool or type(p['representation']) is not int or p['representation'] not in (0,1,2):raise ValueError('Invalid terrain display part.')
        if not isinstance(p['color'],list) or len(p['color'])!=3 or any(type(c) not in (int,float) or not math.isfinite(c) or not 0<=c<=1 for c in p['color']):raise ValueError('Invalid terrain color.')
        if type(p['line_width']) not in (int,float) or not math.isfinite(p['line_width']) or not 0<p['line_width']<=100:raise ValueError('Invalid terrain line width.')
    return record


def read(record,*,check=lambda:None):
    """Check identity and each NPY header before allocating numeric arrays."""
    from numpy.lib import format as fmt
    _verify_descriptor(record);path=Path(record['path'])
    if path.is_symlink() or not path.is_file() or path.stat().st_size!=record['bytes']:raise ValueError('Terrain resource missing or changed.')
    with path.open('rb') as f:
        h=hashlib.sha256()
        while True:
            check();chunk=f.read(1024*1024)
            if not chunk:break
            h.update(chunk)
    if h.hexdigest()!=record['sha256']:raise ValueError('Terrain resource checksum mismatch.')
    expected={'vertices.npy','faces.npy'}
    for i,p in enumerate(record['metadata']['parts']):
        expected|={f'v{i}.npy',f'f{i}.npy'}
        if p['colored']:expected.add(f'c{i}.npy')
    arrays={};total=0
    with ZipFile(path) as z:
        infos=z.infolist()
        if {i.filename for i in infos}!=expected or len(infos)!=len(expected):raise ValueError('Unexpected terrain resource entries.')
        for info in infos:
            check();total+=info.file_size
            if info.file_size>MAX_RESOURCE_BYTES or total>MAX_RESOURCE_BYTES or info.compress_type!=ZIP_STORED:raise ValueError('Terrain resource exceeds its budget.')
            with z.open(info) as f:
                version=fmt.read_magic(f)
                if version==(1,0):shape,fortran,dtype=fmt.read_array_header_1_0(f,max_header_size=4096)
                elif version==(2,0):shape,fortran,dtype=fmt.read_array_header_2_0(f,max_header_size=4096)
                else:raise ValueError('Unsupported terrain NPY version.')
                if dtype.hasobject or dtype.kind not in 'fiu' or len(shape)!=2 or any(type(x) is not int or x<0 or x>MAX_FACES for x in shape):raise ValueError('Invalid terrain array header.')
                count=math.prod(shape)
                if count*dtype.itemsize>MAX_RESOURCE_BYTES or count*dtype.itemsize!=info.file_size-f.tell():raise ValueError('Invalid terrain array size.')
            with z.open(info) as f:arrays[info.filename[:-4]]=np.load(f,allow_pickle=False,max_header_size=4096)
    _mesh(arrays['vertices'],arrays['faces'])
    for i,p in enumerate(record['metadata']['parts']):
        v,f=_mesh(arrays[f'v{i}'],arrays[f'f{i}'])
        if p['colored'] and (arrays[f'c{i}'].dtype!=np.uint8 or arrays[f'c{i}'].shape!=(len(v),4)):raise ValueError('Invalid terrain RGBA.')
    return TerrainSnapshot(arrays,record['metadata'])


def restore(window,snapshot,*,check=lambda:None):
    """Install stored display mesh and terrain exactly without network calls."""
    from .terrain import Terrain
    from .terrain_render import TerrainActors,build_terrain_actors
    meta=snapshot.metadata;a=snapshot.arrays
    if meta['overlay_height'] is not None:
        heights=a['vertices'][:,2];heights=heights[np.isfinite(heights)]
        if not len(heights) or abs(float(np.median(heights))-meta['overlay_height'])>1e-8:
            raise ValueError('Terrain overlay height differs from saved state.')
    terrain=Terrain(a['vertices'],a['faces'],meta['source'],meta['vertical_reference'],tuple(meta['warnings']),tuple(meta['shape']))
    textured=neutral=None;textured_faces=neutral_faces=0
    for i,p in enumerate(meta['parts']):
        check();mesh=Terrain(a[f'v{i}'],a[f'f{i}'],meta['source'],meta['vertical_reference'],(),(0,0))
        built=build_terrain_actors(mesh,a.get(f'c{i}'),neutral_color=tuple(p['color']),check=check)
        actor=built.textured if p['colored'] else built.neutral
        if actor is None:raise ValueError('Saved terrain display part is empty.')
        actor.GetProperty().SetRepresentation(p['representation']);actor.GetProperty().SetLineWidth(p['line_width'])
        if p['colored']:
            if textured is not None:raise ValueError('Duplicate colored terrain parts.')
            textured=actor;textured_faces=len(a[f'f{i}'])
        else:
            if neutral is not None:raise ValueError('Duplicate neutral terrain parts.')
            neutral=actor;neutral_faces=len(a[f'f{i}'])
    actors=TerrainActors(textured,neutral,textured_faces,neutral_faces,0)
    window._install_terrain(terrain,actors,bool(textured),satellite=meta['satellite'],style=meta['style'],visual_overlay=meta['overlay_height'] is not None)
    for row,actor,opacity in window._scene_layers:
        if row.parent() is not None and row.parent().text(0)=='Terrain':
            opacity.setValue(meta['opacity'])
            from PySide6.QtCore import Qt
            row.setCheckState(0,Qt.CheckState.Checked if meta['visible'] else Qt.CheckState.Unchecked)
            break
