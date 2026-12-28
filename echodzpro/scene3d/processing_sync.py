"""Safety checks for refreshing 3D processing without replacing the scene."""


def changed_processing(previous, current):
    """Return changed entry ids only when the remaining snapshot is identical.

    ``None`` means a general scene refresh is required; an empty tuple means no
    processing changed. Snapshot entries are immutable and compared by identity
    for scientific sources, pickings and processing recipes.
    """
    from echodzpro.domain.profile import Modality
    from .launch import _same_waypoint_inputs
    if previous is None or current is None or previous[0] is not current[0]:return None
    old,old_refs,old_active=previous[1];new,new_refs,new_active=current[1]
    if (old_refs!=new_refs or old_active!=new_active or len(old)!=len(new)
            or previous[3]!=current[3]
            or not _same_waypoint_inputs(previous[4],current[4])):return None
    changed=[]
    for before,after in zip(old,new):
        if (before.id!=after.id or before.profile is not after.profile
                or before.catalog is not after.catalog or before.surface_reference is not after.surface_reference
                or before.surface_csv_sha256!=after.surface_csv_sha256):return None
        if before.processing is not after.processing:
            if after.profile.modality is Modality.SIDEVU:return None
            changed.append(after.id)
    # A changed display style needs the same bounded refresh as processing.
    # Geometry changes still require a complete scene refresh.
    before_options,after_options=previous[2],current[2]
    if before_options.keys()!=after_options.keys():return None
    for key,option in before_options.items():
        other=after_options[key]
        if option[:5]!=other[:5]:return None
        if option[5:]!=other[5:] and key not in changed:
            if not any(entry.id==key for entry in new):return None
            changed.append(key)
    return tuple(changed)


def processed_updates(payload, entries, changed_ids):
    """Require an actual processed curtain whenever a visible stack exists."""
    changed=set(changed_ids)
    by_id={entry.id:entry for entry in entries}
    if len(changed)!=len(changed_ids) or not changed.issubset(by_id):
        raise ValueError('Invalid processing update targets.')
    updates=[]
    for entry_id in changed_ids:
        matches=[c for c in payload['curtains'] if c.get('entry_id')==entry_id and c['data_layer']=='PROCESSED']
        visible=any(layer.visible for layer in by_id[entry_id].processing.layers)
        if len(matches)!=(1 if visible else 0):
            raise ValueError(f'Cannot prepare the current processed curtain for {by_id[entry_id].path}.')
        originals=[c for c in payload['curtains'] if c.get('entry_id')==entry_id and c['data_layer']=='ORIGINAL']
        if not visible and len(originals)!=1:
            raise ValueError(f'Cannot prepare the current original curtain for {by_id[entry_id].path}.')
        updates.append({'entry_id':entry_id,'curtain':matches[0] if matches else None,
                        'original':originals[0] if not visible else None})
    return updates
