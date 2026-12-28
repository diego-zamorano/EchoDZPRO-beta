"""Compatibility and coordinate provenance for multi-surface sections."""
import math
from .geometry import SceneError


def horizontal_reference(payload):
    """Document the shift applied to unassigned local metric coordinates."""
    reference=payload.get('local_crs') or 'Unassigned local metric XY'
    if payload.get('origin_lon') is None:
        origin=payload.get('local_origin_xy')
        if (not isinstance(origin,(list,tuple)) or len(origin)!=2 or
                any(type(v) not in (int,float) or not math.isfinite(v) for v in origin)):
            raise SceneError('The unassigned local XY origin is missing.')
        reference+=f'; source XY = local XY + ({origin[0]:.17g}, {origin[1]:.17g}) m; CRS unassigned'
    return reference


def validate_comparison(sources,placement,*,relative_confirmed=False):
    """Allow two surfaces only when a common display reference is explicit.

    Sources have kind terrain/surface and their original vertical_reference.
    No datum transformation or geological equivalence is inferred.
    """
    if not 1<=len(sources)<=2:raise SceneError('Select one or two surfaces.')
    if len(sources)==1:return
    if any(s.get('kind') not in ('terrain','surface') or not isinstance(s.get('vertical_reference'),str)
           or not s['vertical_reference'].strip() for s in sources):
        raise SceneError('Both surfaces require explicit vertical references.')
    terrain=[s for s in sources if s['kind']=='terrain']
    if not terrain:
        if sources[0]['vertical_reference'].strip().casefold()!=sources[1]['vertical_reference'].strip().casefold():
            raise SceneError('Surface vertical references differ.')
        if relative_confirmed is not True:
            raise SceneError('Confirm that both surfaces share the same vertical zero before comparison.')
        return
    if len(terrain)!=1:
        raise SceneError('A documented common vertical placement is required for terrain comparison.')
    surface=next(s for s in sources if s['kind']=='surface')
    if not surface.get('terrain_placement_applied',False):
        raise SceneError('The selected surface has not been placed on the terrain reference.')
    datum=surface.get('absolute_datum') or getattr(placement,'reference',None)
    source=('User-declared per-recording placement' if surface.get('absolute_datum') else getattr(placement,'provenance',None))
    if (not isinstance(datum,str) or not datum.strip() or datum.strip().casefold() in ('unknown','unassigned','relative','none')
            or not isinstance(source,str) or not source.strip()):
        raise SceneError('A documented common vertical placement is required for terrain comparison.')
    known=terrain[0]['vertical_reference'].strip().casefold()
    declared=datum.strip().casefold()
    if ('egm2008' in known and declared!='egm2008') or (
            'egm2008' not in known and 'unknown' not in known and declared!=known):
        raise SceneError('Terrain and display-plane vertical references differ.')
