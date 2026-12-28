"""Bounded, non-executable project scene preferences; never infer vertical datums."""
import json
import math
from .camera_snapshot import validate_camera, same_frame
from .measurement import measure_points

MAX_LAYERS=2000
MAX_BYTES=1024*1024
FRAME_KEYS=('local_crs','origin_lon','origin_lat','local_origin_xy')


def frame_of(payload):
    return {key:payload.get(key) for key in FRAME_KEYS}


def _text(value,limit=1024):
    if not isinstance(value,str) or len(value)>limit or any(ord(c)<32 or ord(c)==127 for c in value):
        raise ValueError('Invalid 3D scene text.')
    return value


def validate(value):
    fields={'version','frame','camera','layers','tracks','labels','measurements','dark','unsupported'}
    if not isinstance(value,dict) or not fields<=set(value) or set(value)-fields-{'terrain','vertical_state'} or type(value['version']) is not int or value['version']!=1:
        raise ValueError('Invalid 3D project scene.')
    frame=value['frame']
    if not isinstance(frame,dict) or set(frame)!=set(FRAME_KEYS):raise ValueError('Invalid 3D frame.')
    if frame['local_crs'] is not None:_text(frame['local_crs'],4096)
    for name in ('origin_lon','origin_lat'):
        x=frame[name]
        if x is not None and (type(x) not in (int,float) or not math.isfinite(x)):raise ValueError('Invalid scene origin.')
    xy=frame['local_origin_xy']
    if xy is not None and (not isinstance(xy,(list,tuple)) or len(xy)!=2 or any(type(x) not in (int,float) or not math.isfinite(x) for x in xy)):
        raise ValueError('Invalid scene origin.')
    validate_camera(value['camera'])
    if type(value['dark']) is not bool:raise ValueError('Invalid scene theme.')
    if 'terrain' in value:
        from .project_terrain import _verify_descriptor
        _verify_descriptor(value['terrain'])
    if 'vertical_state' in value:_validate_vertical_state(value['vertical_state'])
    if not isinstance(value['unsupported'],list) or len(value['unsupported'])>50:raise ValueError('Invalid scene warnings.')
    for text in value['unsupported']:_text(text,512)
    layers=value['layers']; tracks=value['tracks'];labels=value['labels'];measurements=value['measurements']
    if not isinstance(layers,list) or len(layers)>MAX_LAYERS or not isinstance(tracks,list) or len(tracks)>1000 or not isinstance(labels,list) or len(labels)>1000 or not isinstance(measurements,list) or len(measurements)>200:
        raise ValueError('3D project scene exceeds its budget.')
    seen=set()
    for row in layers:
        if not isinstance(row,dict) or set(row)!={'key','visible','opacity','label'} or not isinstance(row['key'],list) or len(row['key'])!=5:
            raise ValueError('Invalid 3D layer state.')
        group,entry,kind,variant,order=row['key']
        for text in (group,entry,kind,variant):_text(text)
        if type(order) is not int or not 0<=order<MAX_LAYERS or type(row['visible']) is not bool or type(row['opacity']) is not int or not 0<=row['opacity']<=100:raise ValueError('Invalid 3D layer setting.')
        _text(row['label'],4096);key=tuple(row['key'])
        if key in seen:raise ValueError('Duplicate 3D layer identity.')
        seen.add(key)
    track_ids=set()
    for item in tracks:
        if not isinstance(item,dict) or set(item)!={'id','requested'} or type(item['requested']) is not bool:raise ValueError('Invalid track state.')
        _text(item['id'])
        if not item['id'].strip() or item['id'] in track_ids:raise ValueError('Invalid or duplicate track identity.')
        track_ids.add(item['id'])
    label_ids=set()
    for item in labels:
        if not isinstance(item,dict) or set(item)!={'id','name','visible'} or type(item['visible']) is not bool:raise ValueError('Invalid label state.')
        _text(item['id']);_text(item['name'],256)
        if not item['id'].strip() or not item['name'].strip() or item['id'] in label_ids:raise ValueError('Invalid label identity or name.')
        label_ids.add(item['id'])
    for rec in measurements:
        if not isinstance(rec,dict) or set(rec)!={'start','end','origin','vertical_reference','provenance'}:raise ValueError('Invalid measurement state.')
        x=rec['origin']
        if type(x) not in (int,float) or not math.isfinite(x) or abs(x)>1e12:raise ValueError('Invalid measurement origin.')
        _text(rec['vertical_reference'],4096);_text(rec['provenance'],4096)
        m=measure_points(rec['start'],rec['end'],vertical_reference=rec['vertical_reference'],provenance=rec['provenance'])
        if any(abs(x)>1e12 for x in (*m.start_m,*m.end_m)):raise ValueError('Measurement exceeds coordinate limit.')
    if len(json.dumps(value,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode('utf-8'))>MAX_BYTES:
        raise ValueError('3D project scene exceeds its byte budget.')
    return value


def _validate_vertical_state(state):
    """Validate recorded declarations, never infer a datum or measured height."""
    if not isinstance(state,dict) or set(state)!={'navigation','sidevu','water'}:
        raise ValueError('Invalid 3D vertical state.')
    from .vertical import place_navigation
    from .water_level import water_level
    import numpy as np
    for key in ('navigation','sidevu'):
        entry=state[key]
        if entry is None:continue
        if not isinstance(entry,dict) or set(entry)!={'height','reference','provenance'}:
            raise ValueError('Invalid 3D vertical placement.')
        height=entry['height']
        if type(height) not in (int,float) or not math.isfinite(height) or abs(height)>10_000_000:
            raise ValueError('Invalid 3D placement height.')
        for field in ('reference','provenance'):_text(entry[field],1024)
        place_navigation(np.zeros((1,3)),elevation_m=height,navigation_datum=entry['reference'],
                         terrain_datum=entry['reference'],provenance=entry['provenance'])
    water=state['water']
    if water is not None:
        if not isinstance(water,dict) or set(water)!={'height','datum','provenance','terrain_datum','visible','opacity'}:
            raise ValueError('Invalid water level state.')
        if type(water['height']) not in (int,float) or type(water['visible']) is not bool or type(water['opacity']) is not int or not 0<=water['opacity']<=100:
            raise ValueError('Invalid water level setting.')
        for field in ('datum','provenance'):_text(water[field],1024)
        if water['terrain_datum'] is not None:_text(water['terrain_datum'],1024)
        water_level(water['height'],water['datum'],water['provenance'],terrain_datum=water['terrain_datum'])
    return state


def _capture_vertical_state(window):
    def placement(value):
        if value is None:return None
        return {'height':float(value.points[0,2]),'reference':value.reference,'provenance':value.provenance}
    water=getattr(window,'_water_level',None)
    record=None
    if water is not None:
        row_data=next(((row,actor,opacity) for row,actor,opacity in window._scene_layers
                       if row.parent() is not None and row.parent().text(0)=='Water level'),None)
        if row_data is None:raise ValueError('Water reference exists without a display layer.')
        row,actor,opacity=row_data
        record={'height':float(water.elevation_m),'datum':water.datum,'provenance':water.provenance,
                'terrain_datum':water.terrain_datum,'visible':bool(actor.GetVisibility()),'opacity':int(opacity.value())}
    state={'navigation':placement(getattr(window,'_vertical_placement',None)),
           'sidevu':placement(getattr(window,'_sidevu_placement',None)),'water':record}
    return _validate_vertical_state(state)


def _layer_key(row, metadata, counters):
    parent=row.parent();group=parent.text(0) if parent is not None else ''
    entry=metadata.get('entry_id') or ''
    base=(group,entry,metadata.get('kind') or '',metadata.get('data_layer') or '')
    order=counters.get(base,0);counters[base]=order+1
    return [*base,order]


def capture_scene(window,payload,resource_root=None):
    """Capture reconstructible layer preferences and explicitly list omissions."""
    rows=[];counters={};unsupported=[]
    terrain_resource=None
    if getattr(window,'_terrain_data',None) is not None:
        if resource_root is None:unsupported.append('DEM and satellite imagery are not saved in the project.')
        else:
            from pathlib import Path
            from .project_terrain import capture,write
            directory=Path(resource_root)
            if directory.is_symlink() or not directory.is_dir():raise ValueError('Invalid private 3D resource staging directory.')
            terrain_resource=write(capture(window),directory/'terrain.npz')
    vertical_state=_capture_vertical_state(window)
    for row,actor,opacity in window._scene_layers:
        m=window._scene_layer_metadata.get(id(row),{});group=row.parent().text(0) if row.parent() is not None else ''
        if group=='Navigation':continue
        if group=='Terrain' and terrain_resource is not None:continue
        if group=='Water level' and vertical_state['water'] is not None:continue
        if not m.get('entry_id') or '[snapshot]' in row.text(0):
            message=f'3D-only layer {group or "unknown"} is not saved.'
            if message not in unsupported:unsupported.append(message)
            continue
        expected_z=0.
        overlay=getattr(window,'_visual_overlay_height',None)
        terrain_visible=any(r.parent() and r.parent().text(0)=='Terrain' and a.GetVisibility()
                            for r,a,_ in window._scene_layers)
        if (overlay is not None and terrain_visible
                and group in ('Waypoints','Seismic curtains','Horizons')):
            expected_z=float(overlay)*float(window._vertical_exaggeration)
        elif group in ('Waypoints','Seismic curtains','Radar curtains','Horizons') and vertical_state['navigation'] is not None:
            expected_z=vertical_state['navigation']['height']*float(window._vertical_exaggeration)
        elif group in ('SideVu plan','SideVu markers') and vertical_state['sidevu'] is not None:
            expected_z=vertical_state['sidevu']['height']*float(window._vertical_exaggeration)
        pos=actor.GetPosition()
        orientation=actor.GetOrientation();origin=actor.GetOrigin();scale=actor.GetScale()
        expected_scale=(1.,1.,float(window._vertical_exaggeration))
        transformed=(any(abs(float(x))>1e-9 for x in (*pos[:2],*orientation,*origin))
                     or abs(float(pos[2])-expected_z)>1e-9
                     or any(not math.isclose(float(a),b,rel_tol=1e-10,abs_tol=1e-9)
                            for a,b in zip(scale,expected_scale))
                     or actor.GetUserMatrix() is not None or actor.GetUserTransform() is not None)
        if transformed:
            msg='Individual layer transforms are not saved in the project.'
            if msg not in unsupported:unsupported.append(msg)
        rows.append(dict(key=_layer_key(row,m,counters),visible=bool(actor.GetVisibility()),opacity=int(opacity.value()),label=row.text(0)))
    track_controller=getattr(window,'_track_visibility',None)
    tracks=[] if track_controller is None else [dict(id=s.entry_id,requested=s.requested) for s in track_controller.states]
    labels=[]
    label_set=getattr(window,'_profile_labels',None)
    if label_set is not None:
        labels=[dict(id=k,name=v['name'],visible=bool(v['visible'] and label_set._all_visible)) for k,v in label_set._records.items()]
    measurement=getattr(window,'_measurement_tool',None);measures=[]
    if measurement is not None:
        for value,origin in measurement.measurements():
            measures.append(dict(start=list(value.start_m),end=list(value.end_m),vertical_reference=value.vertical_reference,provenance=value.provenance,origin=origin))
        if measurement.first is not None:unsupported.append('An unfinished measurement is not saved.')
    value=dict(version=1,frame=frame_of(payload),camera=window._capture_camera(),layers=rows,tracks=tracks,labels=labels,
               measurements=measures,dark=bool(window._scene_theme_button.isChecked()),unsupported=unsupported)
    if any(value is not None for value in vertical_state.values()):value['vertical_state']=vertical_state
    if terrain_resource is not None:value['terrain']=terrain_resource
    return validate(value)


def attach_terrain(value,resource):
    """Attach a completed data-only resource to the captured scene state."""
    import copy
    value=copy.deepcopy(value)
    value['unsupported']=[x for x in value['unsupported'] if x not in (
        'DEM and satellite imagery are not saved in the project.',
        '3D-only layer Terrain is not saved.')]
    value['terrain']=resource
    return validate(value)


def restore_scene(window,payload,value):
    """Restore only when the metric frame matches; return every skipped item."""
    from PySide6.QtCore import Qt, QSignalBlocker
    value=validate(value);warnings=list(value['unsupported'])
    if not same_frame(value['frame'],frame_of(payload)):
        return warnings+['Saved camera, measurements and layer settings were not restored because the metric frame differs or is unknown.']
    if 'terrain' in value:
        from .project_terrain import read,restore
        restore(window,read(value['terrain']))
    if 'vertical_state' in value:
        from .vertical import place_navigation
        from .water_level import water_level
        import numpy as np
        state=value['vertical_state']
        for key,method in (('navigation','_apply_vertical_placement'),('sidevu','_apply_sidevu_placement')):
            item=state[key]
            if item is None:continue
            if getattr(window,'_terrain_data',None) is None:
                warnings.append(f'Saved {key} placement could not be restored without its terrain.')
                continue
            try:
                terrain_reference=window._terrain_data.vertical_reference
                if 'EGM2008' in terrain_reference.upper() and item['reference'].casefold()!='egm2008':
                    raise ValueError('The saved datum does not match the DEM datum.')
                placement=place_navigation(np.zeros((1,3)),elevation_m=item['height'],navigation_datum=item['reference'],
                                           terrain_datum=item['reference'],provenance=item['provenance'])
                getattr(window,method)(placement)
            except (ValueError,TypeError,RuntimeError,MemoryError) as exc:
                warnings.append(f'Saved {key} placement could not be restored: {exc}')
        water=state['water']
        if water is not None:
            try:
                level=water_level(water['height'],water['datum'],water['provenance'],terrain_datum=water['terrain_datum'])
                window._apply_water_level(level)
                row,actor,opacity=next((r,a,o) for r,a,o in window._scene_layers
                                       if r.parent() is not None and r.parent().text(0)=='Water level')
                opacity.setValue(water['opacity'])
                row.setCheckState(0,Qt.CheckState.Checked if water['visible'] else Qt.CheckState.Unchecked)
            except (ValueError,TypeError,RuntimeError,MemoryError,StopIteration) as exc:
                warnings.append(f'Saved water level could not be restored: {exc}')
    window._restore_camera(value['camera'])
    window._scene_theme_button.setChecked(value['dark'])
    counters={};lookup={}
    for row,actor,opacity in window._scene_layers:
        m=window._scene_layer_metadata.get(id(row),{});group=row.parent().text(0) if row.parent() is not None else ''
        if group=='Navigation' or not m.get('entry_id') or '[snapshot]' in row.text(0):continue
        lookup[tuple(_layer_key(row,m,counters))]=(row,actor,opacity)
    missing=0
    for item in value['layers']:
        target=lookup.get(tuple(item['key']))
        if target is None:missing+=1;continue
        row,actor,opacity=target
        opacity.setValue(item['opacity'])
        with QSignalBlocker(window._scene_layers_tree):row.setText(0,item['label'])
        row.setCheckState(0,Qt.CheckState.Checked if item['visible'] else Qt.CheckState.Unchecked)
    if missing:warnings.append(f'{missing} saved 3D layers could not be matched.')
    controller=getattr(window,'_track_visibility',None)
    if controller is not None:
        known={s.entry_id for s in controller.states}
        for item in value['tracks']:
            if item['id'] in known:window._request_navigation((item['id'],),item['requested'])
            else:warnings.append('A saved track was not found.')
    label_set=getattr(window,'_profile_labels',None)
    if label_set is not None:
        known={key for key,_ in label_set.actors}
        for item in value['labels']:
            if item['id'] in known:
                label_set.set_name(item['id'],item['name']);label_set.set_visible(item['id'],item['visible'])
                enabled=getattr(window,'_profile_name_enabled',None)
                if enabled is not None and item['id'] in enabled:enabled[item['id']]=item['visible']
        window._sync_profile_labels()
    measurement=getattr(window,'_measurement_tool',None)
    if measurement is not None:
        # A measurement in an omitted terrain frame cannot safely be recreated.
        if value['measurements'] and any(any(term in w.casefold() for term in ('dem','terrain','placement','water level')) for w in warnings):
            warnings.append('3D measurements were not restored because their vertical frame may be unavailable.')
        else:measurement.restore_measurements(value['measurements'],value['camera']['exaggeration'])
    window._vtk_renderer.ResetCameraClippingRange();window._vtk_widget.GetRenderWindow().Render()
    return list(dict.fromkeys(warnings))
