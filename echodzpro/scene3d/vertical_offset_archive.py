"""Validated metadata for display-only Z offsets in scene ZIPs.

The visual matrix reproduces a read-only image; validation does not make an
imported offset editable or establish a common measurement reference.
"""
import math
import numpy as np

from .geometry import SceneError
from .vertical_offset import VerticalDisplayOffset, _finite, _scale


def display_offset_notice(offset_m, base_z_m):
    offset=_finite(offset_m,'vertical display offset')
    base=_finite(base_z_m,'base vertical position')
    return (f'Visual Z offset {offset:.17g} m relative to base {base:.17g} m before VE; '
            'not applied to native VTP geometry and not an elevation or datum.')


def offset_record(offset, *, base_z_m):
    """Build an optional versioned manifest field without changing the actor."""
    if not isinstance(offset,VerticalDisplayOffset):raise SceneError('A validated display offset is required.')
    base=_finite(base_z_m,'base vertical position')
    return {'version':1,'kind':'relative-display','offset_m':offset.offset_m,'base_z_m':base}


def validate_offset_record(layer, camera, *, layer_key):
    """Validate optional metadata against an unparented axis-aligned matrix.

    Returns ``None`` for an older archive without the optional field. This
    prototype deliberately rejects a parent transform, Z rotation or shear;
    those cases require a different independently validated decomposition.
    All numbers are metres and the matrix represents the VE recorded in the
    archive camera. Validation never adds the offset a second time. The host
    supplies a distinct logical identity for each independent imported layer;
    the metadata does not establish a shared physical measurement frame.
    """
    if not isinstance(layer,dict) or not isinstance(camera,dict):raise SceneError('Invalid scene metadata.')
    if 'visual_vertical_offset' not in layer:return None
    record=layer['visual_vertical_offset']
    if (not isinstance(record,dict) or set(record)!={'version','kind','offset_m','base_z_m'}
            or type(record['version']) is not int or record['version']!=1
            or record['kind']!='relative-display'
            or any(type(record[key]) not in (int,float) for key in ('offset_m','base_z_m'))):
        raise SceneError('Invalid visual vertical offset metadata.')
    offset=VerticalDisplayOffset(layer_key,record['offset_m'])
    base=_finite(record['base_z_m'],'base vertical position')
    if layer.get('parent_visual_matrix') is not None:
        raise SceneError('Parent transforms are not supported for this visual offset schema.')
    ve=_scale(camera.get('vertical_exaggeration'))
    value=layer.get('visual_matrix')
    if (not isinstance(value,list) or len(value)!=4 or
            any(not isinstance(row,list) or len(row)!=4 or any(type(v) not in (int,float) for v in row) for row in value)):
        raise SceneError('Invalid visual offset matrix.')
    matrix=np.asarray(value,dtype=float)
    if not np.isfinite(matrix).all() or not np.array_equal(matrix[3],[0.,0.,0.,1.]):
        raise SceneError('Invalid visual offset matrix.')
    if (not np.allclose(matrix[2,:3],[0.,0.,ve],rtol=1e-12,atol=1e-9)
            or not np.allclose(matrix[:2,2],[0.,0.],rtol=0.,atol=1e-9)
            or not math.isclose(matrix[2,3],offset.position_z(base_z_m=base,vertical_exaggeration=ve),
                                rel_tol=1e-12,abs_tol=1e-9)):
        raise SceneError('Visual offset metadata does not match the actor matrix and VE.')
    provenance=layer.get('provenance')
    if not isinstance(provenance,str) or display_offset_notice(offset.offset_m,base) not in provenance:
        raise SceneError('Visual offset provenance is missing.')
    return offset,base
