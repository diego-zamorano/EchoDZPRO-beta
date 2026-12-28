"""Start the 3D snapshot viewer in a separate local process."""
import json
import os
from pathlib import Path
import struct
import sys
from uuid import uuid4

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, QTimer, QThread, Qt, Signal, QEventLoop
from PySide6.QtNetwork import QLocalServer
from PySide6.QtWidgets import QDialog, QLabel, QProgressBar, QPushButton, QVBoxLayout
from echodzpro.readers.io import CancellationToken, Cancelled
from .geometry import build_scene
from .worker import MAX_PACKET, MAX_POINTS, validate_payload

MAX_CURTAIN_TRANSFER = 8 * 1024 * 1024
MAX_PROJECT_SCENE = 1024 * 1024


def _inputs(window, side_entry_id=None):
    from echodzpro.domain.profile import Modality
    active = window.session.active
    if active is None:
        raise ValueError("Open a recording with navigation first.")
    # Keep all vertical sonar channels and one SideVu navigation track per
    # recording. Both individual sides are independently projected below.
    # Prefer the explicitly selected/active side as the representative.
    selected={}
    for entry in window.session.entries:
        if entry.profile.modality is Modality.SIDEVU:
            key=entry.profile.source.sha256
            if (key not in selected or entry.id==side_entry_id or
                    (entry.id==active.id and selected[key]!=side_entry_id)):
                selected[key]=entry.id
    entries = tuple(entry for entry in window.session.entries
                    if entry.profile.modality is not Modality.SIDEVU or
                    selected.get(entry.profile.source.sha256)==entry.id or entry.id==active.id)
    refs = {e.profile.source: window.track_plot.source_reference(e.profile) for e in entries}
    return entries,refs,active.id


def _curtain_options(window, entries):
    from echodzpro.domain.profile import Modality
    from echodzpro.ui.seismic_display import SeismicDisplay
    result={}
    active=window.session.active
    for entry in entries:
        if entry.profile.modality is not Modality.SEISMICS:
            continue
        state=window.plot._display_states.get((entry.profile.source,False))
        cfg=(window.plot.seismic_display if active is not None and active.profile.source == entry.profile.source
             else state[4] if state is not None else SeismicDisplay())
        from echodzpro.ui.palettes import SEISMIC_DEFAULT
        is_active=active is not None and active.id==entry.id
        if is_active:
            plot=window.plot
            name=getattr(plot,'_palette',SEISMIC_DEFAULT)
            inverse=getattr(plot,'_palette_inverse',False)
            brightness=getattr(plot,'_brightness',0.)
            contrast=getattr(plot,'_contrast',1.)
            levels=getattr(plot,'_levels',None)
            levels=None if levels is None else tuple(float(x) for x in levels)
        else:
            name,inverse,brightness,contrast=(state[:4] if state is not None else (SEISMIC_DEFAULT,False,0.,1.))
            levels=None
        name=name or SEISMIC_DEFAULT
        brightness=0. if brightness is None else brightness
        contrast=1. if contrast is None else contrast
        style=(name,bool(inverse),float(brightness),float(contrast),bool(cfg.symmetric),levels)
        result[entry.id]=(cfg.water_velocity,cfg.bottom_id,cfg.percentile,cfg.reverse_polarity,cfg.sediment_velocity,style)
    return result


def _radar_options(window,entries):
    from echodzpro.domain.profile import Modality
    from echodzpro.ui.radar_display import RadarDisplay
    result={}
    active=window.session.active
    for entry in entries:
        if entry.profile.modality not in (Modality.GPR,Modality.AIRBORNE):
            continue
        cfg=(window.plot.radar_display if active is not None and active.profile.source==entry.profile.source
             else window.plot._radar_states.get(entry.profile.source,RadarDisplay()))
        result[entry.id]=(cfg.velocity,cfg.zero_ns,cfg.offset_m)
    return result


def _side_inputs(window, selected_id=None):
    from echodzpro.domain.profile import Modality
    active=(window.session.active if selected_id is None else
            next((e for e in window.session.entries if e.id==selected_id),None))
    if active is None or active.profile.modality is not Modality.SIDEVU:
        return ((),{},None)
    digest=active.profile.source.sha256
    entries=tuple(e for e in window.session.entries if e.profile.modality is Modality.SIDEVU
                  and e.profile.source.sha256==digest)
    refs={e.profile.source:window.track_plot.source_reference(e.profile) for e in entries}
    return entries,refs,active.id


def _all_side_inputs(window):
    """Snapshot both SideVu sides of every loaded recording without prompts."""
    from echodzpro.domain.profile import Modality
    entries=tuple(e for e in window.session.entries if e.profile.modality is Modality.SIDEVU)
    refs={e.profile.source:window.track_plot.source_reference(e.profile) for e in entries}
    active=window.session.active
    return entries,refs,(active.id if active is not None and active.profile.modality is Modality.SIDEVU else None)


def _airborne_timing(window,entries):
    from echodzpro.domain.profile import Modality
    settings=getattr(window,'_airborne_3d_timing',{})
    result={}
    active=getattr(getattr(window,'session',None),'active',None)
    surface_active=bool(getattr(getattr(window,'plot',None),'airborne_surface_active',False))
    for entry in entries:
        if entry.profile.modality is Modality.AIRBORNE:
            value=settings.get(entry.profile.source)
            result[entry.id]=('stored_axis',None) if value is None else (value.mode,value.provenance)
            if surface_active and active is not None and active.id==entry.id:
                result[entry.id]+=('surface_relative',getattr(entry,'surface_reference',None),
                                   getattr(entry,'surface_csv_sha256',None))
    return result


def _side_style(window):
    if not _side_inputs(window)[0]:
        return None
    from echodzpro.ui.palettes import palette
    name=window.plot._palette
    colors=palette(name,window.plot._palette_inverse).tolist()
    levels=tuple(float(v) for v in window.plot._levels)
    return name,colors,levels


def _sonar_options(window, entries=None):
    from echodzpro.domain.profile import Modality
    from echodzpro.ui.palettes import palette,RSD_DEFAULT
    active=window.session.active
    if active is None:return {}
    entries=window.session.entries if entries is None else entries
    result={}
    for entry in entries:
        if entry.profile.modality not in (Modality.TRADITIONAL,Modality.CLEARVU):continue
        if entry.id==active.id:
            name=window.plot._palette
            result[entry.id]=(name,palette(name,window.plot._palette_inverse).tolist(),
                              tuple(float(v) for v in window.plot._levels))
        else:
            state=window.plot._display_states.get((entry.profile.source,False))
            name,inverse,brightness,contrast=(state[:4] if state is not None else (RSD_DEFAULT,False,0.,1.))
            # Levels are computed from this channel's bounded curtain samples,
            # never borrowed from the currently displayed unrelated profile.
            result[entry.id]=(name,palette(name,inverse).tolist(),None,brightness,contrast)
    return result


def _sonar_style(item,option):
    name,colors,display_levels=option[:3]
    if display_levels is None:
        import numpy as np
        from echodzpro.ui.viewer import levels
        from echodzpro.ui.palettes import adjusted_levels
        brightness,contrast=option[3:5]
        display_levels=adjusted_levels(levels(np.asarray(item['amplitudes'],dtype=float)),brightness,contrast)
    item.update(palette_name=name,colors=colors,display_levels=list(display_levels))


def _seismic_style(item, style, *, use_active_levels):
    """Snapshot a file's display-only palette and brightness/contrast."""
    import numpy as np
    from echodzpro.ui.palettes import palette, adjusted_levels
    name,inverse,brightness,contrast,symmetric,active_levels=style
    if use_active_levels and active_levels is not None:
        display_levels=active_levels
    elif symmetric:
        display_levels=adjusted_levels((-item['clip'],item['clip']),brightness,contrast)
    else:
        # A bounded geometry preview is the available source for an inactive
        # asymmetric display; it is not a scientific amplitude transformation.
        a=np.asarray(item['amplitudes'],dtype=float)
        q=(100.-float(item['clip_percentile']))/2.
        lo,hi=map(float,np.percentile(a,[q,100.-q]))
        if lo>=hi:lo,hi=-item['clip'],item['clip']
        display_levels=adjusted_levels((lo,hi),brightness,contrast)
    item.update(palette_name=name,colors=palette(name,inverse).tolist(),display_levels=list(display_levels))


def _remove_texture_preserving_uniform(item,uniform_mesh,reason):
    """Restore a previously prepared mesh when a scene budget drops texture."""
    import numpy as np
    if uniform_mesh is not None:
        ids,inverse=np.unique(uniform_mesh.faces.ravel(),return_inverse=True)
        amplitudes=uniform_mesh.amplitudes[ids]
        if item.get('display_reversed'):amplitudes=-amplitudes
        item.update(vertices=uniform_mesh.vertices[ids].tolist(),
                    faces=inverse.reshape(-1,3).tolist(),amplitudes=amplitudes.tolist(),
                    trace_indices=uniform_mesh.trace_indices[ids].tolist())
    item.pop('texture',None)
    item.pop('detail_source',None)
    item['texture_note']=reason


def _reserved_curtain_vertices(item,uniform_mesh):
    if uniform_mesh is None:return len(item['vertices'])
    import numpy as np
    return max(len(item['vertices']),len(np.unique(uniform_mesh.faces)))


def _waypoint_inputs(window):
    from echodzpro.ui.sidevu import side_of
    project=window.session.project
    if project is None:return ()
    entries=window.session.entries;items=[]
    for entry in entries:
        for paired in (False,True):
            marks=tuple(mark for mark in project.marks(entry.id,paired) if mark.kind!='brush')
            if not marks:continue
            side=side_of(entry.profile)
            partner=next((other for other in entries if other.id!=entry.id and
                other.profile.source.sha256==entry.profile.source.sha256 and side_of(other.profile) in ('Port','Starboard')
                and side_of(other.profile)!=side),None) if paired and side in ('Port','Starboard') else None
            reference=window.track_plot.source_reference(entry.profile)
            partner_ref=window.track_plot.source_reference(partner.profile) if partner is not None else None
            items.append((entry,paired,marks,partner,reference,partner_ref))
    return tuple(items)


def _same_waypoint_inputs(a,b):
    return len(a)==len(b) and all(x[0].id==y[0].id and x[0].profile is y[0].profile and
        x[1]==y[1] and x[2]==y[2] and ((x[3] is None and y[3] is None) or
        (x[3] is not None and y[3] is not None and x[3].id==y[3].id and x[3].profile is y[3].profile)) and
        x[4:]==y[4:] for x,y in zip(a,b))


def _payload(entries, refs, active_id, check=None, curtain_options=None, radar_options=None, side_inputs=None, side_style=None, airborne_timing=None, sonar_options=None, side_bottom=None, waypoint_inputs=(), basemap_enabled=False, recorded_ids=()):
    from echodzpro.ui.map_model import TRACK_TYPES, track_type
    from .geometry import SceneError,navigation_work_budget
    scene = build_scene(entries, refs, active_id, max_points=MAX_POINTS,
                        max_work_bytes=navigation_work_budget(),check=check)
    tracks=[]
    for track in scene.tracks:
        entry=next(e for e in entries if e.id == track.entry_id)
        data=dict(name=track.name, modality=track.modality, entry_id=track.entry_id,
                           points=track.points.tolist(), positions=track.positions.tolist(), segments=[list(s) for s in track.segments],
                           active=track.entry_id == active_id,
                           color=TRACK_TYPES[track_type(entry.profile)])
        if track.modality in ('Traditional','ClearVu','SideVu'):
            data['recording_id']=entry.profile.source.sha256
        tracks.append(data)
    origin = (f"Local origin: {scene.origin_lon:.6f}°, {scene.origin_lat:.6f}°"
              if scene.origin_lon is not None else "Local XY; geographic reference unassigned")
    description = (f"{origin} | {scene.displayed_points:,} of {scene.original_points:,} navigation points. "
                   + " | ".join(scene.warnings))
    curtains=[]
    horizons=[]
    # Adaptive textured seismic curtains keep their already-built uniform
    # alternatives out of the payload until all transfer limits are known.
    # Their total retained vertices are reserved in the 50k scene budget.
    uniform_meshes={}
    option_ids=set(curtain_options or ()) | set(radar_options or ()) | set(sonar_options or ())
    by_scene_id={entry.id:entry for entry in entries}
    curtain_units=sum(1+int(any(layer.visible for layer in by_scene_id[track.entry_id].processing.layers))
                      for track in scene.tracks if track.entry_id in option_ids)
    shared_curtain_budget=min(10000,max(64,50000//max(1,curtain_units)))
    # Texture resolution is separate from mesh geometry but shares a bounded
    # scene-wide pixel allowance across original and processed variants.
    texture_budget=min(200000,max(4,800000//max(1,curtain_units)))
    if curtain_options:
        import numpy as np
        from .curtain_payload import prepare_curtain
        from .geometry import SceneError
        candidates=[track for track in scene.tracks if track.entry_id in curtain_options]
        by_id={entry.id:entry for entry in entries}
        budget=shared_curtain_budget
        used=0
        used_vertices=0
        horizon_vertices=0
        horizon_bytes=0
        for track in candidates:
            if check is not None:check()
            entry=next(e for e in entries if e.id==track.entry_id)
            option=curtain_options[track.entry_id]
            velocity,bottom,percentile,reverse=option[:4]
            sediment=option[4] if len(option)>4 else None
            bottom_values=None
            if bottom is not None:
                try:
                    if entry.catalog is None or sediment is None:raise ValueError('bottom picking or sediment velocity is unavailable')
                    bottom_values=entry.catalog.project(bottom)[0]
                except (KeyError,ValueError,TypeError) as exc:
                    description+=f" | {track.name}: two-velocity curtain omitted: {exc}"
                    continue
            depth_options=dict(bottom_ms=bottom_values,sediment_velocity_m_s=sediment if bottom is not None else None,
                               bottom_horizon_id=bottom)
            try:
                fallback=[]
                item=prepare_curtain(entry.profile,track,velocity_m_s=velocity,reference_z_m=0.,
                    vertical_reference="Relative zero-time plane; not water level or a vertical datum",
                    max_vertices=budget,check=check,clip_percentile=percentile,max_texture_pixels=texture_budget,
                    _uniform_sink=fallback.append,**depth_options)
                item["entry_id"]=entry.id
                if reverse:item["amplitudes"]=[-v for v in item["amplitudes"]]
                item["display_reversed"]=bool(reverse)
                item["clip_percentile"]=float(percentile)
                clip=float(item.pop('source_clip'))
                item["clip"]=clip if clip>0 else 1.
                if len(option)>5:
                    _seismic_style(item,option[5],use_active_levels=(entry.id==active_id and not any(layer.visible for layer in entry.processing.layers)))
                size=len(json.dumps(item,allow_nan=False,separators=(",",":")).encode("utf-8"))
                if used+size>MAX_CURTAIN_TRANSFER and 'texture' in item:
                    _remove_texture_preserving_uniform(item,fallback[0] if fallback else None,
                                                       'Texture omitted: scene transfer budget.')
                    fallback.clear()
                    size=len(json.dumps(item,allow_nan=False,separators=(",",":")).encode("utf-8"))
                reserved=_reserved_curtain_vertices(item,fallback[0] if fallback else None)
                if used+size>MAX_CURTAIN_TRANSFER or used_vertices+reserved>50000:
                    raise SceneError("Combined curtain transfer budget exceeded")
                used+=size
                used_vertices+=reserved
                curtains.append(item)
                if fallback:uniform_meshes[id(item)]=fallback[0]
                if item.get('texture_note'):
                    description+=f" | {track.name} ORIGINAL: {item['texture_note']}"
            except SceneError as exc:
                description+=f" | {track.name}: curtain omitted: {exc}"
            if any(layer.visible for layer in entry.processing.layers):
                from .processed_curtain import prepare_processed_curtain
                try:
                    fallback=[]
                    item=prepare_processed_curtain(entry,track,velocity_m_s=velocity,reference_z_m=0.,
                        vertical_reference="Relative zero-time plane; not water level or a vertical datum",
                        max_vertices=budget,check=check,clip_percentile=percentile,max_texture_pixels=texture_budget,
                        _uniform_sink=fallback.append,**depth_options)
                    item["entry_id"]=entry.id
                    if reverse:item["amplitudes"]=[-v for v in item["amplitudes"]]
                    item["display_reversed"]=bool(reverse)
                    item["clip_percentile"]=float(percentile)
                    clip=float(item.pop('source_clip'))
                    item["clip"]=clip if clip>0 else 1.
                    if len(option)>5:
                        _seismic_style(item,option[5],use_active_levels=(entry.id==active_id))
                    size=len(json.dumps(item,allow_nan=False,separators=(",",":")).encode("utf-8"))
                    if used+size>MAX_CURTAIN_TRANSFER and 'texture' in item:
                        _remove_texture_preserving_uniform(item,fallback[0] if fallback else None,
                                                           'Texture omitted: scene transfer budget.')
                        fallback.clear()
                        size=len(json.dumps(item,allow_nan=False,separators=(",",":")).encode("utf-8"))
                    reserved=_reserved_curtain_vertices(item,fallback[0] if fallback else None)
                    if used+size>MAX_CURTAIN_TRANSFER or used_vertices+reserved>50000:
                        raise SceneError("Combined curtain transfer budget exceeded")
                    used+=size
                    used_vertices+=reserved
                    curtains.append(item)
                    if fallback:uniform_meshes[id(item)]=fallback[0]
                    if item.get('texture_note'):
                        description+=f" | {track.name} PROCESSED: {item['texture_note']}"
                except (SceneError,ValueError,MemoryError,OSError) as exc:
                    description+=f" | {track.name}: processed curtain omitted: {exc}"
            if entry.catalog is not None:
                from .horizon_payload import prepare_horizon
                for horizon in entry.catalog.horizons:
                    if not horizon.picks:
                        continue
                    try:
                        line=prepare_horizon(entry.catalog,horizon.id,track,velocity_m_s=velocity,reference_z_m=0.,
                            vertical_reference="Relative zero-time plane; not water level or a vertical datum",check=check,**depth_options)
                        line["entry_id"]=entry.id
                        line["profile_name"]=track.name
                        line["visible"]=horizon.visible
                        size=len(json.dumps(line,allow_nan=False,separators=(",",":")).encode("utf-8"))
                        if horizon_vertices+len(line["vertices"])>50000 or horizon_bytes+size>4*1024*1024:
                            raise SceneError("Combined horizon transfer budget exceeded")
                        horizon_vertices+=len(line["vertices"])
                        horizon_bytes+=size
                        horizons.append(line)
                    except (SceneError,ValueError) as exc:
                        description+=f" | {track.name}, {horizon.name}: horizon omitted: {exc}"
    if radar_options:
        import numpy as np
        from .radar_curtain_payload import prepare_gpr_curtain, prepare_airborne_curtain
        from echodzpro.domain.profile import Modality
        from .geometry import SceneError
        used_vertices=sum(_reserved_curtain_vertices(item,uniform_meshes.get(id(item))) for item in curtains)
        used=sum(len(json.dumps(item,allow_nan=False,separators=(',',':')).encode()) for item in curtains)
        candidates=[track for track in scene.tracks if track.entry_id in radar_options]
        by_id={entry.id:entry for entry in entries}
        budget=shared_curtain_budget
        for track in candidates:
            if check:check()
            velocity,zero,offset=radar_options[track.entry_id]
            if velocity is None:
                description+=f" | {track.name}: radar curtain omitted; propagation velocity is unknown"
                continue
            entry=by_id[track.entry_id]
            surface_ns=None;surface_provenance=None
            if entry.profile.modality is Modality.AIRBORNE:
                timing=(airborne_timing or {}).get(entry.id,('stored_axis',None))
                delay_mode,provenance=timing[:2]
                if len(timing)>2:
                    try:
                        if len(timing)!=5 or timing[2]!='surface_relative':raise SceneError('Invalid surface reference selection.')
                        from .airborne_surface import aligned_surface_times
                        surface_ns=aligned_surface_times(entry.profile,timing[3],check=check)
                        surface_provenance=('Project surface reference'+('; CSV SHA-256 '+timing[4] if timing[4] else ''))
                    except (SceneError,ValueError,TypeError) as exc:
                        description+=f' | {track.name}: surface-relative radar omitted: {exc}'
                        continue
            try:
                if entry.profile.modality is Modality.AIRBORNE:
                    item=prepare_airborne_curtain(entry.profile,track,velocity_m_s=velocity*1e9,
                        delay_mode=delay_mode,delay_provenance=provenance,max_vertices=budget,check=check,
                        surface_ns=surface_ns,surface_provenance=surface_provenance)
                else:
                    mode='physical' if zero is not None else 'instrument_relative'
                    item=prepare_gpr_curtain(entry.profile,track,velocity_m_s=velocity*1e9,
                        zero_ns=zero,offset_m=offset,mode=mode,max_vertices=budget,check=check)
                item.update(entry_id=entry.id,display_reversed=False,clip_percentile=99.,active=entry.id==active_id)
                clip=float(np.percentile(np.abs(item['amplitudes']),99.))
                item['clip']=clip if clip>0 else 1.
                size=len(json.dumps(item,allow_nan=False,separators=(',',':')).encode())
                if used+size>8*1024*1024 or used_vertices+len(item['vertices'])>50000:
                    raise SceneError('Combined curtain transfer budget exceeded')
                curtains.append(item); used+=size; used_vertices+=len(item['vertices'])
            except (SceneError,ValueError) as exc:
                description+=f" | {track.name}: radar curtain omitted: {exc}"
            entry=by_id[track.entry_id]
            if any(layer.visible for layer in entry.processing.layers):
                from .processed_radar import prepare_processed_gpr,prepare_processed_airborne
                try:
                    if entry.profile.modality is Modality.AIRBORNE:
                        item=prepare_processed_airborne(entry,track,velocity_m_s=velocity*1e9,
                            delay_mode=delay_mode,delay_provenance=provenance,max_vertices=budget,check=check,
                            surface_ns=surface_ns,surface_provenance=surface_provenance)
                    else:
                        mode='physical' if zero is not None else 'instrument_relative'
                        item=prepare_processed_gpr(entry,track,velocity_m_s=velocity*1e9,zero_ns=zero,
                            offset_m=offset,mode=mode,max_vertices=budget,check=check)
                    item.update(entry_id=entry.id,display_reversed=False,clip_percentile=99.,active=entry.id==active_id)
                    clip=float(np.percentile(np.abs(item['amplitudes']),99.))
                    item['clip']=clip if clip>0 else 1.
                    size=len(json.dumps(item,allow_nan=False,separators=(',',':')).encode())
                    if used+size>8*1024*1024 or used_vertices+len(item['vertices'])>50000:
                        raise SceneError('Combined curtain transfer budget exceeded')
                    curtains.append(item);used+=size;used_vertices+=len(item['vertices'])
                except (SceneError,ValueError,MemoryError) as exc:
                    description+=f" | {track.name}: processed radar curtain omitted: {exc}"
    if sonar_options:
        from .sonar_curtain import prepare_sonar_curtain
        from .geometry import SceneError
        candidates=[track for track in scene.tracks if track.entry_id in sonar_options]
        by_id={entry.id:entry for entry in entries}
        budget=shared_curtain_budget
        for track in candidates:
            if check:check()
            entry=by_id[track.entry_id]
            stacks=[None]
            if any(layer.visible for layer in entry.processing.layers): stacks.append(entry.processing)
            for stack in stacks:
                try:
                    active_original=(entry.id==active_id and stack is None and len(stacks)==1)
                    item=prepare_sonar_curtain(entry.profile,track,reference_z_m=0.,
                        vertical_reference='Relative acoustic range; not physical depth or vertical datum',
                        max_vertices=budget,processing=stack,check=check,detail_texture=active_original)
                    if entry.id==active_id and stack is not None:
                        item['texture_note']='Processed sonar detail texture unavailable; using bounded mesh.'
                    if 'texture' in item:
                        prior=sum(c['texture']['width']*c['texture']['height'] for c in curtains if 'texture' in c)
                        if prior+item['texture']['width']*item['texture']['height']>800000:
                            item.pop('texture')
                            item['texture_note']='Detail texture omitted: scene pixel budget; using bounded mesh.'
                    item.update(entry_id=entry.id,active=entry.id==active_id,display_reversed=False,
                                clip_percentile=99.,clip=1.)
                    _sonar_style(item,sonar_options[track.entry_id])
                    total=sum(_reserved_curtain_vertices(c,uniform_meshes.get(id(c))) for c in curtains)+len(item['vertices'])
                    size=sum(len(json.dumps(c,allow_nan=False,separators=(',',':')).encode()) for c in curtains)
                    size+=len(json.dumps(item,allow_nan=False,separators=(',',':')).encode())
                    if size>8*1024*1024 and 'texture' in item:
                        item.pop('texture')
                        item['texture_note']='Detail texture omitted: scene transfer budget; using bounded mesh.'
                        size=sum(len(json.dumps(c,allow_nan=False,separators=(',',':')).encode()) for c in curtains)
                        size+=len(json.dumps(item,allow_nan=False,separators=(',',':')).encode())
                    if total>50000 or size>8*1024*1024:
                        raise SceneError('Combined curtain transfer budget exceeded')
                    curtains.append(item)
                    if item.get('texture_note'):description+=f" | {track.name}: {item['texture_note']}"
                except (SceneError,ValueError,MemoryError) as exc:
                    kind='processed sonar' if stack is not None else 'sonar'
                    description+=f' | {track.name}: {kind} curtain omitted: {exc}'
    if radar_options or sonar_options:
        from echodzpro.domain.profile import Modality
        from .geometry import SceneError
        from .horizon_multimodal import prepare_multimodal_horizon
        used_points=sum(len(line['vertices']) for line in horizons)
        used_bytes=sum(len(json.dumps(line,allow_nan=False,separators=(',',':')).encode()) for line in horizons)
        for track in scene.tracks:
            if check:check()
            entry=next(e for e in entries if e.id==track.entry_id)
            if entry.catalog is None:continue
            if entry.profile.modality is Modality.GPR and radar_options and entry.id in radar_options:
                velocity,zero,offset=radar_options[entry.id]
                if velocity is None:continue
                mode='physical' if zero is not None else 'instrument_relative'
                reference=('Relative GPR depth from explicit time zero; not an absolute vertical datum' if zero is not None else
                           'Instrument-relative equivalent distance; not physical depth or vertical datum')
            elif entry.profile.modality in (Modality.TRADITIONAL,Modality.CLEARVU) and sonar_options and entry.id in sonar_options:
                velocity,zero,offset,mode=None,None,0.,'physical'
                reference='Relative acoustic range; not physical depth or vertical datum'
            else:continue
            for horizon in entry.catalog.horizons:
                if not horizon.picks:continue
                try:
                    line=prepare_multimodal_horizon(entry.catalog,horizon.id,track,reference_z_m=0.,
                        vertical_reference=reference,velocity_m_ns=velocity,zero_ns=zero,offset_m=offset,
                        mode=mode,check=check)
                    line.update(entry_id=entry.id,profile_name=track.name,visible=horizon.visible,
                                radar_mode=mode if entry.profile.modality is Modality.GPR else None,
                                zero_ns=zero,offset_m=offset,velocity_m_s=velocity*1e9 if velocity is not None else None)
                    size=len(json.dumps(line,allow_nan=False,separators=(',',':')).encode())
                    if used_points+len(line['vertices'])>50000 or used_bytes+size>4*1024*1024:
                        raise SceneError('Combined horizon transfer budget exceeded')
                    horizons.append(line);used_points+=len(line['vertices']);used_bytes+=size
                except (SceneError,ValueError) as exc:
                    description+=f' | {track.name}, {horizon.name}: horizon omitted: {exc}'
    sidevu=[]
    if side_inputs and side_inputs[0]:
        from types import SimpleNamespace
        from .sidevu_scene import prepare_sidevu_scene
        token=SimpleNamespace(check=check) if check else None
        result=prepare_sidevu_scene(scene,side_inputs[0],side_inputs[1],token=token,
                                    max_points=30000,max_bytes=3*1024*1024,bottom_selection=side_bottom)
        sidevu=[item for group in result.groups for item in group]
        # Both sides refer to the selected acquisition, not necessarily the
        # active 2D profile in a mixed-modality project. Only bind the layer
        # to a SideVu track that actually survived scene preparation.
        track_by_recording={}
        for track in scene.tracks:
            if track.modality!='SideVu':continue
            key=track.source.sha256
            if key not in track_by_recording or track.entry_id==side_inputs[2]:
                track_by_recording[key]=track.entry_id
        for item in sidevu:
            side_id=track_by_recording.get(item['recording_id'])
            if side_id is None:
                raise SceneError('SideVu projection has no matching navigation track.')
            item['entry_id']=side_id
        if side_style is not None:
            name,colors,levels=side_style
            for item in sidevu:
                if item['entry_id']==side_inputs[2]:
                    item['palette_name']=name
                    item['colors']=colors
                    item['display_levels']=levels
        if result.warnings:description+=' | '+' | '.join(result.warnings)
    recorded=[]
    if recorded_ids:
        from .recorded_bottom import recorded_bottom_line
        from .geometry import SceneError
        if (not isinstance(recorded_ids,(tuple,list)) or any(not isinstance(i,str) for i in recorded_ids)
                or len(set(recorded_ids))!=len(recorded_ids)):
            raise SceneError('Invalid recorded-bottom selection.')
        by_id={entry.id:entry for entry in entries}
        if any(i not in by_id for i in recorded_ids):raise SceneError('Recorded-bottom source is unavailable.')
        if len({by_id[i].profile.source.sha256 for i in recorded_ids})!=len(recorded_ids):
            raise SceneError('Choose only one recorded-bottom channel per recording.')
        tracks_by_id={track.entry_id:track for track in scene.tracks}
        used=0
        for entry_id in recorded_ids:
            if check:check()
            if entry_id not in tracks_by_id:
                description+=f' | {by_id[entry_id].path.name}: recorded bottom omitted; navigation unavailable';continue
            entry=by_id[entry_id];track=tracks_by_id[entry_id]
            try:
                line=recorded_bottom_line(entry.profile,track,interpretation='depth_below_transducer',check=check)
                vertices=[];segments=[];positions=[]
                for a,b in line.segments:
                    start=len(vertices);vertices.extend(line.vertices[a:b].tolist());positions.extend(line.positions[a:b].tolist())
                    segments.append([start,len(vertices)])
                if used+len(vertices)>50000:raise SceneError('Recorded-bottom transfer budget exceeded.')
                recorded.append({'entry_id':entry.id,'profile_name':track.name,'name':'Recorded bottom',
                    'color':'#00ffff','vertices':vertices,'positions':positions,'segments':segments,
                    'vertical_reference':line.vertical_reference,'provenance':line.provenance})
                used+=len(vertices)
            except SceneError as exc:description+=f' | {track.name}: recorded bottom omitted: {exc}'
        if not recorded:raise SceneError('No supported recorded-bottom lines could be prepared.')
    from .waypoints import prepare_waypoints
    side_source=next((item['recording_id'] for item in sidevu if item['entry_id']==active_id),None)
    waypoints,omitted=prepare_waypoints(scene,waypoint_inputs,check=check,side_source_sha=side_source)
    if omitted:description+=f' | {omitted} waypoint(s) omitted: invalid, unreferenced or over display budget'
    if curtains:
        description+=' | Reduced curtain geometry approximates navigation; positions between mesh columns can differ from recorded GPS.'
    from .picking_cut_payload import prepare_cut_pickings,validate_cut_pickings
    cut_pickings,cut_notices=prepare_cut_pickings(entries,curtains,airborne_timing=airborne_timing,check=check)
    if cut_notices:description+=' | '+' | '.join(cut_notices)
    by_id={entry.id:entry for entry in entries}
    for item in (*curtains,*horizons):
        entry=by_id.get(item.get('entry_id'))
        if entry is not None and entry.profile.modality.value in ('Traditional','ClearVu'):
            item['recording_id']=entry.profile.source.sha256
    from .rsd_recording_identity import select_rsd_modes
    rsd_modes,missing_modes=select_rsd_modes(tracks)
    for recording_id,mode in missing_modes:
        name=next(track['name'] for track in tracks if track.get('recording_id')==recording_id)
        description+=f' | {name}: no Traditional channel; defaulting to {mode}'
    payload=dict(version=1, tracks=tracks, curtains=curtains, horizons=horizons, sidevu=sidevu, waypoints=waypoints, recorded_bottom=recorded, cut_pickings=cut_pickings, description=description,rsd_modes=rsd_modes,
                 basemap_enabled=bool(basemap_enabled and scene.origin_lon is not None and scene.origin_lat is not None),
                 origin_lon=scene.origin_lon, origin_lat=scene.origin_lat,
                 local_crs=scene.local_crs, local_origin_xy=scene.local_origin_xy)
    # Preserve geometry and other modalities before discarding their layers
    # solely to make room for an optional high-detail display texture.
    textures_removed=0
    payload_size=len(json.dumps(payload,allow_nan=False,separators=(',',':')).encode('utf-8'))
    if payload_size>MAX_PACKET-128 and cut_pickings:
        cut_pickings.clear()
        for curtain in curtains:
            curtain.pop('cut_view_token',None);curtain.pop('cut_record_ids_sha256',None)
        payload['description']+=' | Picking cuts unavailable: total 3D transfer budget exceeded'
        payload_size=len(json.dumps(payload,allow_nan=False,separators=(',',':')).encode('utf-8'))
    for curtain in reversed(curtains):
        if payload_size<=MAX_PACKET-128:
            break
        if 'texture' in curtain:
            old_size=len(json.dumps(curtain,allow_nan=False,separators=(',',':')).encode('utf-8'))
            _remove_texture_preserving_uniform(curtain,uniform_meshes.pop(id(curtain),None),
                                               'Texture omitted: total 3D transfer budget.')
            payload_size-=old_size-len(json.dumps(curtain,allow_nan=False,separators=(',',':')).encode('utf-8'))
            textures_removed+=1
    if textures_removed:
        payload['description']+=f' | {textures_removed} texture(s) omitted: total 3D transfer budget exceeded'
    active_side=bool(payload['sidevu'] and any(track.get('active') and track.get('modality')=='SideVu'
                                                for track in tracks))
    # Preserve the active representation for as long as possible. Otherwise a
    # large packet could discard SideVu first and open a blank active frame.
    order=(('horizons','curtains','waypoints','sidevu') if active_side else
           ('sidevu','horizons','curtains','waypoints'))
    for key in order:
        if len(json.dumps(payload,allow_nan=False,separators=(',',':')).encode('utf-8'))<=MAX_PACKET:
            break
        if payload[key]:
            payload[key]=[]
            payload['description']+=f' | {key} omitted: total 3D transfer budget exceeded'
    if len(json.dumps(payload,allow_nan=False,separators=(',',':')).encode('utf-8'))>MAX_PACKET:
        raise SceneError('Recorded-bottom scene exceeds the total 3D transfer budget.')
    if not payload['sidevu']:
        for item in payload['waypoints']:
            if item['frame']=='sidevu':item['frame']='navigation'
    if not payload['curtains'] and payload['cut_pickings']:
        payload['cut_pickings']=[]
        payload['description']+=' | Picking cuts unavailable: curtains omitted'
    validate_cut_pickings(payload)
    from .rsd_recording_identity import validate_rsd_recording_links
    validate_rsd_recording_links(payload)
    return validate_payload(payload)


def snapshot(window):
    inputs=_inputs(window)
    return _payload(*inputs,curtain_options=_curtain_options(window,inputs[0]),radar_options=_radar_options(window,inputs[0]),side_inputs=_all_side_inputs(window),side_style=_side_style(window),airborne_timing=_airborne_timing(window,inputs[0]),sonar_options=_sonar_options(window),waypoint_inputs=_waypoint_inputs(window))


def _same_inputs(a,b):
    entries,refs,active=a
    other,other_refs,other_active=b
    return (active==other_active and refs==other_refs and len(entries)==len(other)
            and all(x.id==y.id and x.profile is y.profile and x.catalog is y.catalog
                    and x.processing is y.processing and x.surface_reference is y.surface_reference
                    for x,y in zip(entries,other)))


def _snapshot_curtain_options(window, entries):
    """Retain known display levels when a seismic profile becomes inactive.

    The 2D viewer stores its other display settings per source, but its exact
    current levels only exist on the active plot.  Treating those levels as
    ``None`` immediately after switching profiles falsely marks a 3D snapshot
    stale.  Cache only levels observed for the same profile, processing and
    visual settings; changed settings never inherit an unrelated level.
    """
    options=_curtain_options(window,entries)
    cached=getattr(window,'_scene3d_level_cache',{})
    active=getattr(window.session,'active',None)
    plot_profile=getattr(window.plot,'profile',None)
    updated={}
    for entry in entries:
        option=options.get(entry.id)
        if option is None:continue
        style=option[5]
        previous=cached.get(entry.id)
        if active is not None and active.id==entry.id and plot_profile is entry.profile:
            levels=style[5]
        elif (previous is not None and previous[0] is entry.profile and
              previous[1] is entry.processing and previous[2]==option[:5] and previous[3]==style[:5]):
            levels=previous[4]
        else:
            levels=None
        options[entry.id]=(*option[:5],(*style[:5],levels))
        updated[entry.id]=(entry.profile,entry.processing,option[:5],style[:5],levels)
    window._scene3d_level_cache=updated
    return options


def _snapshot_state(window):
    """Capture cheap immutable identities and display settings used by 3D."""
    entries=tuple(window.session.entries)
    refs={entry.profile.source:window.track_plot.source_reference(entry.profile) for entry in entries}
    return (window.session.project,(entries,refs,None),_snapshot_curtain_options(window,entries),
            _radar_options(window,entries),_waypoint_inputs(window))


def _same_snapshot(a,b):
    return (a[0] is b[0] and _same_inputs(a[1],b[1]) and a[2]==b[2] and a[3]==b[3]
            and _same_waypoint_inputs(a[4],b[4]))


class SceneBuildThread(QThread):
    def __init__(self, inputs, parent, curtain_options=None, radar_options=None, side_inputs=None, side_style=None, airborne_timing=None, sonar_options=None, side_bottom=None, waypoint_inputs=(), basemap_enabled=False,recorded_ids=()):
        super().__init__(parent)
        self.inputs=inputs
        self.curtain_options=curtain_options
        self.radar_options=radar_options
        self.side_inputs=side_inputs
        self.side_style=side_style
        self.airborne_timing=airborne_timing
        self.sonar_options=sonar_options
        self.side_bottom=side_bottom
        self.waypoint_inputs=waypoint_inputs
        self.basemap_enabled=basemap_enabled
        self.recorded_ids=recorded_ids
        self.token=CancellationToken()
        self.result=None
        self.error=None

    def run(self):
        try:
            kwargs={'check':self.token.check}
            if self.curtain_options:kwargs['curtain_options']=self.curtain_options
            if self.radar_options:kwargs['radar_options']=self.radar_options
            if self.side_inputs and self.side_inputs[0]:kwargs['side_inputs']=self.side_inputs
            if self.side_style is not None:kwargs['side_style']=self.side_style
            if self.airborne_timing:kwargs['airborne_timing']=self.airborne_timing
            if self.sonar_options:kwargs['sonar_options']=self.sonar_options
            if self.side_bottom is not None:kwargs['side_bottom']=self.side_bottom
            if self.waypoint_inputs:kwargs['waypoint_inputs']=self.waypoint_inputs
            if self.basemap_enabled:kwargs['basemap_enabled']=True
            if self.recorded_ids:kwargs['recorded_ids']=self.recorded_ids
            self.result=_payload(*self.inputs,**kwargs)
            self.token.check()
        except Exception as exc:
            self.error=exc


class DetailTileThread(QThread):
    """Prepare one bounded display tile off the 2D GUI thread."""
    def __init__(self,entry,track,request,scale,parent=None):
        super().__init__(parent)
        self.entry,self.track,self.request,self.scale=entry,track,request,scale
        self.token=CancellationToken();self.result=None;self.error=None

    def run(self):
        try:
            from .detail_tiles import prepare_detail_tile
            self.result=prepare_detail_tile(self.entry,self.track,self.request,
                                            scale=self.scale,check=self.token.check)
            self.token.check()
        except Exception as exc:self.error=exc


# A cancelled worker may still be inside an indivisible NumPy operation when
# a window closes. Retain it until it finishes instead of destroying a running
# QThread; it owns only immutable inputs and cannot access the GUI or socket.
_DETACHED_DETAIL_JOBS=set()


def _release_detached_detail(job):
    if job not in _DETACHED_DETAIL_JOBS:return
    _DETACHED_DETAIL_JOBS.remove(job)
    job.deleteLater()


class SceneBuildDialog(QDialog):
    def __init__(self, inputs, parent, curtain_options=None, radar_options=None, side_inputs=None, side_style=None, airborne_timing=None, sonar_options=None, side_bottom=None, waypoint_inputs=(), basemap_enabled=False,recorded_ids=()):
        super().__init__(parent)
        self.setWindowTitle("Preparing 3D scene")
        self.setWindowModality(Qt.WindowModality.NonModal)
        layout=QVBoxLayout(self)
        self.label=QLabel("Preparing coordinates, profiles, active sonar detail and available SideVu projection...")
        bar=QProgressBar()
        bar.setRange(0,0)
        self.cancel=QPushButton("Cancel")
        for widget in (self.label,bar,self.cancel):layout.addWidget(widget)
        self.worker=SceneBuildThread(inputs,self,curtain_options,radar_options,side_inputs,side_style,airborne_timing,sonar_options,side_bottom,waypoint_inputs,basemap_enabled,recorded_ids)
        self.cancel.clicked.connect(self.reject)

    def reject(self):
        self.worker.token.cancel()
        self.cancel.setEnabled(False)
        self.label.setText("Cancelling...")


class SceneProcess(QObject):
    """A local Qt pipe sends bounded data; native VTK failures stay in the child."""
    project_scene_reply = Signal(object)
    def __init__(self, window):
        super().__init__(window)
        self.window=window
        self.server=None
        self.socket=None
        self.process=None
        self.packet=None
        self.name=None
        self.ready=False
        self._response=bytearray()
        self._project_scene_waiting=None
        self._project_scene_restore_result=None
        self._project_scene_staging=None
        self._reported_error=False
        self.job=None
        self._cursor_scene=None;self._cursor_profiles={};self._cursor_cache={}
        self._cursor_pending=None;self._cursor_dirty=False
        self._cursor_ack=None
        self._scene_entries={};self._selection_dialog_open=False
        self._active_pending=None;self._active_dirty=False;self._active_initialized=False;self._active_ack=None
        self._visibility_ack=None
        self._archive_path=None
        self._snapshot_state=None;self._snapshot_pending=False;self._snapshot_dirty=False;self._snapshot_ack=None
        self._cut_timing_state=None
        self._processing_update_snapshot=None;self._recorded_add_snapshot=None
        self._detail_job=None;self._detail_pending=None;self._detail_latest=None;self._detail_applied=None
        self._detail_curtains={};self._detail_update_curtains=None
        self._recorded_sources={};self._recorded_add_sources=None
        self._replacement=None;self._refresh_parent=None;self._retiring=False;self._refresh_with_sidevu=False;self._refresh_with_recorded_bottom=False
        self._refresh_camera=None;self._refresh_frame=None;self._camera_waiting=False;self._camera_restored=False
        self._cursor_timer=QTimer(self);self._cursor_timer.setSingleShot(True);self._cursor_timer.setInterval(33)
        self._cursor_timer.timeout.connect(self._send_cursor)
        self._active_timer=QTimer(self);self._active_timer.setSingleShot(True);self._active_timer.setInterval(33)
        self._active_timer.timeout.connect(self._send_active)
        self._snapshot_timer=QTimer(self);self._snapshot_timer.setSingleShot(True);self._snapshot_timer.setInterval(200)
        self._snapshot_timer.timeout.connect(self._check_snapshot)
        self.window.plot.trace_hovered.connect(self._queue_cursor)

    def capture_project_scene(self, destination=None):
        """Synchronously request the visible child state without losing errors."""
        from .project_scene import validate
        if not self.ready or self.socket is None or self._archive_path is not None:
            raise ValueError('The editable 3D viewer is not ready to save.')
        if not self._cut_snapshot_current():
            raise ValueError('The 3D scene no longer matches the current project; refresh it before saving 3D state.')
        if self._project_scene_waiting is not None:raise ValueError('A 3D scene capture is already running.')
        import tempfile
        request=uuid4().hex;self._project_scene_waiting=request;result=[];cancelled=[]
        self.release_project_scene_staging()
        staging=None
        if destination is not None:
            parent=Path(destination).absolute().parent.resolve(strict=True)
            staging=tempfile.TemporaryDirectory(prefix='.echo-scene-'+request+'-',dir=parent)
            self._project_scene_staging=staging
        progress_dialog=None
        if staging is not None:
            from PySide6.QtWidgets import QProgressDialog
            progress_dialog=QProgressDialog('Saving 3D scene resources...','Cancel',0,0,self.window)
            progress_dialog.setWindowTitle('Save 3D scene');progress_dialog.setWindowModality(Qt.WindowModality.ApplicationModal)
            progress_dialog.setMinimumDuration(500);progress_dialog.setAutoClose(False);progress_dialog.setAutoReset(False)
        loop=QEventLoop();timer=QTimer();timer.setSingleShot(True)
        def received(message):
            if isinstance(message,dict) and message.get('id')==request:
                result.append(message);loop.quit()
        self.project_scene_reply.connect(received)
        def cancel():
            if cancelled:return
            cancelled.append(True)
            if self.socket is not None:
                cmd=json.dumps({'type':'cancel_project_scene','value':request},separators=(',',':')).encode()+b'\n'
                self.socket.write(cmd);self.socket.flush()
            QTimer.singleShot(10000,loop.quit)
        timer.timeout.connect(cancel)
        if progress_dialog is not None:progress_dialog.canceled.connect(cancel);progress_dialog.show()
        try:
            value={'id':request,'directory':staging.name} if staging is not None else request
            command=json.dumps({'type':'capture_project_scene','value':value},separators=(',',':')).encode()+b'\n'
            if self.socket.write(command)!=len(command):raise ValueError('Cannot request the 3D scene state.')
            self.socket.flush();timer.start(120000 if staging is not None else 10000);loop.exec()
        except BaseException:
            self.release_project_scene_staging();raise
        finally:
            timer.stop();self._project_scene_waiting=None
            try:self.project_scene_reply.disconnect(received)
            except (TypeError,RuntimeError):pass
            if progress_dialog is not None:
                try:progress_dialog.canceled.disconnect(cancel)
                except (TypeError,RuntimeError):pass
                progress_dialog.close();progress_dialog.deleteLater()
        try:
            if cancelled:raise Cancelled('3D scene save cancelled.')
            if not result:raise ValueError('The 3D viewer did not return its scene state.')
            if 'error' in result[0]:raise ValueError('Cannot capture the 3D scene: '+str(result[0]['error'])[:500])
            if not self._cut_snapshot_current():raise ValueError('The project changed during 3D capture; save again.')
            state=validate(result[0].get('state'))
            if staging is not None and 'terrain' in state:
                expected=Path(staging.name)/'terrain.npz'
                if Path(state['terrain']['path'])!=expected:raise ValueError('The 3D terrain is outside its private staging directory.')
                self.window.session.project._scene3d_staging_root=Path(staging.name)
            return state
        except BaseException:
            self.release_project_scene_staging();raise

    def release_project_scene_staging(self):
        staging=self._project_scene_staging;self._project_scene_staging=None
        if staging is not None:staging.cleanup()

    def _restore_project_scene(self):
        if self._archive_path is not None or self._refresh_parent is not None or self.socket is None:return
        project=self.window.session.project
        state=getattr(project,'_scene3d_state',None) if project is not None else None
        if state is None:return
        self._project_scene_restore_result=None
        from .project_scene import validate
        state=json.loads(json.dumps(validate(state),allow_nan=False))
        if 'terrain' in state:
            from .project_scene_resource import resolve
            path=resolve(state['terrain'],getattr(project,'_scene3d_base',None),token=CancellationToken())
            state['terrain']['path']=str(path)
        command=json.dumps({'type':'restore_project_scene','value':state},allow_nan=False,separators=(',',':')).encode()+b'\n'
        if len(command)>MAX_PROJECT_SCENE:raise ValueError('Saved 3D scene exceeds the transfer budget.')
        if self.socket.write(command)!=len(command):raise ValueError('Cannot restore the saved 3D scene.')
        self.socket.flush()

    def request_refresh(self,camera=None,*,with_sidevu=None,with_recorded_bottom=None):
        """Prepare a replacement without closing the current 3D process."""
        from PySide6.QtWidgets import QMessageBox
        if not self.ready or self._replacement is not None:return
        answer=QMessageBox.question(self.window,'Refresh 3D scene?',
            'Prepare a new scene from the current 2D project? The current 3D view stays open until the new one is ready. '
            'The camera will be restored only if the coordinate frame is unchanged. Loaded terrain, measurements, surfaces and other 3D-only changes will not be transferred. '
            'Export the scene first if you need to preserve them.',
            QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)
        if answer!=QMessageBox.StandardButton.Yes:return
        candidate=SceneProcess(self.window);candidate._refresh_parent=self;self._replacement=candidate
        candidate._refresh_camera=camera;candidate._refresh_frame=self._cursor_scene
        try:
            sidevu=self._refresh_with_sidevu if with_sidevu is None else with_sidevu
            recorded=self._refresh_with_recorded_bottom if with_recorded_bottom is None else with_recorded_bottom
            if recorded:candidate.open(with_recorded_bottom=True)
            else:candidate.open(with_sidevu=sidevu)
            if candidate.job is None and candidate.process is None:self._refresh_failed(candidate)
        except (ValueError,TypeError,RuntimeError,MemoryError) as exc:
            self._refresh_failed(candidate,str(exc))

    def _refresh_failed(self,candidate,reason=None):
        if self._replacement is not candidate:return
        self._replacement=None;candidate._refresh_parent=None
        candidate._retire()
        message='3D refresh cancelled or failed; the previous scene remains open.'
        if reason:message+=' '+reason
        self.window.statusBar().showMessage(message,15000)

    def _promote_refresh(self,candidate):
        if self._replacement is not candidate:return
        if self.window._scene3d_process is not self or not self.ready or self.process is None:
            self._refresh_failed(candidate);return
        self._replacement=None;candidate._refresh_parent=None
        self.window._scene3d_process=candidate
        self._retire()
        candidate.sync_active(self.window.session.active);candidate.request_snapshot_check()
        message='3D scene refreshed from the 2D project.'
        if candidate._refresh_camera is not None:
            message+=(' Camera restored.' if candidate._camera_restored else ' Camera reset because its frame changed or restoration failed.')
        self.window.statusBar().showMessage(message,10000)

    def _ready_refresh(self):
        from .camera_snapshot import same_frame
        parent=self._refresh_parent
        if parent is None:return
        if self._refresh_camera is not None and same_frame(self._refresh_frame,self._cursor_scene) and self.socket is not None:
            self._camera_waiting=True
            self.socket.write(json.dumps({'type':'camera','value':self._refresh_camera},separators=(',',':'),allow_nan=False).encode()+b'\n')
            self.socket.flush()
            QTimer.singleShot(5000,self._camera_timeout)
        else:parent._promote_refresh(self)

    def _camera_timeout(self):
        if self._camera_waiting:
            self._camera_waiting=False
            if self._refresh_parent is not None:self._refresh_parent._promote_refresh(self)

    def _retire(self):
        """Dispose a controller only after its cancellable build has finished."""
        if self._retiring:return
        self._retiring=True
        if self.job is not None:
            self.job.reject()
            return
        self._finish_retire()

    def _finish_retire(self):
        self.stop()
        try:self.window.plot.trace_hovered.disconnect(self._queue_cursor)
        except (RuntimeError,TypeError):pass
        self.deleteLater()

    def request_snapshot_check(self):
        if self._snapshot_state is not None:self._snapshot_timer.start()

    def _cut_snapshot_current(self):
        """Check current 2D identities and the airborne frame used by this scene."""
        if self._snapshot_state is None:return False
        try:
            if not _same_snapshot(self._snapshot_state,_snapshot_state(self.window)):return False
            if self._cut_timing_state is not None:
                entries=self._snapshot_state[1][0]
                if _airborne_timing(self.window,entries)!=self._cut_timing_state:return False
            return True
        except (ValueError,TypeError,RuntimeError,MemoryError,KeyError):return False

    def _reply_cut_check(self,request_id):
        """Reply to one bounded, correlated worker request; false on uncertainty."""
        import re
        if (not isinstance(request_id,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}',request_id)
                or self.socket is None):return
        ok=bool(self.ready and self._cut_snapshot_current())
        packet=json.dumps({'type':'cut_check','value':{'id':request_id,'ok':ok}},separators=(',',':')).encode()+b'\n'
        self.socket.write(packet);self.socket.flush()

    def _detail_reply(self,kind,value):
        if not self.ready or self.socket is None:return
        packet=json.dumps({'type':kind,'value':value},separators=(',',':'),allow_nan=False).encode()+b'\n'
        if len(packet)>MAX_PACKET or self.socket.bytesToWrite()>MAX_PACKET:return
        if self.socket.write(packet)!=len(packet):
            self.window.statusBar().showMessage('3D detail transfer failed; overview retained.',8000)
        else:self.socket.flush()

    def _invalidate_detail(self):
        self._detail_latest=None;self._detail_pending=None
        if self._detail_job is not None:self._detail_job.token.cancel()

    def _cancel_detail(self,request_id):
        import re
        if isinstance(request_id,str) and re.fullmatch(r'[A-Za-z0-9_-]{1,64}',request_id) and request_id==self._detail_latest:
            self._invalidate_detail()

    def _request_detail(self,request):
        from .detail_tiles import validate_detail_request
        try:
            if not isinstance(request,dict):raise ValueError('Invalid detail request.')
            entry_id=request.get('entry_id')
            entries=self._snapshot_state[1][0] if self._snapshot_state is not None else ()
            entry=next((item for item in entries if item.id==entry_id),None)
            if (not self.ready or self._processing_update_snapshot is not None or
                    entry is None or not self._cut_snapshot_current()):
                raise ValueError('The 3D snapshot is no longer current.')
            request=validate_detail_request(request,tuple(map(int,entry.profile.shape)))
            curtain=self._detail_curtains.get((entry_id,request['layer']))
            source=curtain.get('detail_source') if curtain else None
            if (not isinstance(source,dict) or 'texture' not in curtain or
                    request['traces'][0]<source['first_trace'] or request['traces'][1]>source['last_trace']):
                raise ValueError('Detailed texture is unavailable for this curtain.')
            track=next((item for item in self._cursor_scene['tracks'] if item.get('entry_id')==entry_id),None)
            if track is None:raise ValueError('Detailed navigation is unavailable.')
            if self._detail_job is not None:
                self._detail_job.token.cancel()
                self._detail_pending=request;self._detail_latest=request['id'];return
            self._start_detail(request,entry,track,curtain['texture']['scale'])
        except (ValueError,TypeError,KeyError,RuntimeError,MemoryError) as exc:
            key=request.get('id') if isinstance(request,dict) else None
            if isinstance(key,str) and len(key)<=64:
                self._detail_reply('detail_error',{'id':key,'message':str(exc)[:256]})

    def _start_detail(self,request,entry,track,scale):
        job=DetailTileThread(entry,track,request,scale,self)
        self._detail_job=job;self._detail_latest=request['id']
        job.finished.connect(self._detail_done);job.start()

    def _detail_done(self):
        job=self.sender()
        if job is not self._detail_job:return
        self._detail_job=None
        pending=self._detail_pending;self._detail_pending=None
        try:
            job.token.check()
            if self._detail_latest==job.request['id'] and self._cut_snapshot_current():
                if job.error is None:self._detail_reply('detail_tile',job.result)
                elif not isinstance(job.error,Cancelled):
                    self._detail_reply('detail_error',{'id':job.request['id'],'message':str(job.error)[:256]})
        except Cancelled:pass
        finally:
            job.deleteLater()
            if pending is not None and self.ready:self._request_detail(pending)

    def _update_processing_on_open(self):
        from .processing_sync import changed_processing
        if (self._snapshot_state is None or self._processing_update_snapshot is not None
                or self._recorded_add_snapshot is not None):return
        try:
            current=_snapshot_state(self.window)
            # A processing-only refresh preserves the existing 3D geometry;
            # airborne timing changes can move that geometry and require a
            # complete, explicitly requested scene refresh instead.
            if (self._cut_timing_state is not None and
                    _airborne_timing(self.window,current[1][0])!=self._cut_timing_state):
                self.window.statusBar().showMessage('Airborne timing changed; use Refresh from 2D.',12000)
                return
            changed=changed_processing(self._snapshot_state,current)
            if not changed:
                if changed is None:self.window.statusBar().showMessage('The 3D scene has other changes; use Refresh from 2D.',12000)
                return
            self._invalidate_detail()
            inputs=_inputs(self.window)
            entries=inputs[0]
            dialog=SceneBuildDialog(inputs,self.window,_curtain_options(self.window,entries),
                _radar_options(self.window,entries),airborne_timing=_airborne_timing(self.window,entries),
                sonar_options=_sonar_options(self.window,entries))
            dialog.label.setText('Updating processed 3D profiles...')
            self.job=dialog
            dialog.worker.finished.connect(lambda:self._processing_built(dialog,current,changed,inputs))
            dialog.show();dialog.worker.start()
        except (ValueError,TypeError,RuntimeError,MemoryError,KeyError) as exc:
            self.window.statusBar().showMessage('Could not update 3D processing: '+str(exc),15000)

    def _processing_built(self,dialog,snapshot,changed,inputs):
        from .processing_sync import processed_updates
        try:
            worker=dialog.worker;worker.token.check()
            if worker.error is not None:raise worker.error
            if not _same_snapshot(snapshot,_snapshot_state(self.window)):
                raise ValueError('The project changed while processing the update; reopen 3D to retry.')
            processed_updates(worker.result,inputs[0],changed)
            message={'type':'processing_update','value':{'payload':worker.result,'entry_ids':list(changed)}}
            packet=json.dumps(message,allow_nan=False,separators=(',',':')).encode('utf-8')+b'\n'
            if len(packet)>MAX_PACKET+2048:raise ValueError('The processing update exceeds the transfer budget.')
            if not self.ready or self.socket is None:raise ValueError('The 3D viewer is no longer connected.')
            if self.socket.write(packet)!=len(packet):raise RuntimeError('Could not send the complete 3D update.')
            self._processing_update_snapshot=snapshot
            self._detail_update_curtains=(tuple(changed),worker.result['curtains'])
            self.socket.flush()
            QTimer.singleShot(120000,lambda:self._processing_update_timeout(snapshot))
            self.window.statusBar().showMessage('Applying current filters to the 3D scene...',10000)
        except Cancelled:
            self.window.statusBar().showMessage('3D processing update cancelled; the previous scene remains.',10000)
        except (ValueError,TypeError,RuntimeError,MemoryError,KeyError,OSError) as exc:
            self._detail_update_curtains=None
            self.window.statusBar().showMessage('Could not update 3D processing: '+str(exc),15000)
        finally:
            self.job=None;dialog.accept();dialog.deleteLater()
            if self._retiring:self._finish_retire()

    def _processing_update_timeout(self,snapshot):
        if self._processing_update_snapshot is snapshot:
            self._processing_update_snapshot=None
            self._detail_update_curtains=None
            self.window.statusBar().showMessage('3D processing update did not respond; the scene may be out of date.',15000)
            self.request_snapshot_check()

    def request_recorded_bottom(self):
        """Prepare selected RSD bottom lines for the existing 3D scene."""
        if (not self.ready or self.socket is None or self.job is not None or
                self._recorded_add_snapshot is not None or self._processing_update_snapshot is not None):return
        if self._snapshot_state is None or self._cursor_scene is None:
            self._scene_feedback('Open a project with RSD navigation in the 3D viewer first.');return
        from .recorded_bottom_ui import RecordedBottomDialog
        try:
            snapshot=_snapshot_state(self.window)
            if not _same_snapshot(self._snapshot_state,snapshot):
                raise ValueError('The project changed; update the 3D scene before adding recorded bottom.')
            ids=set(self._scene_entries)
            entries=tuple(e for e in self.window.session.entries if e.id in ids)
            if {e.id for e in entries}!=ids:raise ValueError('The 3D source profiles changed.')
            refs={e.profile.source:self.window.track_plot.source_reference(e.profile) for e in entries}
            active=next((t.get('entry_id') for t in self._cursor_scene['tracks'] if t.get('active')),None)
            inputs=(entries,refs,active)
            selector=RecordedBottomDialog(entries,self.window)
            if not selector.entries:raise ValueError('No recorded RSD bottom is available in this 3D scene.')
            self.window.raise_();self.window.activateWindow()
            accepted=selector.exec()==QDialog.DialogCode.Accepted
            if self.ready and self.socket is not None:self.socket.write(b'SHOW\n');self.socket.flush()
            if not accepted:return
            selected=selector.selection
            selected_sources={e.profile.source.sha256:e.id for e in entries if e.id in selected}
            if any(digest in self._recorded_sources and self._recorded_sources[digest]!=entry_id
                   for digest,entry_id in selected_sources.items()):
                raise ValueError('A different bottom channel for this recording is already in the 3D scene.')
            dialog=SceneBuildDialog(inputs,self.window,recorded_ids=selected)
            dialog.label.setText('Preparing recorded bottom for the current 3D scene...')
            self.job=dialog
            dialog.worker.finished.connect(lambda:self._recorded_bottom_built(dialog,snapshot,selected,selected_sources))
            dialog.show();dialog.worker.start()
        except (ValueError,TypeError,RuntimeError,MemoryError,KeyError) as exc:
            self._scene_feedback('Could not add recorded bottom: '+str(exc))

    def _scene_feedback(self,message):
        self.window.statusBar().showMessage(message,15000)
        if self.ready and self.socket is not None:
            packet=json.dumps({'type':'feedback','value':str(message)[:1000]},separators=(',',':')).encode()+b'\n'
            self.socket.write(packet);self.socket.flush()

    def _recorded_bottom_built(self,dialog,snapshot,selected,selected_sources):
        try:
            worker=dialog.worker;worker.token.check()
            if worker.error is not None:raise worker.error
            if not _same_snapshot(snapshot,_snapshot_state(self.window)):
                raise ValueError('The project changed while preparing the bottom lines.')
            payload=worker.result
            if {line['entry_id'] for line in payload.get('recorded_bottom',[])}!=set(selected):
                raise ValueError('Some selected bottom lines could not be prepared.')
            packet=json.dumps({'type':'recorded_update','value':payload},allow_nan=False,separators=(',',':')).encode()+b'\n'
            if len(packet)>MAX_PACKET+2048:raise ValueError('Recorded bottom exceeds the transfer budget.')
            if not self.ready or self.socket is None or self.socket.write(packet)!=len(packet):
                raise ValueError('The 3D viewer is no longer connected.')
            self._recorded_add_snapshot=snapshot;self._recorded_add_sources=selected_sources;self.socket.flush()
            QTimer.singleShot(120000,lambda:self._recorded_add_timeout(snapshot))
            self.window.statusBar().showMessage('Adding recorded bottom to the existing 3D scene...',10000)
        except Cancelled:
            self._scene_feedback('Recorded-bottom preparation cancelled; the scene is unchanged.')
        except (ValueError,TypeError,RuntimeError,MemoryError,KeyError,OSError) as exc:
            self._scene_feedback('Could not add recorded bottom: '+str(exc))
        finally:
            self.job=None;dialog.accept();dialog.deleteLater()
            if self._retiring:self._finish_retire()

    def _recorded_add_timeout(self,snapshot):
        if self._recorded_add_snapshot is snapshot:
            self._recorded_add_snapshot=None;self._recorded_add_sources=None
            self._scene_feedback('Recorded-bottom update did not respond.')

    def _check_snapshot(self):
        if self._snapshot_state is None:return
        stale=not self._cut_snapshot_current()
        if stale:self._invalidate_detail()
        if stale!=self._snapshot_pending:
            self._snapshot_pending=stale;self._snapshot_dirty=True
        if not self.ready or self.socket is None or not self._snapshot_dirty:return
        if self.socket.bytesToWrite()>4096:
            self._snapshot_timer.start();return
        self._snapshot_dirty=False
        self.socket.write(json.dumps({'type':'stale','value':stale},separators=(',',':')).encode()+b'\n')
        self.socket.flush()

    def sync_active(self,entry):
        """Indicate the active 2D profile without changing 3D visibility or data."""
        if self._cursor_scene is None:return
        value=None
        if entry is not None:
            captured=self._scene_entries.get(entry.id)
            if (captured is not None and captured[0] is entry.profile and
                    self.window.session.project is captured[2] and
                    self.window.track_plot.source_reference(entry.profile)==captured[1]):
                value=entry.id
        if self._active_initialized and value==self._active_pending:return
        self._active_initialized=True;self._active_pending=value;self._active_dirty=True
        if self.ready and not self._active_timer.isActive():self._active_timer.start()

    def _send_active(self):
        if not self.ready or self.socket is None or not self._active_dirty:return
        if self.socket.bytesToWrite()>4096:
            self._active_timer.start();return
        self._active_dirty=False
        data=json.dumps({'type':'active','value':self._active_pending},separators=(',',':'),allow_nan=False).encode()+b'\n'
        self.socket.write(data);self.socket.flush()

    def _queue_cursor(self,reference):
        self._cursor_pending=reference;self._cursor_dirty=True
        if self.ready and not self._cursor_timer.isActive():self._cursor_timer.start()

    def _send_cursor(self):
        if not self.ready or self.socket is None or self._cursor_scene is None or not self._cursor_dirty:return
        if self.socket.bytesToWrite()>4096:
            self._cursor_timer.start();return
        self._cursor_dirty=False;value=None;reference=self._cursor_pending
        if isinstance(reference,tuple) and len(reference)==2:
            profile,index=reference;captured=self._cursor_profiles.get(id(profile))
            if captured is not None and captured[0] is profile and self.window.session.project is captured[3]:
                current=self.window.track_plot.source_reference(profile)
                if current==captured[2]:
                    from .live_cursor import cursor_position
                    position=cursor_position(profile,index,current,self._cursor_scene,cache=self._cursor_cache)
                    if position is not None:value={'entry_id':captured[1],'position':position}
        message=json.dumps({'type':'cursor','value':value},separators=(',',':'),allow_nan=False).encode()+b'\n'
        self.socket.write(message);self.socket.flush()

    def _select_from_scene(self,entry_id,hit=None):
        from PySide6.QtWidgets import QMessageBox
        if self._selection_dialog_open or not isinstance(entry_id,str):return
        captured=self._scene_entries.get(entry_id)
        project=self.window.session.project
        current=next((entry for entry in self.window.session.entries if entry.id==entry_id),None)
        if (captured is None or current is None or project is not captured[2] or
                current.profile is not captured[0] or self.window.track_plot.source_reference(current.profile)!=captured[1]):
            self.window.statusBar().showMessage('Profile or coordinates changed; refresh the 3D scene.',10000)
            return
        active=self.window.session.active
        if active is not None and active.id==entry_id:
            self._center_scene_hit(current,captured,hit)
            return
        self._selection_dialog_open=True
        try:
            answer=QMessageBox.question(self.window,'Change profile?',f'Switch to profile {current.path.name}?',
                QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)
            if answer!=QMessageBox.StandardButton.Yes:return
            # The project may have changed while the confirmation was open.
            now=next((entry for entry in self.window.session.entries if entry.id==entry_id),None)
            if (self._scene_entries.get(entry_id) is not captured or self.window.session.project is not captured[2] or now is None or now.profile is not captured[0]
                    or self.window.track_plot.source_reference(now.profile)!=captured[1]):
                self.window.statusBar().showMessage('Profile changed; refresh the 3D scene.',10000);return
            self.window.session.select(entry_id);self.window.refresh()
            self._center_scene_hit(now,captured,hit)
            self.window.raise_();self.window.activateWindow()
        finally:self._selection_dialog_open=False

    def _center_scene_hit(self,entry,captured,hit):
        if hit is None or self._cursor_scene is None:return
        from .navigation_selection import trace_for_hit
        from echodzpro.ui.map_model import center_range
        index=trace_for_hit(entry.profile,captured[1],self._cursor_scene,entry.id,hit)
        plot=self.window.plot
        if index is None:
            self.window.statusBar().showMessage('Profile selected; the 3D location could not be matched reliably to a trace.',8000)
            return
        if plot.display_geometry is None or plot.profile is not entry.profile:return
        if plot.pair is not None:index=plot.pair.row_for(plot.profile,index)
        if index is not None:plot._set_range(center_range(plot.display_geometry,plot.getViewBox().viewRange(),index))

    def open_archive(self,path):
        if self.job is not None or (self.process is not None and self.process.state()!=QProcess.ProcessState.NotRunning):
            if self.ready and self.socket is not None and self._archive_path==str(Path(path).resolve()):
                self.socket.write(b'SHOW\n');self.socket.flush()
            else:self.window.statusBar().showMessage('A different 3D scene is already open in this project.',8000)
            return
        if self.process is not None:self._cleanup()
        self._archive_path=str(Path(path).resolve());self._response.clear()
        self.name='EchoDZPRO-3D-'+uuid4().hex;self.server=QLocalServer(self)
        if not self.server.listen(self.name):
            self._cleanup();raise RuntimeError('Cannot create the local 3D connection.')
        def connected():
            socket=self.server.nextPendingConnection()
            if self.socket is not None or socket is None:
                if socket is not None:socket.abort()
                return
            self.socket=socket;socket.readyRead.connect(self._receive)
            if socket.bytesAvailable():self._receive()
        self.server.newConnection.connect(connected)
        process=QProcess(self);self.process=process;self.ready=False;self._reported_error=False
        process.finished.connect(self._finished);process.errorOccurred.connect(self._error)
        environment=QProcessEnvironment.systemEnvironment()
        if not getattr(sys,'frozen',False):
            target=Path(__file__).resolve().parents[3]/'.vtk3d';existing=environment.value('PYTHONPATH')
            environment.insert('PYTHONPATH',str(target)+(os.pathsep+existing if existing else ''))
            python=Path(sys.executable);pythonw=python.with_name('pythonw.exe')
            program=str(pythonw if pythonw.is_file() else python)
            args=[str(Path(__file__).resolve().parents[2]/'EchoDZPRO.py'),'--scene3d-archive',str(path),'--scene3d-archive-server',self.name]
        else:
            program=sys.executable;args=['--scene3d-archive',str(path),'--scene3d-archive-server',self.name]
        process.setProcessEnvironment(environment);process.start(program,args)
        QTimer.singleShot(120000,lambda:self._startup_timeout(process))
        self.window.statusBar().showMessage('Opening 3D scene snapshot...',8000)

    def open(self, with_sidevu=False,with_recorded_bottom=False):
        if self.job is not None:
            self.window.statusBar().showMessage("3D navigation is already being prepared.",8000)
            return
        if self.process is not None and self.process.state() != QProcess.ProcessState.NotRunning:
            if self.ready and self.socket is not None:
                self.socket.write(b'SHOW\n');self.socket.flush()
                self.window.statusBar().showMessage('Restoring the existing 3D scene.',5000)
                self._update_processing_on_open()
            else:self.window.statusBar().showMessage("3D viewer is already open.",8000)
            return
        if self.process is not None:
            self._cleanup()
        if with_sidevu and with_recorded_bottom:raise ValueError('Choose one explicit 3D mode at a time.')
        if self.window.session.active is None and not with_sidevu and not with_recorded_bottom:
            self._start_process(validate_payload({'version':1,'tracks':[],'empty_scene':True,
                'description':'No profiles loaded. Use Scene → Open scene to open a saved 3D scene.'}))
            return
        selected_id=None
        if with_sidevu:
            from echodzpro.domain.profile import Modality
            from PySide6.QtWidgets import QInputDialog
            choices=[];seen=set()
            for entry in self.window.session.entries:
                if entry.profile.modality is Modality.SIDEVU and entry.profile.source.sha256 not in seen:
                    seen.add(entry.profile.source.sha256);choices.append(entry)
            if not choices:
                self.window.statusBar().showMessage('No SideVu recording is loaded.',8000)
                return
            labels=[f'{i+1}. {entry.path}' for i,entry in enumerate(choices)]
            current=next((i for i,e in enumerate(choices) if self.window.session.active is not None
                          and e.profile.source.sha256==self.window.session.active.profile.source.sha256),0)
            label,accepted=QInputDialog.getItem(self.window,'SideVu 3D projection',
                'Recording',labels,current,False)
            if not accepted:return
            selected_id=choices[labels.index(label)].id
        inputs=_inputs(self.window,selected_id)
        recorded_ids=()
        if with_recorded_bottom:
            from .recorded_bottom_ui import RecordedBottomDialog
            selector=RecordedBottomDialog(inputs[0],self.window)
            if not selector.entries:
                self.window.statusBar().showMessage('No recorded RSD bottom data are loaded.',8000);return
            if selector.exec()!=QDialog.DialogCode.Accepted:return
            recorded_ids=selector.selection
        curtain_options=_curtain_options(self.window,inputs[0])
        radar_options=_radar_options(self.window,inputs[0])
        side_inputs=(_side_inputs(self.window,selected_id) if with_sidevu else _all_side_inputs(self.window))
        active=self.window.session.active
        side_style=(_side_style(self.window) if selected_id is None or
                    (active is not None and active.profile.modality.value=='SideVu' and
                     active.profile.source.sha256==side_inputs[0][0].profile.source.sha256) else None)
        side_bottom=None
        if with_sidevu and side_inputs[0]:
            from echodzpro.domain.profile import Modality
            from .sidevu_reference_ui import SideVuReferenceDialog
            digest=side_inputs[0][0].profile.source.sha256
            candidates=[entry for entry in self.window.session.entries if entry.catalog is not None
                        and entry.profile.modality in (Modality.TRADITIONAL,Modality.CLEARVU)
                        and entry.profile.source.sha256==digest]
            if candidates:
                selector=SideVuReferenceDialog(self.window,candidates)
                if selector.exec()!=QDialog.DialogCode.Accepted:return
                side_bottom=selector.selection()
        airborne_timing=_airborne_timing(self.window,inputs[0])
        sonar_options=_sonar_options(self.window)
        project=self.window.session.project
        # The 3D basemap is opt-in, independently of the 2D location map.
        basemap_enabled=False
        dialog=SceneBuildDialog(inputs,self.window,curtain_options,radar_options,side_inputs,side_style,airborne_timing,sonar_options,side_bottom,_waypoint_inputs(self.window),basemap_enabled,recorded_ids)
        dialog.worker._project_catalog=(side_bottom is not None and any(entry.catalog is side_bottom[0]
                                        for entry in self.window.session.entries))
        dialog.worker._selected_side_id=selected_id
        dialog.worker._all_sides=not with_sidevu
        self._refresh_with_sidevu=bool(with_sidevu)
        self._refresh_with_recorded_bottom=bool(with_recorded_bottom)
        self.job=dialog
        dialog.worker.finished.connect(lambda: self._built(dialog,project,inputs))
        dialog.show()
        dialog.worker.start()

    def _built(self,dialog,project,inputs):
        worker=dialog.worker
        try:
            try:
                worker.token.check()
            except Cancelled:
                self.window.statusBar().showMessage("3D navigation preparation cancelled.",5000)
                return
            if isinstance(worker.error,Cancelled):
                self.window.statusBar().showMessage("3D navigation preparation cancelled.",5000)
                return
            if worker.error is not None:
                self.window.statusBar().showMessage("3D viewer: "+str(worker.error),15000)
                return
            selected_id=getattr(worker,'_selected_side_id',None)
            if self.window.session.project is not project or not _same_inputs(_inputs(self.window,selected_id),inputs):
                self.window.statusBar().showMessage("Project or coordinates changed; reopen the 3D viewer.",10000)
                return
            if _curtain_options(self.window,inputs[0]) != (worker.curtain_options or {}):
                self.window.statusBar().showMessage("Seismic display settings changed; reopen the 3D viewer.",10000)
                return
            if _radar_options(self.window,inputs[0]) != (worker.radar_options or {}):
                self.window.statusBar().showMessage("Radar display settings changed; reopen the 3D viewer.",10000)
                return
            if _airborne_timing(self.window,inputs[0]) != (worker.airborne_timing or {}):
                self.window.statusBar().showMessage("Airborne timing settings changed; reopen the 3D viewer.",10000)
                return
            current_sides=(_all_side_inputs(self.window) if getattr(worker,'_all_sides',False)
                           else _side_inputs(self.window,selected_id))
            if not _same_inputs(current_sides,worker.side_inputs or ((),{},None)):
                self.window.statusBar().showMessage("SideVu source or processing changed; reopen the 3D viewer.",10000)
                return
            if not _same_waypoint_inputs(_waypoint_inputs(self.window),worker.waypoint_inputs):
                self.window.statusBar().showMessage('Waypoints changed; reopen the 3D viewer.',10000)
                return
            if worker.side_bottom is not None:
                catalog=worker.side_bottom[0]
                # A selected in-project catalog must still be the same snapshot.
                same_channel=[entry for entry in self.window.session.entries if entry.profile is catalog.profile]
                if not same_channel or all(entry.catalog is not catalog for entry in same_channel):
                    # A catalog loaded from file is independent of project edits.
                    if getattr(worker,'_project_catalog',False):
                        self.window.statusBar().showMessage("SideVu picking changed; reopen the 3D viewer.",10000)
                        return
            if _airborne_timing(self.window,inputs[0]) != (worker.airborne_timing or {}):
                self.window.statusBar().showMessage("Airborne timing changed; reopen the 3D viewer.",10000)
                return
            # Auto-contrast can finish while the worker projects SideVu. Its
            # palette/levels are display-only, so apply the latest UI state
            # on the GUI thread rather than discarding valid geometry.
            active=self.window.session.active
            style=(_side_style(self.window) if selected_id is None or
                   (active is not None and active.profile.modality.value=='SideVu' and
                    worker.side_inputs[0] and active.profile.source.sha256==worker.side_inputs[0][0].profile.source.sha256) else None)
            if style is not None and worker.result.get('sidevu'):
                name,colors,levels=style
                for item in worker.result['sidevu']:
                    if active is not None and item.get('recording_id')==active.profile.source.sha256:
                        item.update(palette_name=name,colors=colors,display_levels=levels)
                validate_payload(worker.result)
            sonar_style=_sonar_options(self.window,inputs[0])
            for item in worker.result.get('curtains',[]):
                if item.get('modality') in ('Traditional','ClearVu') and item.get('entry_id') in sonar_style:
                    _sonar_style(item,sonar_style[item['entry_id']])
            worker.result['basemap_enabled']=False
            validate_payload(worker.result)
            by_digest={entry.profile.source.sha256:entry.id for entry in inputs[0]
                       if any(track.get('entry_id')==entry.id for track in worker.result['tracks'])}
            scene_ids={track.get('entry_id') for track in worker.result['tracks']}
            by_kind={(entry.profile.source.sha256,entry.profile.modality):entry.id
                     for entry in inputs[0] if entry.id in scene_ids}
            self._cursor_scene=worker.result;self._cursor_cache={}
            self._detail_curtains={(item['entry_id'],item['data_layer']):item
                for item in worker.result.get('curtains',[]) if 'detail_source' in item}
            self._cursor_profiles={id(entry.profile):(entry.profile,entry.id if entry.id in scene_ids else
                by_kind.get((entry.profile.source.sha256,entry.profile.modality),by_digest[entry.profile.source.sha256]),
                self.window.track_plot.source_reference(entry.profile),project)
                for entry in self.window.session.entries if entry.profile.source.sha256 in by_digest}
            self._scene_entries={entry.id:(entry.profile,inputs[1].get(entry.profile.source),project)
                                 for entry in inputs[0] if entry.id in scene_ids}
            self._recorded_sources={self._scene_entries[line['entry_id']][0].source.sha256:line['entry_id']
                                    for line in worker.result.get('recorded_bottom',[])}
            self._snapshot_state=_snapshot_state(self.window)
            self._cut_timing_state=dict(worker.airborne_timing or {})
            self._snapshot_pending=False;self._snapshot_dirty=True;self._snapshot_ack=None
            self._start_process(worker.result)
        except (ValueError,TypeError,RuntimeError,MemoryError) as exc:
            self.window.statusBar().showMessage("3D viewer: "+str(exc),15000)
        finally:
            self.job=None
            dialog.accept()
            dialog.deleteLater()
            if self._retiring:self._finish_retire()
            elif self.process is None and self._refresh_parent is not None:
                self._refresh_parent._refresh_failed(self)

    def _start_process(self,payload):
        encoded=json.dumps(payload,allow_nan=False,separators=(",",":")).encode("utf-8")
        if len(encoded)>MAX_PACKET:
            raise ValueError("3D scene exceeds the transfer budget.")
        self.packet=struct.pack("!I",len(encoded))+encoded
        self.ready=False
        self._response.clear()
        self._reported_error=False
        self.name="EchoDZPRO-3D-"+uuid4().hex
        self.server=QLocalServer(self)
        if not self.server.listen(self.name):
            self._cleanup()
            raise RuntimeError("Cannot create the local 3D connection.")
        self.server.newConnection.connect(self._send)
        process=QProcess(self)
        self.process=process
        process.finished.connect(self._finished)
        process.errorOccurred.connect(self._error)
        environment=QProcessEnvironment.systemEnvironment()
        if not getattr(sys,"frozen",False):
            target=Path(__file__).resolve().parents[3]/".vtk3d"
            existing=environment.value("PYTHONPATH")
            environment.insert("PYTHONPATH",str(target)+(os.pathsep+existing if existing else ""))
            python=Path(sys.executable)
            pythonw=python.with_name("pythonw.exe")
            program=str(pythonw if pythonw.is_file() else python)
            args=[str(Path(__file__).resolve().parents[2]/"EchoDZPRO.py"),"--scene3d-worker",self.name]
        else:
            program=sys.executable
            args=["--scene3d-worker",self.name]
        process.setProcessEnvironment(environment)
        process.start(program,args)
        QTimer.singleShot(30000,lambda: self._startup_timeout(process))
        self.window.statusBar().showMessage("Opening 3D navigation viewer...",8000)

    def _send(self):
        socket=self.server.nextPendingConnection()
        if self.socket is not None or socket is None:
            if socket is not None: socket.abort()
            return
        self.socket=socket
        socket.readyRead.connect(self._receive)
        if socket.write(self.packet) != len(self.packet):
            self._error(QProcess.ProcessError.WriteError)
            self.stop()
            return
        self.packet=None
        socket.flush()

    def _receive(self):
        if self.socket is None:
            return
        self._response.extend(bytes(self.socket.readAll()))
        while b'\n' in self._response:
            line,_,rest=self._response.partition(b'\n');self._response[:]=rest
            if len(line)>MAX_PROJECT_SCENE:
                self._error(QProcess.ProcessError.ReadError);self.stop();return
            message=bytes(line).decode('utf-8',errors='replace')
            if message=='READY':
                self.ready=True
                if self._cursor_dirty and not self._cursor_timer.isActive():self._cursor_timer.start()
                if self._active_dirty and not self._active_timer.isActive():self._active_timer.start()
                if self._snapshot_dirty and not self._snapshot_timer.isActive():self._snapshot_timer.start()
                self.window.statusBar().showMessage("3D navigation viewer opened in a separate process.",5000)
                if self._refresh_parent is not None:self._ready_refresh()
                else:
                    try:self._restore_project_scene()
                    except (ValueError,TypeError,RuntimeError) as exc:
                        from PySide6.QtWidgets import QMessageBox
                        QMessageBox.warning(self.window,'3D scene not restored',str(exc))
            elif message.startswith('PROJECT_SCENE:') or message.startswith('PROJECT_SCENE_ERROR:'):
                prefix='PROJECT_SCENE_ERROR:' if message.startswith('PROJECT_SCENE_ERROR:') else 'PROJECT_SCENE:'
                try:
                    value=json.loads(message[len(prefix):])
                    if isinstance(value,dict) and value.get('id')==self._project_scene_waiting:self.project_scene_reply.emit(value)
                except (ValueError,TypeError):pass
            elif message.startswith('PROJECT_SCENE_RESTORED:'):
                try:
                    warnings=json.loads(message[len('PROJECT_SCENE_RESTORED:'):])
                    if not isinstance(warnings,list) or any(not isinstance(x,str) or len(x)>512 for x in warnings):raise ValueError('Invalid 3D restore status.')
                    self._project_scene_restore_result=warnings
                    if warnings:
                        from PySide6.QtWidgets import QMessageBox
                        QMessageBox.warning(self.window,'3D scene partially restored','The saved 3D scene has limitations:\n\n'+'\n'.join(warnings[:25]))
                except (ValueError,TypeError):
                    self.window.statusBar().showMessage('Invalid 3D restore status.',10000)
            elif message in ('CURSOR:0','CURSOR:1'):
                self._cursor_ack=message.endswith('1')
            elif message in ('HIDDEN','SHOWN'):
                self._visibility_ack=message
            elif message.startswith('ACTIVE:'):
                try:
                    value=json.loads(message[7:])
                    if value is None or isinstance(value,str):self._active_ack=value
                except (ValueError,TypeError):pass
            elif message in ('STALE:0','STALE:1'):
                self._snapshot_ack=message.endswith('1')
            elif message.startswith('CUT_CHECK:'):
                self._reply_cut_check(message[10:])
            elif message.startswith('DETAIL:'):
                try:self._request_detail(json.loads(message[7:]))
                except (ValueError,TypeError):pass
            elif message.startswith('DETAIL_APPLIED:'):
                self._detail_applied=message[15:]
            elif message.startswith('DETAIL_CANCEL:'):
                self._cancel_detail(message[14:])
            elif message=='PROCESS:OK':
                if self._processing_update_snapshot is not None:
                    if self._detail_update_curtains is not None:
                        ids,curtains=self._detail_update_curtains
                        self._detail_curtains={key:value for key,value in self._detail_curtains.items() if key[0] not in ids}
                        self._detail_curtains.update({(item['entry_id'],item['data_layer']):item
                            for item in curtains if item.get('entry_id') in ids and 'detail_source' in item})
                    self._detail_update_curtains=None
                    self._snapshot_state=self._processing_update_snapshot
                    self._processing_update_snapshot=None
                    self._snapshot_pending=True;self._snapshot_dirty=True
                    self.request_snapshot_check()
                    self.window.statusBar().showMessage('3D profiles updated with current processing.',10000)
            elif message.startswith('PROCESS:ERROR:'):
                self._processing_update_snapshot=None
                self._detail_update_curtains=None
                self.window.statusBar().showMessage('3D processing update failed; previous scene retained: '+message[14:],15000)
            elif message.startswith('RECORDED:OK:'):
                if self._recorded_add_snapshot is not None:
                    try:current=_same_snapshot(self._recorded_add_snapshot,_snapshot_state(self.window))
                    except (ValueError,TypeError,RuntimeError,MemoryError,KeyError):current=False
                    self._recorded_sources.update(self._recorded_add_sources or {})
                    self._recorded_add_snapshot=None;self._recorded_add_sources=None
                    text=(('Recorded bottom added; enable it in the 3D layer tree.' if message[12:]!='0'
                           else 'Recorded bottom is already in the 3D layer tree.') if current else
                          'Recorded bottom was added to an older 3D snapshot; the project changed.')
                    self.window.statusBar().showMessage(text,15000)
            elif message.startswith('RECORDED:ERROR:'):
                self._recorded_add_snapshot=None;self._recorded_add_sources=None
                self._scene_feedback('Recorded bottom was not added: '+message[15:])
            elif message=='REFRESH':
                self.request_refresh()
            elif message.startswith('MODE:'):
                try:
                    _,mode,raw=message.split(':',2)
                    from .camera_snapshot import validate_camera
                    snapshot=validate_camera(json.loads(raw)) if raw else None
                    if mode=='sidevu':self.request_refresh(snapshot,with_sidevu=True,with_recorded_bottom=False)
                    elif mode=='bottom':self.request_recorded_bottom()
                except (ValueError,TypeError):pass
            elif message.startswith('REFRESH:'):
                try:
                    from .camera_snapshot import validate_camera
                    self.request_refresh(validate_camera(json.loads(message[8:])))
                except (ValueError,TypeError):pass
            elif message in ('CAMERA:0','CAMERA:1') and self._camera_waiting:
                self._camera_waiting=False;self._camera_restored=message=='CAMERA:1'
                if self._refresh_parent is not None:self._refresh_parent._promote_refresh(self)
            elif message.startswith('SELECT:'):
                try:
                    selected=json.loads(message[7:])
                    if isinstance(selected,dict) and set(selected) in ({'entry_id'},{'entry_id','hit'}):
                        self._select_from_scene(selected['entry_id'],selected.get('hit'))
                except (ValueError,TypeError):pass
            elif message.startswith('ERROR:'):
                self._reported_error=True
                self.window.statusBar().showMessage("3D viewer: "+message[6:].strip(),15000)
        if len(self._response)>MAX_PROJECT_SCENE:
            self._error(QProcess.ProcessError.ReadError);self.stop()

    def _startup_timeout(self,process):
        if self.process is process and not self.ready:
            parent=self._refresh_parent
            self.stop()
            if parent is not None:parent._refresh_failed(self,'The replacement viewer did not start.')
            self.window.statusBar().showMessage("3D viewer did not start; the 2D session remains available.",15000)

    def _error(self, error):
        self.window.statusBar().showMessage("3D viewer could not start or communicate; the 2D session is unchanged.",15000)
        if self._refresh_parent is not None:
            self._refresh_parent._refresh_failed(self,'The replacement viewer could not start or communicate.')

    def _finished(self, code, status):
        parent=self._refresh_parent
        if code != 0 and not self._reported_error:
            self.window.statusBar().showMessage("3D viewer closed with an error; the 2D session remains available.",15000)
        self._cleanup()
        if parent is not None:parent._refresh_failed(self,'The replacement viewer closed before it was ready.')

    def _cleanup(self):
        self._invalidate_detail()
        job=self._detail_job;self._detail_job=None
        if job is not None:
            try:job.finished.disconnect(self._detail_done)
            except (RuntimeError,TypeError):pass
            if job.wait(1500):job.deleteLater()
            else:
                # An underlying FFT may be temporarily non-interruptible.
                # Detach safely; the worker has immutable inputs only and
                # its next cancellation checkpoint stops it without GUI use.
                job.setParent(None);_DETACHED_DETAIL_JOBS.add(job)
                job.finished.connect(lambda:_release_detached_detail(job))
                if not job.isRunning():_release_detached_detail(job)
        candidate=self._replacement;self._replacement=None
        if candidate is not None:
            candidate._refresh_parent=None;candidate._retire()
        if getattr(self.window,'_scene3d_process',None) is self:
            self.window._scene3d_level_cache={}
        self._cursor_timer.stop();self._active_timer.stop();self._snapshot_timer.stop();self._cursor_scene=None;self._cursor_profiles={};self._cursor_cache={}
        self._cursor_pending=None;self._cursor_dirty=False
        self._cursor_ack=None
        self._visibility_ack=None
        self._active_pending=None;self._active_dirty=False;self._active_initialized=False;self._active_ack=None
        self._snapshot_state=None;self._snapshot_pending=False;self._snapshot_dirty=False;self._snapshot_ack=None
        self._cut_timing_state=None
        self._processing_update_snapshot=None;self._recorded_add_snapshot=None
        self._detail_curtains={};self._detail_update_curtains=None
        self._recorded_sources={};self._recorded_add_sources=None
        self._scene_entries={};self._selection_dialog_open=False
        if self.server is not None:
            self.server.close()
            self.server.deleteLater()
            self.server=None
        if self.socket is not None:
            self.socket.deleteLater()
            self.socket=None
        self.packet=None
        if self.process is not None:
            self.process.deleteLater()
            self.process=None
        self.name=None
        self._archive_path=None
        self.ready=False

    def stop(self):
        if self.job is not None:
            self.job.reject()
        process=self.process
        if process is not None and process.state()!=QProcess.ProcessState.NotRunning:
            if self.ready and self.socket is not None:
                self.socket.write(b"CLOSE\n")
                self.socket.flush()
            if not process.waitForFinished(1500):
                process.terminate()
                if not process.waitForFinished(1500):
                    process.kill()
                    process.waitForFinished(1500)
        if self.process is not None:
            self._cleanup()
