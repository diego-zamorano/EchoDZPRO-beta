"""Sample Web Mercator satellite imagery on terrain vertices."""
import numpy as np
from pyproj import CRS, Transformer
from pyproj.exceptions import ProjError
from .geometry import SceneError


def sample_mosaic_on_terrain(mosaic, terrain, scene, *, check=None, max_vertices=500_000,
                             include_face_coverage=False):
    """Return RGBA at vertices, optionally with conservative face coverage.

    Sampling is nearest pixel, followed by renderer interpolation on each face;
    this is a visual preview, not full-resolution imagery. A mosaic containing
    By default, any missing tile or transparent pixel is rejected. With face
    coverage requested, unavailable imagery remains neutral; coverage is a
    conservative visual approximation under nonlinear CRS transformations.
    No height or source data are changed.
    """
    check = check or (lambda: None)
    check()
    rgba=np.asarray(mosaic.rgba)
    vertices=np.asarray(terrain.vertices)
    faces=np.asarray(terrain.faces)
    if (scene.origin_lon is None or scene.origin_lat is None or vertices.ndim != 2
            or vertices.shape[1] != 3 or len(vertices)>max_vertices
            or faces.ndim != 2 or faces.shape[1] != 3
            or not np.issubdtype(faces.dtype,np.integer)):
        raise SceneError('Invalid referenced terrain or vertex budget.')
    if (rgba.ndim != 3 or rgba.shape[2]!=4 or not rgba.shape[0] or not rgba.shape[1] or rgba.dtype!=np.uint8
            or rgba.shape[0]*rgba.shape[1]>64*256*256 or
            (not include_face_coverage and (mosaic.missing or np.any(rgba[:,:,3]!=255)))):
        raise SceneError('Satellite mosaic has missing or transparent imagery.')
    if faces.size and (faces.min()<0 or faces.max()>=len(vertices)):
        raise SceneError('Invalid terrain face indices.')
    try:
        left,bottom,right,top=map(float,mosaic.bounds)
        if not np.isfinite([left,bottom,right,top]).all() or left>=right or bottom>=top:
            raise SceneError('Invalid satellite mosaic bounds.')
        ids=np.unique(faces.ravel())
        xy=vertices[ids,:2]
        if not np.isfinite(xy).all(): raise SceneError('Terrain faces have missing positions.')
        tx=Transformer.from_crs(CRS.from_user_input(scene.local_crs),'EPSG:3857',
                                always_xy=True,allow_ballpark=False,only_best=True)
        x,y=tx.transform(xy[:,0],xy[:,1],errcheck=True)
        x,y=np.asarray(x),np.asarray(y)
        valid=np.isfinite(x)&np.isfinite(y)&(x>=left)&(x<right)&(y>bottom)&(y<=top)
        if not include_face_coverage and not np.all(valid): raise SceneError('Satellite imagery does not cover the full terrain.')
        col=np.floor((x[valid]-left)*rgba.shape[1]/(right-left)).astype(np.intp)
        row=np.floor((top-y[valid])*rgba.shape[0]/(top-bottom)).astype(np.intp)
        out=np.zeros((len(vertices),4),dtype=np.uint8)
        out[ids[valid]]=rgba[row,col]
        check()
        out.setflags(write=False)
        if include_face_coverage:
            from affine import Affine
            from .imagery import _face_coverage
            affine=Affine((right-left)/rgba.shape[1],0,left,0,-(top-bottom)/rgba.shape[0],top)
            coverage=_face_coverage(vertices,faces,tx,~affine,rgba[:,:,3]!=255,check)
            return out,coverage
        return out
    except (ValueError,TypeError,ProjError) as exc:
        if isinstance(exc,SceneError): raise
        raise SceneError(f'Cannot project satellite imagery: {exc}') from exc
