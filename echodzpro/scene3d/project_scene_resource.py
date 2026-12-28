"""Safe project-owned terrain resources, with immutable content identity."""
import copy,hashlib,os,tempfile
from pathlib import Path
from .project_terrain import _verify_descriptor,MAX_RESOURCE_BYTES


def _digest(path,token):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        while True:
            token.check();chunk=f.read(1024*1024)
            if not chunk:break
            h.update(chunk)
    return h.hexdigest()


def resolve(record,base,*,staging=None,token):
    """Only a project-local basename or exact private staging file is allowed."""
    _verify_descriptor(record);p=Path(record['path'])
    if p.is_absolute():
        if staging is None:raise ValueError('Absolute terrain resource paths are not allowed in project files.')
        root=Path(staging)
        if root.is_symlink() or not root.is_dir() or p.parent!=root or p.name!='terrain.npz' or not root.name.startswith('.echo-scene-'):
            raise ValueError('Terrain resource is outside its private staging directory.')
    else:
        if base is None or p.name!=str(p) or p.name in ('.','..') or not p.name.lower().endswith('.npz'):
            raise ValueError('Invalid project terrain resource location.')
        root=Path(base)
        if root.is_symlink() or not root.is_dir():raise ValueError('Project terrain directory is unavailable.')
        p=root/p
    if p.is_symlink() or not p.is_file() or p.stat().st_size!=record['bytes']:
        raise ValueError('Saved terrain resource is missing or changed.')
    if _digest(p,token)!=record['sha256']:raise ValueError('Saved terrain resource checksum mismatch.')
    return p


class Materialized:
    def __init__(self,state,target=None,created=False):self.state,self.target,self.created=state,target,created
    def rollback(self):
        if self.created and self.target is not None:
            try:self.target.unlink(missing_ok=True)
            except OSError:pass


def materialize(scene,project,destination,token):
    """Copy into an immutable, content-addressed project sibling, never overwrite."""
    state=copy.deepcopy(scene);record=state.get('terrain')
    if record is None:return Materialized(state)
    source=resolve(record,getattr(project,'_scene3d_base',None),staging=getattr(project,'_scene3d_staging_root',None),token=token)
    destination=Path(destination);name=destination.stem+'_3D_'+record['sha256'][:20]+'.npz';target=destination.parent/name
    if target.is_symlink():raise ValueError('Terrain resource destination is a symbolic link.')
    existed=target.exists();created=False;temp=None
    try:
        if existed:
            if not target.is_file() or target.stat().st_size!=record['bytes'] or _digest(target,token)!=record['sha256']:
                raise ValueError('A different terrain resource already occupies the destination.')
        else:
            with tempfile.NamedTemporaryFile(prefix='.echo-resource-',suffix='.tmp',dir=destination.parent,delete=False) as f:
                temp=Path(f.name)
                with source.open('rb') as inp:
                    while True:
                        token.check();chunk=inp.read(1024*1024)
                        if not chunk:break
                        f.write(chunk)
                f.flush();os.fsync(f.fileno())
            if temp.stat().st_size!=record['bytes'] or _digest(temp,token)!=record['sha256']:
                raise ValueError('Terrain resource changed during save.')
            token.check()
            os.link(temp,target);created=True
        state['terrain']['path']=name
        return Materialized(state,target,created)
    except BaseException:
        if created:target.unlink(missing_ok=True)
        raise
    finally:
        if temp is not None:temp.unlink(missing_ok=True)
