"""Isolated experimental VTK viewer. The 2D process never imports VTK."""
import json
from pathlib import Path
import struct
import sys

MAX_PACKET = 16 * 1024 * 1024
MAX_POINTS = 50000
ESRI_CREDIT = 'Imagery: Esri, Maxar, Earthstar Geographics, and the GIS User Community.'
def _copernicus_credit(source):
    resolutions = [r for r in ('30','90') if 'GLO-'+r in source] or ['30']
    return ' '.join(('Produced using Copernicus WorldDEM-'+r+' © DLR e.V. 2010-2014 and '
                     '© Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS '
                     'by the European Union and ESA; all rights reserved.') for r in resolutions)


def validate_payload(payload):
    """Accept bounded data, not code or executable project files."""
    import numpy as np
    import re
    if not isinstance(payload, dict) or payload.get("version") != 1:
        raise ValueError("Invalid 3D scene.")
    if 'basemap_enabled' in payload and (type(payload['basemap_enabled']) is not bool or
            (payload['basemap_enabled'] and (payload.get('origin_lon') is None or payload.get('origin_lat') is None))):
        raise ValueError('A geographic reference is required for the satellite plane.')
    if "local_crs" in payload:
        from pyproj import CRS, Transformer
        lon,lat=payload.get("origin_lon"),payload.get("origin_lat")
        origin=payload.get("local_origin_xy")
        if lon is None and lat is None:
            if (not isinstance(origin,(list,tuple)) or len(origin)!=2 or
                    not all(type(v) in (int,float) and np.isfinite(v) for v in origin) or
                    payload["local_crs"] != "Unassigned local XY (m)"):
                raise ValueError("Invalid local scene reference.")
        else:
            if (type(lon) not in (int,float) or type(lat) not in (int,float) or
                    not np.isfinite(lon) or not np.isfinite(lat) or
                    abs(lon)>180 or abs(lat)>90 or origin is not None):
                raise ValueError("Invalid geographic scene origin.")
            try:
                crs=CRS.from_user_input(payload["local_crs"])
                if not crs.is_projected or any(a.unit_name.lower() not in ("metre","meter") for a in crs.axis_info):
                    raise ValueError("Scene CRS must be projected in metres.")
                x,y=Transformer.from_crs("EPSG:4326",crs,always_xy=True).transform(lon,lat)
                if not np.isfinite(x) or not np.isfinite(y) or abs(x)>1 or abs(y)>1:
                    raise ValueError("Scene CRS does not match its origin.")
            except Exception as exc:
                raise ValueError("Invalid local scene CRS.") from exc
    tracks = payload.get("tracks")
    if not isinstance(tracks, list) or len(tracks) > 1000:
        raise ValueError("Invalid 3D track list.")
    total = 0
    for track in tracks:
        if (not isinstance(track, dict) or not isinstance(track.get("name"), str) or
                ('entry_id' in track and (not isinstance(track['entry_id'],str) or len(track['entry_id'])>1024))):
            raise ValueError("Invalid 3D track.")
        points = np.asarray(track.get("points"), dtype=np.float64)
        if points.ndim != 2 or points.shape[1] != 3 or not np.isfinite(points).all():
            raise ValueError("Invalid 3D coordinates.")
        if np.any(points[:,2] != 0):
            raise ValueError("Navigation plane must use relative zero height.")
        positions=track.get('positions')
        if positions is not None and (not isinstance(positions,list) or len(positions)!=len(points) or
                any(type(v) is not int or v<0 for v in positions) or
                any(a>=b for a,b in zip(positions,positions[1:]))):
            raise ValueError('Invalid native navigation positions.')
        total += len(points)
        segments = track.get("segments")
        if not isinstance(segments, list):
            raise ValueError("Invalid 3D segments.")
        previous = 0
        for pair in segments:
            if (not isinstance(pair, list) or len(pair) != 2 or
                    any(type(v) is not int for v in pair) or
                    not previous <= pair[0] < pair[1] <= len(points)):
                raise ValueError("Invalid 3D segment bounds.")
            previous = pair[1]
        if type(track.get("active")) is not bool or not isinstance(track.get("color"), str):
            raise ValueError("Invalid 3D style.")
        recording_id=track.get('recording_id')
        if recording_id is not None and (track.get('modality') not in ('Traditional','ClearVu','SideVu')
                or not isinstance(recording_id,str) or not re.fullmatch(r'[0-9a-f]{64}',recording_id)
                or not isinstance(track.get('entry_id'),str)):
            raise ValueError('Invalid RSD recording identity.')
    def validate_recording_link(item,modality):
        """Never infer RSD acquisition grouping from a display name."""
        if modality not in ('Traditional','ClearVu','SideVu'):
            if item.get('recording_id') is not None:raise ValueError('Unexpected RSD recording identity.')
            return
        matches=[t for t in tracks if t.get('entry_id') is not None and t.get('entry_id')==item.get('entry_id')]
        value=item.get('recording_id')
        track_values=[t.get('recording_id') for t in matches]
        if value is None and not any(v is not None for v in track_values):return
        if (not isinstance(value,str) or not re.fullmatch(r'[0-9a-f]{64}',value)
                or len(matches)!=1 or matches[0].get('modality')!=modality
                or matches[0].get('recording_id')!=value):
            raise ValueError('RSD recording identity does not match its track.')
    modes=payload.get('rsd_modes',{})
    if not isinstance(modes,dict):raise ValueError('Invalid RSD mode selection.')
    for recording,mode in modes.items():
        if (not isinstance(recording,str) or not re.fullmatch(r'[0-9a-f]{64}',recording)
                or mode not in ('Traditional','ClearVu','SideVu')
                or not any(t.get('recording_id')==recording and t.get('modality')==mode for t in tracks)):
            raise ValueError('RSD mode does not match an available recording track.')
    empty=payload.get('empty_scene',False)
    if type(empty) is not bool or (empty and tracks) or total>MAX_POINTS or (total==0 and not empty):
        raise ValueError("3D geometry budget exceeded or empty.")
    curtains=payload.get("curtains",[])
    if not isinstance(curtains,list) or len(curtains)>1000:
        raise ValueError("Invalid 3D curtain list.")
    total_vertices=0;total_texture_pixels=0
    for curtain in curtains:
        airborne=isinstance(curtain,dict) and curtain.get("modality")=="Airborne radar"
        sonar=isinstance(curtain,dict) and curtain.get("modality") in ("Traditional","ClearVu")
        radar=isinstance(curtain,dict) and curtain.get("modality") in ("GPR","Airborne radar")
        if isinstance(curtain,dict):validate_recording_link(curtain,curtain.get('modality'))
        if isinstance(curtain,dict) and ('sediment_velocity_m_s' in curtain or 'bottom_horizon_id' in curtain):
            sediment=curtain.get('sediment_velocity_m_s');bottom=curtain.get('bottom_horizon_id')
            if (radar or sonar or type(sediment) not in (int,float) or not np.isfinite(sediment) or sediment<=0
                    or type(bottom) is not int or bottom<1):raise ValueError('Invalid two-velocity curtain provenance.')
        reference=curtain.get("vertical_reference") if isinstance(curtain,dict) else None
        valid_reference=(reference=="Relative zero-time plane; not water level or a vertical datum")
        if sonar:
            valid_reference=(type(curtain.get("active")) is bool and
                reference=="Relative acoustic range; not physical depth or vertical datum" and
                isinstance(curtain.get("amplitude_interpretation"),str) and
                curtain.get("vertical_quantity")=="Relative acoustic range, not verified physical depth or bathymetry")
            try:
                colors=np.asarray(curtain.get('colors')); levels=np.asarray(curtain.get('display_levels'),dtype=float)
                valid_reference=valid_reference and colors.shape==(256,3) and colors.dtype.kind in 'iu' and np.all((colors>=0)&(colors<=255)) and levels.shape==(2,) and np.isfinite(levels).all() and levels[0]<levels[1] and isinstance(curtain.get('palette_name'),str)
            except (TypeError,ValueError):
                valid_reference=False
        elif airborne:
            surface=curtain.get('airborne_reference')=='surface_relative'
            surface_source=curtain.get('surface_provenance')
            valid_surface=(surface and isinstance(surface_source,str) and 1<=len(surface_source.strip())<=1024
                and reference=='Airborne surface-relative equivalent distance; not elevation or topographic correction')
            valid_instrument=(curtain.get('airborne_reference') is None and surface_source is None
                and reference=='Airborne signed instrumental equivalent distance; not physical depth, topography or vertical datum')
            valid_reference=(type(curtain.get("active")) is bool and curtain.get("delay_mode") in ("stored_axis","add_header_delay")
                and isinstance(curtain.get("delay_provenance"),str) and 1<=len(curtain['delay_provenance'].strip())<=1024
                and (valid_surface or valid_instrument))
        elif radar:
            mode=curtain.get("radar_mode")
            zero=curtain.get("zero_ns"); offset=curtain.get("offset_m")
            valid_reference=type(curtain.get("active")) is bool and ((mode=="instrument_relative" and zero is None and offset==0 and
                reference=="Instrument-relative equivalent distance; not physical depth or vertical datum") or
                (mode=="physical" and type(zero) in (int,float) and np.isfinite(zero) and
                type(offset) in (int,float) and np.isfinite(offset) and offset>=0 and
                reference=="Relative GPR depth from explicit time zero; not an absolute vertical datum"))
        elif any(key in curtain for key in ('colors','display_levels','palette_name')):
            try:
                colors=np.asarray(curtain.get('colors')); levels=np.asarray(curtain.get('display_levels'),dtype=float)
                valid_reference=(valid_reference and colors.shape==(256,3) and colors.dtype.kind in 'iu'
                    and np.all((colors>=0)&(colors<=255)) and levels.shape==(2,)
                    and np.isfinite(levels).all() and levels[0]<levels[1]
                    and isinstance(curtain.get('palette_name'),str) and len(curtain['palette_name'])<=256)
            except (TypeError,ValueError):
                valid_reference=False
        if (not isinstance(curtain,dict) or not isinstance(curtain.get("name"),str)
                or len(curtain["name"])>1024 or curtain.get("data_layer") not in ("ORIGINAL","PROCESSED")
                or type(curtain.get("display_reversed")) is not bool
                or not valid_reference):
            raise ValueError("Invalid curtain provenance or vertical reference.")
        if curtain.get("data_layer")=="PROCESSED":
            ops=curtain.get("processing_operations")
            if (not isinstance(curtain.get("entry_id"),str) or not isinstance(ops,list)
                    or not 1<=len(ops)<=128 or any(not isinstance(op,str) or len(op)>256 for op in ops)):
                raise ValueError("Invalid processed curtain provenance.")
            details=curtain.get('processing_details',ops)
            if (not isinstance(details,list) or len(details)!=len(ops) or
                    any(not isinstance(value,str) or len(value)>256 for value in details)):
                raise ValueError('Invalid processing details.')
        try:
            vertices=np.asarray(curtain.get("vertices"),dtype=np.float64)
            faces=np.asarray(curtain.get("faces"))
            amplitudes=np.asarray(curtain.get("amplitudes"),dtype=np.float64)
            clip=float(curtain.get("clip")); velocity=1. if sonar else float(curtain.get("velocity_m_s"))
            reference=float(curtain.get("reference_z_m"))
            percentile=float(curtain.get("clip_percentile"))
        except (TypeError,ValueError,OverflowError) as exc:
            raise ValueError("Invalid curtain geometry.") from exc
        if (vertices.ndim!=2 or vertices.shape[1]!=3 or len(vertices)<3 or not np.isfinite(vertices).all()
                or faces.ndim!=2 or faces.shape[1]!=3 or faces.dtype.kind not in "iu" or not len(faces)
                or len(faces)>100000 or np.min(faces)<0 or np.max(faces)>=len(vertices)
                or amplitudes.shape!=(len(vertices),) or not np.isfinite(amplitudes).all()
                or not np.isfinite([clip,velocity,reference,percentile]).all() or clip<=0 or velocity<=0 or reference!=0
                or not 50<=percentile<=100):
            raise ValueError("Invalid curtain geometry or display assumptions.")
        if 'trace_indices' in curtain:
            trace_indices=np.asarray(curtain['trace_indices'])
            if (trace_indices.shape!=(len(vertices),) or trace_indices.dtype.kind not in 'iu'
                    or np.any(trace_indices<0) or np.any(trace_indices>2147483647)):
                raise ValueError('Invalid curtain source trace indices.')
        if 'detail_source' in curtain:
            source=curtain['detail_source']
            if (sonar or radar or 'texture' not in curtain or not isinstance(source,dict) or
                    set(source)!={'n_samples','n_traces','first_trace','last_trace'} or
                    any(type(source[key]) is not int for key in source) or
                    not 2<=source['n_samples']<=10_000_000 or not 2<=source['n_traces']<=100_000_000 or
                    not 0<=source['first_trace']<source['last_trace']<source['n_traces']):
                raise ValueError('Invalid seismic detail source.')
        if 'texture' in curtain:
            texture=curtain['texture']
            if (radar or not isinstance(texture,dict) or
                    type(texture.get('width')) is not int or type(texture.get('height')) is not int):
                raise ValueError('Invalid curtain texture.')
            total_texture_pixels+=texture['width']*texture['height']
            if total_texture_pixels>800000:
                raise ValueError('3D scene texture budget exceeded.')
            if sonar:
                if curtain['data_layer']!='ORIGINAL':raise ValueError('Processed sonar texture is not supported.')
                from .sonar_texture_prototype import decode_sonar_texture
                decode_sonar_texture(texture,len(vertices))
            else:
                from .texture_payload import decode_texture
                decode_texture(texture,len(vertices))
        total_vertices+=len(vertices)
    if total_vertices>50000:
        raise ValueError("3D curtain vertex budget exceeded.")
    import re
    horizons=payload.get("horizons",[])
    if not isinstance(horizons,list) or len(horizons)>1000:
        raise ValueError("Invalid horizon list.")
    total_horizon=0
    for horizon in horizons:
        modality=horizon.get('modality') if isinstance(horizon,dict) else None
        reference=horizon.get('vertical_reference') if isinstance(horizon,dict) else None
        sonar_horizon=modality in ('Traditional','ClearVu')
        if isinstance(horizon,dict):validate_recording_link(horizon,modality)
        gpr_horizon=modality=='GPR'
        if isinstance(horizon,dict) and ('sediment_velocity_m_s' in horizon or 'bottom_horizon_id' in horizon):
            sediment=horizon.get('sediment_velocity_m_s');bottom=horizon.get('bottom_horizon_id')
            if (modality is not None or type(sediment) not in (int,float) or not np.isfinite(sediment) or sediment<=0
                    or type(bottom) is not int or bottom<1):raise ValueError('Invalid two-velocity horizon provenance.')
        valid_reference=reference=='Relative zero-time plane; not water level or a vertical datum'
        if sonar_horizon:
            valid_reference=(reference=='Relative acoustic range; not physical depth or vertical datum' and
                             horizon.get('vertical_quantity')=='Sonar acoustic range, not verified physical depth')
        elif gpr_horizon:
            mode=horizon.get('radar_mode');zero=horizon.get('zero_ns');offset=horizon.get('offset_m')
            valid_reference=((mode=='instrument_relative' and zero is None and offset==0 and
                reference=='Instrument-relative equivalent distance; not physical depth or vertical datum') or
                (mode=='physical' and type(zero) in (int,float) and np.isfinite(zero) and
                 type(offset) in (int,float) and np.isfinite(offset) and offset>=0 and
                 reference=='Relative GPR depth from explicit time zero; not an absolute vertical datum'))
        if (not isinstance(horizon,dict) or not isinstance(horizon.get("name"),str)
                or not isinstance(horizon.get("profile_name"),str)
                or not isinstance(horizon.get("entry_id"),str)
                or type(horizon.get("visible")) is not bool
                or not isinstance(horizon.get("color"),str)
                or not re.fullmatch(r"#[0-9a-fA-F]{6}",horizon["color"])
                or modality not in (None,'GPR','Traditional','ClearVu') or not valid_reference
                or type(horizon.get("horizon_id")) is not int or horizon["horizon_id"]<1):
            raise ValueError("Invalid horizon provenance.")
        try:
            points=np.asarray(horizon.get("vertices"),dtype=float)
            velocity=1. if sonar_horizon else float(horizon.get("velocity_m_s")); reference=float(horizon.get("reference_z_m"))
        except (ValueError,TypeError,OverflowError) as exc:
            raise ValueError("Invalid horizon geometry.") from exc
        if (points.ndim!=2 or points.shape[1]!=3 or not len(points) or not np.isfinite(points).all()
                or not np.isfinite([velocity,reference]).all() or velocity<=0 or reference!=0):
            raise ValueError("Invalid horizon geometry.")
        previous=0
        segments=horizon.get("segments")
        if not isinstance(segments,list) or not segments:
            raise ValueError("Invalid horizon segments.")
        for pair in segments:
            if (not isinstance(pair,list) or len(pair)!=2 or any(type(v) is not int for v in pair)
                    or not previous<=pair[0]<pair[1]<=len(points)):
                raise ValueError("Invalid horizon segments.")
            previous=pair[1]
        total_horizon+=len(points)
    if total_horizon>50000:
        raise ValueError("3D horizon vertex budget exceeded.")
    recorded=payload.get('recorded_bottom',[])
    if not isinstance(recorded,list) or len(recorded)>1000:raise ValueError('Invalid recorded-bottom list.')
    total_recorded=0
    tracks_by_id={track.get('entry_id'):track for track in tracks if isinstance(track.get('entry_id'),str)}
    for line in recorded:
        if (not isinstance(line,dict) or line.get('entry_id') not in tracks_by_id or
            line.get('vertical_reference')!='User-confirmed depth below transducer; relative, not an elevation or vertical datum' or
            line.get('provenance')!='Instrument-recorded bottom; depth convention confirmed by user; no draft, water level or datum correction' or
            not isinstance(line.get('name'),str) or not isinstance(line.get('profile_name'),str) or
            not isinstance(line.get('color'),str) or re.fullmatch(r'#[0-9a-fA-F]{6}',line['color']) is None):
            raise ValueError('Invalid recorded-bottom provenance.')
        track=tracks_by_id[line['entry_id']]
        if track.get('modality') not in ('Traditional','ClearVu') or not isinstance(track.get('positions'),list):
            raise ValueError('Recorded-bottom source does not match sonar navigation.')
        points=np.asarray(line.get('vertices'),dtype=float);positions=line.get('positions');segments=line.get('segments')
        if (points.ndim!=2 or points.shape[1]!=3 or not len(points) or not np.isfinite(points).all() or
            np.any(points[:,2]>=0) or not isinstance(positions,list) or len(positions)!=len(points) or
            any(type(p) is not int or p<0 for p in positions) or any(a>=b for a,b in zip(positions,positions[1:])) or
            not isinstance(segments,list) or not segments):raise ValueError('Invalid recorded-bottom geometry.')
        track_positions=np.asarray(track['positions'],dtype=np.int64);indices=np.searchsorted(track_positions,positions)
        if (np.any(indices>=len(track_positions)) or not np.array_equal(track_positions[indices],positions) or
            not np.allclose(np.asarray(track['points'])[indices,:2],points[:,:2],rtol=0,atol=1e-7)):
            raise ValueError('Recorded bottom differs from captured navigation.')
        previous=0
        for pair in segments:
            if (not isinstance(pair,list) or len(pair)!=2 or any(type(x) is not int for x in pair) or
                    pair[0]!=previous or not pair[0]<pair[1]<=len(points)):
                raise ValueError('Invalid recorded-bottom segments.')
            a,b=pair
            if not any(start<=indices[a]<=indices[b-1]<end for start,end in track['segments']):
                raise ValueError('Recorded bottom crosses a navigation gap.')
            previous=b
        if previous!=len(points):raise ValueError('Invalid recorded-bottom coverage.')
        total_recorded+=len(points)
    if total_recorded>50000:raise ValueError('Recorded-bottom vertex budget exceeded.')
    sidevu=payload.get("sidevu",[])
    if not isinstance(sidevu,list) or len(sidevu)>100:
        raise ValueError("Invalid SideVu layer list.")
    total_sidevu=0
    for item in sidevu:
        if isinstance(item,dict):validate_recording_link(item,'SideVu')
        side_id=item.get('entry_id') if isinstance(item,dict) else None
        if side_id is not None and not any(track.get('entry_id')==side_id and track.get('modality')=='SideVu'
                                           for track in payload['tracks']):
            raise ValueError('Invalid SideVu track identity.')
        method=item.get('depth_method') if isinstance(item,dict) else None
        valid_bottom=method=='recorded bottom'
        if isinstance(method,str) and method!='recorded bottom':
            horizon=item.get('depth_horizon_id');tolerance=item.get('picking_time_tolerance_ms')
            valid_bottom=(type(horizon) is int and horizon>0 and type(tolerance) in (int,float)
                and np.isfinite(tolerance) and 0<=tolerance<=1000
                and method==f"P{horizon} {'nearest' if tolerance else 'exact'} unique clock match"
                and isinstance(item.get('depth_source'),str) and 0<len(item['depth_source'])<=1024
                and isinstance(item.get('depth_horizon_name'),str) and len(item['depth_horizon_name'])<=1024)
        if (not isinstance(item,dict) or item.get("side") not in ("Port","Starboard")
                or not isinstance(item.get("name"),str) or len(item['name'])>1024
                or item.get("data_layer") not in ("ORIGINAL","PROCESSED")
                or not valid_bottom
                or item.get("vertical_reference")!="Relative zero plane; not water level or a vertical datum"
                or not isinstance(item.get("interpretation"),str)):
            raise ValueError("Invalid SideVu provenance.")
        try:
            points=np.asarray(item.get('points'),dtype=float)
            amplitudes=np.asarray(item.get('amplitudes'),dtype=float)
            resolution=float(item.get('resolution_m'))
        except (TypeError,ValueError,OverflowError) as exc:
            raise ValueError("Invalid SideVu geometry.") from exc
        if (points.ndim!=2 or points.shape[1]!=3 or not len(points) or not np.isfinite(points).all()
                or np.any(points[:,2]!=0) or amplitudes.shape!=(len(points),)
                or not np.isfinite(amplitudes).all() or not np.isfinite(resolution) or not .01<=resolution<=100):
            raise ValueError("Invalid SideVu geometry.")
        if 'colors' in item:
            colors=np.asarray(item['colors'])
            levels=np.asarray(item.get('display_levels'),dtype=float)
            if (colors.shape!=(256,3) or colors.dtype.kind not in 'iu' or np.any(colors<0) or np.any(colors>255)
                    or levels.shape!=(2,) or not np.isfinite(levels).all() or levels[0]>=levels[1]
                    or not isinstance(item.get('palette_name'),str) or len(item['palette_name'])>256):
                raise ValueError("Invalid SideVu palette or display levels.")
        total_sidevu+=len(points)
    if total_sidevu>30000:
        raise ValueError("SideVu point budget exceeded.")
    waypoints=payload.get('waypoints',[])
    if not isinstance(waypoints,list) or len(waypoints)>2000:
        raise ValueError('Invalid 3D waypoint list.')
    for item in waypoints:
        if (not isinstance(item,dict) or not isinstance(item.get('name'),str) or len(item['name'])>128
                or not isinstance(item.get('profile_name'),str) or len(item['profile_name'])>1024
                or not isinstance(item.get('entry_id'),str) or len(item['entry_id'])>1024
                or not isinstance(item.get('source_stream'),str) or len(item['source_stream'])>1024
                or not isinstance(item.get('color'),str) or re.fullmatch('#[0-9a-fA-F]{6}',item['color']) is None
                or type(item.get('record_id')) is not int or item['record_id']<0
                or item.get('kind') not in ('poi','waypoint','ground')
                or item.get('frame') not in ('navigation','sidevu')
                or (item.get('frame')=='sidevu' and not sidevu)
                or item.get('vertical_reference')!='Relative navigation plane; z=0, not an elevation or datum'
                or not isinstance(item.get('horizontal_provenance'),str) or len(item['horizontal_provenance'])>256):
            raise ValueError('Invalid 3D waypoint provenance.')
        position=np.asarray(item.get('position'),dtype=float)
        if position.shape!=(3,) or not np.isfinite(position).all() or position[2]!=0:
            raise ValueError('Invalid 3D waypoint position.')
    from .picking_cut_payload import validate_cut_pickings
    validate_cut_pickings(payload)
    return payload


def receive_scene(socket_name):
    from PySide6.QtNetwork import QLocalSocket
    socket = QLocalSocket()
    socket.connectToServer(socket_name)
    if not socket.waitForConnected(10000):
        raise RuntimeError("Could not connect to the EchoDZPRO 2D session.")
    data = bytearray()
    size = None
    while size is None or len(data) < size + 4:
        if socket.bytesAvailable() == 0 and not socket.waitForReadyRead(30000):
            raise RuntimeError("3D scene transfer was interrupted.")
        data.extend(bytes(socket.readAll()))
        if size is None and len(data) >= 4:
            size = struct.unpack("!I", data[:4])[0]
            if size < 2 or size > MAX_PACKET:
                raise ValueError("3D scene exceeds its transfer budget.")
    if len(data) != size + 4:
        raise ValueError("Unexpected 3D scene data.")
    return validate_payload(json.loads(data[4:].decode("utf-8"))), socket


def create_window(payload):
    import html
    from PySide6.QtCore import Qt, QSignalBlocker, QThread, Signal
    from PySide6.QtGui import QAction
    from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QPushButton,
                                   QSpinBox, QSplitter, QTreeWidget,
                                   QTreeWidgetItem, QVBoxLayout, QFileDialog,
                                   QComboBox, QMessageBox, QProgressBar, QDoubleSpinBox, QMenu,
                                   QScrollArea, QWidget, QFrame, QInputDialog, QProgressDialog)
    from .viewport_widget import ViewportWidget
    from vtkmodules.vtkCommonCore import vtkPoints
    from vtkmodules.vtkCommonDataModel import vtkCellArray, vtkPolyData
    from vtkmodules.vtkRenderingCore import vtkActor, vtkPolyDataMapper, vtkRenderer
    from vtkmodules.vtkRenderingCore import vtkAssembly
    from vtkmodules.vtkInteractionStyle import vtkInteractorStyleTrackballCamera
    import vtkmodules.vtkRenderingOpenGL2  # register the rendering backend
    import vtkmodules.vtkInteractionStyle  # register interaction styles

    class SceneDialog(QDialog):
        def showEvent(self,event):
            super().showEvent(event)
            if hasattr(self,'_detail_controller'):self._detail_controller.invalidate()
        def keyPressEvent(self, event):
            if event.key()==Qt.Key.Key_Escape:
                if hasattr(self,'_section_button') and self._section_button.isChecked():
                    self._section_button.setChecked(False);event.accept()
                else:self.close()
            else:
                super().keyPressEvent(event)
        def closeEvent(self, event):
            if getattr(self,'_retain_on_close',False) and not getattr(self,'_force_close',False):
                if hasattr(self,'_detail_controller'):self._detail_controller.invalidate()
                self.hide();event.ignore()
                callback=getattr(self,'_on_scene_hidden',None)
                if callback is not None:callback()
                return
            # A finished QThread may still have its queued GUI callback
            # pending. Keep VTK alive until that callback clears its job slot.
            jobs=[job for job in (getattr(self,'_terrain_job',None),getattr(self,'_basemap_job',None))
                  if job is not None]
            if jobs:
                self._close_when_ready=True
                for job in jobs:job.token.cancel()
                event.ignore()
                return
            if not getattr(self,"_vtk_closed",False) and hasattr(self,"_vtk_widget"):
                self._vtk_closed=True
                if hasattr(self,'_hover_info'):self._hover_info.close()
                if hasattr(self,'_detail_controller'):self._detail_controller.close()
                if hasattr(self,'_enforce_navigation_limits'):self._enforce_navigation_limits.detach()
                for viewer in tuple(getattr(self,'_archive_windows',())):
                    viewer._force_close=True;viewer.close()
                if hasattr(self,'_measurement_tool'):
                    self._measurement_tool.close()
                if hasattr(self,'_profile_selection_tool'):
                    self._profile_selection_tool.close()
                if hasattr(self,'_section_tool'):
                    self._section_tool.close()
                if hasattr(self,'_orientation_marker'):
                    self._orientation_marker.SetEnabled(0)
                if hasattr(self,'_profile_label_actors') and hasattr(self,'_vtk_renderer'):
                    for actor in self._profile_label_actors.values():
                        self._vtk_renderer.RemoveActor(actor)
                self._vtk_widget.close()
            super().closeEvent(event)
    window=SceneDialog()
    window.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint, True)
    window._vtk_closed=False
    window._terrain_job=None
    window._terrain_progress_dialog=None
    window._basemap_job=None
    window._picking_cuts_invalid=False
    window._picking_cut_links={}
    window._request_cut_check=None
    window._picking_check_pending=False
    window._close_when_ready=False
    window._terrain_data=None
    window._terrain_textured=False
    window._terrain_neutral_faces=0
    window._aligned_terrain_datum=None
    window._terrain_satellite=False
    window._vertical_placement=None
    window._visual_overlay_height=None
    window._track_terrain_binding=None
    window._track_visibility=None
    window._relative_visibility={}
    window._sidevu_placement=None
    window._sidevu_visibility={}
    window._rsd_modes_current=dict(payload.get('rsd_modes',{}))
    window._rsd_sonar_choice={}
    window._water_level=None
    window._water_terrain=None
    window._recorded_basemap_overlay=False
    window._vertical_exaggeration=1.
    from .window_icon import icon_3d
    window.setWindowIcon(icon_3d())
    window.setWindowTitle("EchoDZPRO — 3D navigation (experimental)")
    window.resize(1000,700)
    layout=QVBoxLayout(window)
    notice=QLabel('No profiles loaded. Use Scene → Open scene to open a saved 3D scene.' if payload.get('empty_scene') else
                  'Relative navigation and seismic zero-time plane: Z = 0. It is not an elevation, water level or vertical datum.')
    notice.setToolTip("Curtain layers identify ORIGINAL or PROCESSED amplitudes and the velocity model used for estimated depths. "
                      "This is a snapshot; use Refresh from 2D to rebuild it.")
    notice.setWordWrap(True)
    layout.addWidget(notice)
    if 'curtain omitted:' in payload.get('description','').lower():
        omitted=QLabel('Some profile layers could not be displayed. See the scene details below for the reason.')
        omitted.setObjectName('sceneOmittedCurtains3D');omitted.setWordWrap(True)
        omitted.setStyleSheet('color: #8a3400; background: #fff0cc; padding: 4px;')
        layout.addWidget(omitted)
    stale_notice=QLabel('2D project changed: this 3D scene is an older snapshot. Use Refresh from 2D to rebuild it.')
    stale_notice.setObjectName('sceneSnapshotStale3D')
    stale_notice.setWordWrap(True);stale_notice.setStyleSheet('color: #8a3400; background: #fff0cc; padding: 4px;')
    stale_notice.hide();layout.addWidget(stale_notice)
    window._snapshot_stale=False
    window._snapshot_epoch=0
    def set_snapshot_stale(stale):
        if type(stale) is not bool:raise ValueError('Invalid snapshot state.')
        if stale!=window._snapshot_stale:window._snapshot_epoch+=1
        window._snapshot_stale=stale
        if hasattr(window,'_detail_controller'):window._detail_controller.invalidate()
        if stale and hasattr(window,'_invalidate_picking_cuts'):
            window._invalidate_picking_cuts()
        stale_notice.setVisible(stale)
    window._set_snapshot_stale=set_snapshot_stale
    water_notice=QLabel('');water_notice.setTextFormat(Qt.TextFormat.PlainText);water_notice.setWordWrap(True);water_notice.hide()
    layout.addWidget(water_notice)
    navigation_notice=QLabel('');navigation_notice.setObjectName('navigationFrameNotice3D')
    navigation_notice.setTextFormat(Qt.TextFormat.PlainText);navigation_notice.setWordWrap(True);navigation_notice.hide()
    layout.addWidget(navigation_notice)
    basemap_credit=QLabel('Imagery: Esri, Maxar, Earthstar Geographics, and the GIS User Community. Relative display plane; not terrain or bathymetry.')
    basemap_credit.setWordWrap(True);basemap_credit.hide()
    splitter=QSplitter(Qt.Orientation.Horizontal)
    tree=QTreeWidget()
    tree.setObjectName("sceneLayersTree")
    tree.setHeaderLabels(["Scene Layers", "Opacity"])
    tree.setSelectionMode(tree.SelectionMode.ExtendedSelection)
    widget=ViewportWidget(splitter)
    window._vtk_capture_lock=getattr(widget, '_capture_lock', None)
    from .render_lifecycle import ViewportRedraw
    window._viewport_redraw=ViewportRedraw(window,widget)
    from .layer_tree_ui import configure_layer_tree,layer_tree_panel,set_suppressed_variant,suppressed_variant,set_internal_group
    tree_container=QWidget(splitter)
    tree_layout=QHBoxLayout(tree_container);tree_layout.setContentsMargins(0,0,0,0);tree_layout.setSpacing(4)
    tree_panel,window._layer_search_3d=layer_tree_panel(tree,tree_container)
    tree_layout.addWidget(tree_panel,1)
    splitter.addWidget(tree_container)
    splitter.addWidget(widget)
    configure_layer_tree(tree,splitter)
    layout.addWidget(splitter,1)
    renderer=vtkRenderer()
    renderer.SetBackground(.95,.96,.97)
    widget.GetRenderWindow().AddRenderer(renderer)
    interactor=widget.GetRenderWindow().GetInteractor()
    from .camera_controls import install_sonar_navigation
    install_sonar_navigation(interactor,viewport=widget)
    from .navigation_limits import install_limits
    window._enforce_navigation_limits=install_limits(interactor,renderer,widget.GetRenderWindow(),
                                                      is_alive=lambda:not window._vtk_closed)
    from .camera_controls import orientation_marker
    orientation,orientation_axes,orientation_button=orientation_marker(interactor,widget.GetRenderWindow(),window)
    window._orientation_marker=orientation
    window._orientation_axes=orientation_axes
    groups={}
    layers=[]
    layer_metadata={}
    waypoint_text={}
    from .reference_grid import relative_zero_grid,reference_grid_actor,style_reference_grid
    grid_geometry=relative_zero_grid(payload['tracks'])
    reference_grid=reference_grid_actor(grid_geometry) if grid_geometry is not None else None
    if reference_grid is not None:
        reference_grid.SetVisibility(False);renderer.AddActor(reference_grid)
    window._reference_grid_actor=reference_grid
    def sync_reference_grid():
        if hasattr(window,'_detail_controller'):window._detail_controller.invalidate()
        if reference_grid is None:return
        # The grid is a display reference only. Do not suggest a shared datum
        # when independently referenced modalities or placed surfaces coexist.
        visible={row.parent().text(0) for row,actor,_ in layers
                 if row.parent() is not None and actor.GetVisibility()}
        family={name for name in visible if name in ('Radar curtains','Radar instrument-relative',
                'Airborne instrument-relative','Sonar acoustic range','SideVu plan',
                'Recorded bottom (relative)')}
        if visible.intersection({'Seismic curtains','Horizons','Waypoints'}):family.add('relative-seismic')
        safe={'Navigation','Seismic curtains','Horizons','Waypoints','Radar curtains',
              'Radar instrument-relative','Airborne instrument-relative','Sonar acoustic range',
              'SideVu plan','SideVu markers','Recorded bottom (relative)'}
        reference_grid.SetVisibility(bool(visible) and not (visible-safe) and len(family)<=1
                                     and window._vertical_placement is None and window._sidevu_placement is None)
    window._sync_reference_grid=sync_reference_grid
    # Profile labels are scene-only annotations. Older snapshots may not
    # contain trace identities/positions: never infer them from names.
    from collections import Counter
    from .profile_labels import prepare_profile_labels,ProfileLabelSet
    identities=Counter(t.get('entry_id') for t in payload['tracks']
                       if isinstance(t.get('entry_id'),str) and t.get('entry_id'))
    channel_groups={}
    for track in payload['tracks']:
        recording=track.get('recording_id');mode=track.get('modality');entry=track.get('entry_id')
        if recording and mode in ('Traditional','ClearVu') and entry and identities[entry]==1:
            channel_groups.setdefault((recording,mode),[]).append(entry)
    channel_labels={entry:(mode if len(entries)==1 else f'{mode} — Ch. {index}')
                    for (_,mode),entries in channel_groups.items()
                    for index,entry in enumerate(entries,1)}
    eligible=[];skipped_labels=0
    for track in payload['tracks']:
        entry=track.get('entry_id');name=track.get('name')
        if (not isinstance(entry,str) or not entry.strip() or identities[entry]!=1 or
                any(ord(ch)<32 or ord(ch)==127 for ch in entry) or
                not isinstance(track.get('positions'),list) or not isinstance(name,str) or
                not name.strip() or len(name)>1024 or any(ord(ch)<32 or ord(ch)==127 for ch in name)):
            skipped_labels+=1;continue
        eligible.append(track)
    label_preparation=prepare_profile_labels(eligible)
    skipped_labels+=len(label_preparation.omitted)
    profile_labels=ProfileLabelSet(label_preparation)
    profile_label_actors=dict(profile_labels.actors)
    profile_name_enabled={entry:False for entry in profile_label_actors}
    # Only a verified recording identity permits consolidating names across
    # modalities; matching filenames alone do not establish common origin.
    label_recordings={track['entry_id']:track.get('recording_id') for track in eligible
                      if track['entry_id'] in profile_label_actors}
    for entry,actor in profile_label_actors.items():
        profile_labels.set_visible(entry,False)
        actor.GetTextProperty().SetColor(.05,.12,.17)
        actor.SetVisibility(False)
        renderer.AddActor(actor)
    window._profile_labels=profile_labels
    window._profile_label_actors=profile_label_actors
    window._profile_name_enabled=profile_name_enabled

    def sync_profile_labels():
        # Display a name only with its own visible, unambiguously placed
        # layer. Terrain-aligned radar is excluded: a variable surface does
        # not provide one known Z for the navigation anchor.
        allowed={'Navigation','Seismic curtains','Radar curtains','Radar instrument-relative',
                 'Airborne instrument-relative','Sonar acoustic range','SideVu plan'}
        scale=float(window._vertical_exaggeration)
        heights={}
        for row,actor,_ in layers:
            entry=layer_metadata.get(id(row),{}).get('entry_id')
            if (entry not in profile_label_actors or row.parent() is None or
                    row.parent().text(0) not in allowed or not actor.GetVisibility()
                    or actor.GetProperty().GetOpacity()<=0.):continue
            position=actor.GetPosition();orientation=actor.GetOrientation();origin=actor.GetOrigin()
            if any(abs(float(v))>1e-9 for v in (*position[:2],*orientation,*origin)):
                continue
            heights.setdefault(entry,[]).append(float(position[2])/scale)
        shown_recording_names=set()
        for entry in profile_label_actors:
            candidates=heights.get(entry,())
            valid=bool(candidates) and max(candidates)-min(candidates)<1e-7
            if valid:profile_labels.set_display_height(entry,candidates[0])
            recording=label_recordings.get(entry)
            if valid and profile_name_enabled[entry] and recording:
                key=(recording,profile_labels.name(entry))
                if key in shown_recording_names:valid=False
                else:shown_recording_names.add(key)
            profile_labels.set_layer_visible(entry,bool(valid))
    window._sync_profile_labels=sync_profile_labels
    from vtkmodules.vtkRenderingCore import vtkBillboardTextActor3D
    live_cursor=vtkBillboardTextActor3D();live_cursor.SetInput('+ 2D GPS')
    live_cursor.GetTextProperty().SetColor(0.,1.,1.);live_cursor.GetTextProperty().SetFontSize(18)
    live_cursor.PickableOff();live_cursor.SetVisibility(False);renderer.AddActor(live_cursor)
    window._live_cursor_value=None
    def refresh_live_cursor():
        current=window._live_cursor_value
        if current is None:
            live_cursor.SetVisibility(False);return
        entry_id,point=current
        matching=any(actor.GetVisibility() and layer_metadata.get(id(item),{}).get('entry_id')==entry_id
                     for item,actor,_ in layers)
        side_active=any(actor.GetVisibility() and item.parent() in (groups.get('SideVu plan'),groups.get('SideVu markers'))
                        for item,actor,_ in layers)
        terrain_visible=any(actor.GetVisibility() and item.parent() is groups.get('Terrain') for item,actor,_ in layers)
        placed_bottom_visible=any(actor.GetVisibility() and item.parent() is groups.get('Placed RSD bottom') for item,actor,_ in layers)
        placement=window._sidevu_placement if side_active else window._vertical_placement
        if (terrain_visible and placement is None) or placed_bottom_visible:matching=False
        height=float(placement.points[0,2])*window._vertical_exaggeration if placement is not None else 0.
        live_cursor.SetPosition(point[0],point[1],height);live_cursor.SetVisibility(matching)
    def set_live_cursor(value):
        if value is None:window._live_cursor_value=None
        else:
            entry_id,point=value
            import numpy as np
            if (not isinstance(entry_id,str) or len(entry_id)>1024 or not isinstance(point,(list,tuple))
                    or len(point)!=3 or not np.isfinite(point).all() or point[2]!=0):
                raise ValueError('Invalid live 2D cursor.')
            window._live_cursor_value=(entry_id,tuple(float(x) for x in point))
        refresh_live_cursor();widget.GetRenderWindow().Render()
    def sync_waypoint_text(item,actor):
        label=waypoint_text.get(id(item))
        if label is None:return
        point=actor.GetMapper().GetInput().GetPoint(0)
        position=actor.GetMatrix().MultiplyPoint((*point,1.))
        label.SetPosition(*position[:3]);label.SetVisibility(actor.GetVisibility())
    checked=Qt.CheckState.Checked
    unchecked=Qt.CheckState.Unchecked
    partial=Qt.CheckState.PartiallyChecked
    def add_layer(group_name, name, actor, metadata=None):
        """Register an actor under a group without changing its source data."""
        actor.SetScale(1.,1.,window._vertical_exaggeration)
        blocker=QSignalBlocker(tree)
        group=groups.get(group_name)
        if group is None:
            group=QTreeWidgetItem(tree, [group_name])
            group.setFlags(group.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            group.setCheckState(0, checked)
            group.setExpanded(True)
            groups[group_name]=group
            if group_name=='Navigation':set_internal_group(group)
        item=QTreeWidgetItem(group, [name])
        item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
        item.setCheckState(0, checked)
        opacity=QSpinBox(tree)
        opacity.setRange(0,100)
        opacity.setValue(100)
        opacity.setSuffix("%")
        opacity.setAccessibleName("Opacity: " + name)
        tree.setItemWidget(item,1,opacity)
        def set_opacity(value):
            actor.GetProperty().SetOpacity(value/100.)
            if id(item) in waypoint_text:waypoint_text[id(item)].GetTextProperty().SetOpacity(value/100.)
            sync_profile_labels()
            if hasattr(window,'_detail_controller'):window._detail_controller.invalidate()
            widget.GetRenderWindow().Render()
        opacity.valueChanged.connect(set_opacity)
        layers.append((item,actor,opacity))
        layer_metadata[id(item)]=metadata or {}
        del blocker
        return item
    def water_compatible(group):
        level=window._water_level
        if level is None or group is None:return False
        name=group.text(0)
        if name=='Water level':return True
        if name=='Terrain':
            return (level.terrain_datum is not None and window._water_terrain is window._terrain_data
                    and window._terrain_data is not None)
        if name in ('Navigation','Waypoints','Seismic curtains','Radar curtains','Horizons'):
            placement=window._vertical_placement
            return placement is not None and placement.reference.casefold()==level.datum.casefold()
        if name in ('SideVu plan','SideVu markers'):
            placement=window._sidevu_placement
            return placement is not None and placement.reference.casefold()==level.datum.casefold()
        if name=='Airborne terrain-aligned':
            return window._aligned_terrain_datum is not None and window._aligned_terrain_datum.casefold()==level.datum.casefold()
        if name=='Placed RSD bottom':
            datums=[layer_metadata.get(id(row),{}).get('datum') for row,_,_ in layers if row.parent() is group]
            return (level.terrain_datum is not None and window._water_terrain is window._terrain_data and
                    window._terrain_data is not None and bool(datums) and
                    all(isinstance(datum,str) and datum.casefold()==level.datum.casefold() for datum in datums))
        return False

    # Track requests are independent from the frame gates used by scientific
    # layers. They are initialized after the first scene-visibility decision.
    navigation_records={}
    def reconcile_navigation():
        controller=window._track_visibility
        if controller is None:return
        from .navigation_frame_policy import navigation_frame_policy,NavigationFrameDecision
        grouped={}
        for row,actor,_ in layers:
            if row.parent() is None or row.parent() is groups.get('Navigation') or not actor.GetVisibility():continue
            grouped.setdefault(row.parent().text(0),[]).append((row,actor))
        placed=window._vertical_placement
        placement=(None if placed is None else dict(datum=getattr(placed,'reference',None),
                    height_m=float(placed.points[0,2]),provenance=getattr(placed,'provenance',None)))
        binding=window._track_terrain_binding
        terrain_datum=(binding[1] if binding is not None and binding[0] is window._terrain_data else None)
        water_datum=window._water_level.datum if window._water_level is not None else None
        layer_datums={}
        for group in ('Airborne terrain-aligned','Placed RSD bottom'):
            if group in grouped:
                layer_datums[group]=[(window._aligned_terrain_datum if group=='Airborne terrain-aligned'
                    else layer_metadata.get(id(row),{}).get('datum')) for row,_ in grouped[group]]
        for group in ('Radar curtains','SideVu plan','SideVu markers'):
            relative=(placed if group=='Radar curtains' else window._sidevu_placement)
            if group not in grouped or relative is None:continue
            expected=float(relative.points[0,2])*window._vertical_exaggeration
            values=[]
            for _,actor in grouped[group]:
                position=actor.GetPosition();orientation=actor.GetOrientation();origin=actor.GetOrigin()
                valid=(all(abs(float(v))<1.e-7 for v in (*position[:2],*orientation,*origin))
                       and abs(float(position[2])-expected)<1.e-7)
                values.append(getattr(relative,'reference',None) if valid else None)
            layer_datums[group]=values
        messages=[]
        with QSignalBlocker(tree):
            for entry,(row,actor,pickable,tooltip) in navigation_records.items():
                decision=navigation_frame_policy(entry_id=entry,visible_groups=tuple(grouped),
                    placement=placement,terrain_datum=terrain_datum,water_datum=water_datum,
                    placed_layer_datums=layer_datums)
                visual=window._visual_overlay_height
                safe_visual={'Terrain','Waypoints','Seismic curtains','Horizons'}
                visual_active=visual is not None and 'Terrain' in grouped and set(grouped)<=safe_visual
                if visual_active:
                    decision=NavigationFrameDecision(True,False,'visual-only',
                        'Approximate visual overlay; no common datum or 3D measurements are established.')
                height=(visual if visual_active else (0. if placed is None else float(placed.points[0,2])))
                expected=height*window._vertical_exaggeration
                position=actor.GetPosition();orientation=actor.GetOrientation();origin=actor.GetOrigin()
                if (not all(abs(float(v))<1.e-7 for v in (*position[:2],*orientation,*origin))
                        or abs(float(position[2])-expected)>1.e-7):
                    decision=NavigationFrameDecision(False,False,None,'Track transform does not match the declared display plane.')
                state=controller.set_frame_allowed(entry,decision.allowed)
                row.setCheckState(0,checked if state.visible else unchecked)
                actor.SetVisibility(state.visible);actor.SetPickable(bool(pickable and state.visible and decision.pickable))
                row.setToolTip(0,(tooltip+'\n' if tooltip else '')+decision.notice+
                    ('\nRequested but hidden until the frame is compatible.' if state.requested and not state.frame_allowed else ''))
                if state.visible and not decision.pickable:messages.append(decision.notice)
                elif state.requested and not state.frame_allowed:messages.append('Track requested but hidden: '+decision.notice)
            group=groups.get('Navigation')
            if group is not None:
                states=[group.child(i).checkState(0) for i in range(group.childCount())]
                if states:group.setCheckState(0,checked if all(s==checked for s in states) else
                    unchecked if all(s==unchecked for s in states) else partial)
        navigation_notice.setText(' '.join(dict.fromkeys(messages)));navigation_notice.setVisible(bool(messages))
    window._reconcile_navigation=reconcile_navigation

    def request_navigation(ids,visible):
        controller=window._track_visibility
        ids=tuple(dict.fromkeys(ids))
        if controller is None or not ids:return
        before={key:bool(navigation_records[key][1].GetVisibility()) for key in ids}
        controller.set_requested_many(ids,bool(visible));reconcile_navigation()
        if any(before[key] and not navigation_records[key][1].GetVisibility() for key in ids):
            tool=getattr(window,'_measurement_tool',None)
            if tool is not None and tool.first is not None:
                # The first click does not retain its source actor. Preserve
                # completed measurements but avoid finishing against a hidden track.
                tool.first=None;tool.message('Unfinished measurement cancelled after track visibility changed.')
        sync_profile_labels();refresh_live_cursor();sync_reference_grid()
        if window.isVisible():widget.GetRenderWindow().Render()
    window._request_navigation=request_navigation

    def change_visibility(item, column):
        if column != 0:
            return
        navigation=groups.get('Navigation')
        if window._track_visibility is not None and navigation is not None:
            if item is navigation:
                if item.checkState(0)!=partial:
                    request_navigation(tuple(navigation_records),item.checkState(0)==checked)
                return
            if item.parent() is navigation:
                entry=layer_metadata.get(id(item),{}).get('entry_id')
                if entry in navigation_records:
                    request_navigation((entry,),item.checkState(0)==checked);return
        frame_groups=('Seismic curtains','Radar curtains','Radar instrument-relative',
                      'Airborne instrument-relative','Airborne terrain-aligned',
                      'Sonar acoustic range','Recorded bottom (relative)',
                      'Placed RSD bottom','SideVu plan')
        prior_visible={id(layer) for layer,actor,_ in layers
                       if actor.GetVisibility() and layer.parent() is not None
                       and layer.parent().text(0) in frame_groups}
        if hasattr(window,'_section_button') and window._section_button.isChecked():window._section_button.setChecked(False)
        if hasattr(window,'_measurement_tool'):
            window._measurement_tool.clear()
        with QSignalBlocker(tree):
            if item in groups.values():
                state=item.checkState(0)
                if state == partial:
                    return
                for index in range(item.childCount()):
                    child=item.child(index)
                    if not suppressed_variant(child):child.setCheckState(0,state)
            # A relative navigation plane and a DEM with unknown datum must
            # never be displayed together as if they shared a vertical frame.
            selected_group=item if item in groups.values() else item.parent()
            isolated=(groups.get("Radar instrument-relative"),groups.get("Airborne instrument-relative"),groups.get("SideVu plan"),groups.get("SideVu markers"),groups.get("Sonar acoustic range"),groups.get('Recorded bottom (relative)'))
            if window._vertical_placement is None:
                isolated=(*isolated,groups.get("Radar curtains"))
            if item.checkState(0)==checked and selected_group in isolated:
                names=("Navigation","Waypoints","Seismic curtains","Radar curtains","Horizons","Terrain","Airborne terrain-aligned",'Placed RSD bottom')
                names=tuple(name for name in names if groups.get(name) is not selected_group)
                side_group_selected=selected_group in (groups.get('SideVu plan'),groups.get('SideVu markers'))
                sonar_group_selected=selected_group is groups.get('Sonar acoustic range')
                # An unplaced SideVu image may be shown with acoustic-range
                # curtains as an explicitly approximate horizontal overlay.
                # Placed SideVu still cannot share an undocumented datum.
                allow_sonar_side_overlay=window._sidevu_placement is None and (side_group_selected or sonar_group_selected)
                if side_group_selected and window._sidevu_placement is not None:
                    names=tuple(name for name in names if name!='Terrain')
                recorded_overlay=(selected_group is groups.get('Recorded bottom (relative)')
                                  and window._recorded_basemap_overlay)
                if (not side_group_selected or window._sidevu_placement is not None) and not recorded_overlay:
                    names=(*names,'Basemap')
                names+=tuple(name for name in ("Radar instrument-relative","Airborne instrument-relative","SideVu plan","SideVu markers","Sonar acoustic range",'Recorded bottom (relative)')
                             if groups.get(name) is not selected_group and not (side_group_selected and name in ('SideVu plan','SideVu markers'))
                             and not (allow_sonar_side_overlay and ((side_group_selected and name=='Sonar acoustic range')
                                 or (sonar_group_selected and name in ('SideVu plan','SideVu markers')))))
                if sonar_group_selected:
                    # A recording can show one Traditional/ClearVu channel,
                    # but selecting it must not hide another RSD recording.
                    children=[selected_group.child(i) for i in range(selected_group.childCount())]
                    def sonar_record_key(child):
                        meta=layer_metadata.get(id(child),{})
                        # Old snapshots do not contain recording identities;
                        # do not infer an association from matching names.
                        return meta.get('recording_id') or ('entry',meta.get('entry_id') or id(child))
                    if item is selected_group:
                        chosen_by_recording={}
                        for child in children:
                            meta=layer_metadata.get(id(child),{})
                            if meta.get('kind')!='curtain' or child.checkState(0)!=checked:continue
                            key=sonar_record_key(child)
                            preferred=window._rsd_modes_current.get(key) if isinstance(key,str) else None
                            remembered=window._rsd_sonar_choice.get(key)
                            old=chosen_by_recording.get(key)
                            old_meta=layer_metadata.get(id(old),{}) if old is not None else {}
                            score=(int((meta.get('entry_id'),meta.get('data_layer'))==remembered),
                                   int(meta.get('modality')==preferred),int(meta.get('data_layer')=='PROCESSED'))
                            old_score=(int((old_meta.get('entry_id'),old_meta.get('data_layer'))==remembered),
                                       int(old_meta.get('modality')==preferred),int(old_meta.get('data_layer')=='PROCESSED'))
                            if old is None or score>old_score:chosen_by_recording[key]=child
                        for child in children:
                            meta=layer_metadata.get(id(child),{});chosen=chosen_by_recording.get(sonar_record_key(child))
                            if chosen is None:child.setCheckState(0,unchecked);continue
                            chosen_meta=layer_metadata.get(id(chosen),{})
                            if (meta.get('entry_id')!=chosen_meta.get('entry_id') or
                                    (meta.get('kind')=='curtain' and child is not chosen)):
                                child.setCheckState(0,unchecked)
                        for key,chosen in chosen_by_recording.items():
                            if isinstance(key,str):
                                chosen_meta=layer_metadata.get(id(chosen),{})
                                window._rsd_modes_current[key]=chosen_meta.get('modality')
                                window._rsd_sonar_choice[key]=(chosen_meta.get('entry_id'),chosen_meta.get('data_layer'))
                    else:
                        selected_meta=layer_metadata.get(id(item),{})
                        selected_record=sonar_record_key(item);selected_entry=selected_meta.get('entry_id')
                        if isinstance(selected_record,str):
                            if selected_meta.get('modality') in ('Traditional','ClearVu'):
                                window._rsd_modes_current[selected_record]=selected_meta['modality']
                            if selected_meta.get('kind')=='curtain':
                                window._rsd_sonar_choice[selected_record]=(selected_entry,selected_meta.get('data_layer'))
                        for sibling in children:
                            if sibling is item:continue
                            meta=layer_metadata.get(id(sibling),{})
                            if sonar_record_key(sibling)!=selected_record:continue
                            if (meta.get('entry_id')!=selected_entry or
                                    (selected_meta.get('kind')=='curtain' and meta.get('kind')=='curtain')):
                                sibling.setCheckState(0,unchecked)
                elif side_group_selected:
                    chosen=([selected_group.child(i) for i in range(selected_group.childCount())]
                            if item is selected_group else [item])
                    for row in chosen:
                        meta=layer_metadata.get(id(row),{});recording=meta.get('recording_id')
                        if row.checkState(0)==checked and isinstance(recording,str):
                            window._rsd_modes_current[recording]='SideVu'
                elif not side_group_selected and selected_group is not groups.get('Recorded bottom (relative)'):
                    chosen=item if item is not selected_group else (selected_group.child(0) if selected_group.childCount() else None)
                    chosen_id=layer_metadata.get(id(chosen),{}).get('entry_id') if chosen is not None else None
                    if item is selected_group and chosen_id is not None:
                        # Prefer the derived curtain when a whole group is enabled;
                        # do not render coincident original and processed surfaces.
                        for index in range(selected_group.childCount()):
                            candidate=selected_group.child(index)
                            meta=layer_metadata.get(id(candidate),{})
                            if meta.get('entry_id')==chosen_id and meta.get('data_layer')=='PROCESSED':
                                chosen=candidate; break
                    chosen_meta=layer_metadata.get(id(chosen),{}) if chosen is not None else {}
                    for index in range(selected_group.childCount()):
                        sibling=selected_group.child(index)
                        meta=layer_metadata.get(id(sibling),{})
                        same=chosen_id is not None and meta.get('entry_id')==chosen_id
                        if sibling is chosen:
                            sibling.setCheckState(0,checked)
                        elif not same or (chosen_meta.get('kind')=='curtain' and meta.get('kind')=='curtain'):
                            sibling.setCheckState(0,unchecked)
                for name in names:
                    other=groups.get(name)
                    if other is not None:
                        for index in range(other.childCount()):other.child(index).setCheckState(0,unchecked)
            elif item.checkState(0)==checked and selected_group in (groups.get("Navigation"),groups.get("Waypoints"),groups.get("Seismic curtains"),groups.get("Radar curtains"),groups.get("Horizons"),groups.get("Terrain")):
                names=(("Navigation","Waypoints","Seismic curtains","Radar curtains","Horizons") if selected_group is groups.get("Terrain") else ("Terrain","Radar curtains")) if window._vertical_placement is None else ()
                if window._visual_overlay_height is not None:
                    if selected_group is groups.get('Terrain'):
                        names=tuple(n for n in names if n not in ('Navigation','Waypoints','Seismic curtains','Horizons'))
                    elif selected_group in (groups.get('Navigation'),groups.get('Waypoints'),groups.get('Seismic curtains'),groups.get('Horizons')):
                        names=tuple(n for n in names if n!='Terrain')
                names=(*names,"Radar instrument-relative","Airborne instrument-relative","Sonar acoustic range",'Recorded bottom (relative)')
                if selected_group is not groups.get('Terrain'):names=(*names,'Placed RSD bottom')
                if selected_group is not groups.get('Terrain'):names=(*names,'Airborne terrain-aligned')
                if selected_group is not groups.get('Terrain') or window._sidevu_placement is None:
                    names=(*names,'SideVu plan','SideVu markers')
                if selected_group is groups.get("Terrain"):
                    names=(*names,'Basemap')
                    relative=[layer for layer,_,_ in layers if layer.parent() in
                              (groups.get("Navigation"),groups.get("Waypoints"),groups.get("Seismic curtains"),groups.get("Radar curtains"),groups.get("Horizons"))]
                    if any(layer.checkState(0)==checked for layer in relative):
                        window._relative_visibility={id(layer):layer.checkState(0)==checked for layer in relative}
                    sides=[layer for layer,_,_ in layers if layer.parent() in (groups.get('SideVu plan'),groups.get('SideVu markers'))]
                    if any(layer.checkState(0)==checked for layer in sides):
                        window._sidevu_visibility={id(layer):layer.checkState(0)==checked for layer in sides}
                for name in names:
                    other=groups.get(name)
                    if other is not None:
                        for index in range(other.childCount()):
                            other.child(index).setCheckState(0,unchecked)
            elif item.checkState(0)==checked and selected_group is groups.get('Airborne terrain-aligned'):
                chosen=item if item is not selected_group else (selected_group.child(0) if selected_group.childCount() else None)
                chosen_id=layer_metadata.get(id(chosen),{}).get('entry_id') if chosen is not None else None
                if chosen_id is not None:
                    for index in range(selected_group.childCount()):
                        sibling=selected_group.child(index)
                        if sibling is not chosen and layer_metadata.get(id(sibling),{}).get('entry_id')==chosen_id:
                            sibling.setCheckState(0,unchecked)
                for name in ('Navigation','Waypoints','Seismic curtains','Radar curtains','Horizons','Radar instrument-relative',
                             'Airborne instrument-relative','Sonar acoustic range','Recorded bottom (relative)','Placed RSD bottom','SideVu plan','SideVu markers','Basemap'):
                    other=groups.get(name)
                    if other is not None:
                        for index in range(other.childCount()):other.child(index).setCheckState(0,unchecked)
                terrain_group=groups.get('Terrain')
                if terrain_group is not None:
                    for index in range(terrain_group.childCount()):terrain_group.child(index).setCheckState(0,checked)
            elif item.checkState(0)==checked and selected_group is groups.get('Basemap'):
                incompatible=('Terrain','Radar instrument-relative','Airborne instrument-relative','Airborne terrain-aligned','Radar curtains','Sonar acoustic range','Placed RSD bottom')
                if not window._recorded_basemap_overlay:incompatible+=('Recorded bottom (relative)',)
                for name in incompatible:
                    other=groups.get(name)
                    if other is not None:
                        for index in range(other.childCount()):other.child(index).setCheckState(0,unchecked)
                if window._sidevu_placement is not None:
                    for name in ('SideVu plan','SideVu markers'):
                        other=groups.get(name)
                        if other is not None:
                            for index in range(other.childCount()):other.child(index).setCheckState(0,unchecked)
            elif item.checkState(0)==checked and selected_group is groups.get('Placed RSD bottom'):
                for name in ('Navigation','Waypoints','Seismic curtains','Radar curtains','Horizons','Radar instrument-relative',
                             'Airborne instrument-relative','Airborne terrain-aligned','Sonar acoustic range',
                             'Recorded bottom (relative)','SideVu plan','SideVu markers','Basemap'):
                    other=groups.get(name)
                    if other is not None:
                        for index in range(other.childCount()):other.child(index).setCheckState(0,unchecked)
                terrain_group=groups.get('Terrain')
                if terrain_group is not None:
                    for index in range(terrain_group.childCount()):terrain_group.child(index).setCheckState(0,checked)
            water_group=groups.get('Water level')
            if item.checkState(0)==checked and water_group is not None:
                if selected_group is water_group:
                    for group in groups.values():
                        if group is not water_group and not water_compatible(group):
                            for index in range(group.childCount()):group.child(index).setCheckState(0,unchecked)
                elif not water_compatible(selected_group) or any(
                    group is not water_group and not water_compatible(group) and
                    any(group.child(index).checkState(0)==checked for index in range(group.childCount()))
                    for group in groups.values()):
                    for index in range(water_group.childCount()):water_group.child(index).setCheckState(0,unchecked)
            for layer,actor,_ in layers:
                actor.SetVisibility(layer.checkState(0) == checked)
                sync_waypoint_text(layer,actor)
            if window._visual_overlay_height is not None and window._vertical_placement is None:
                terrain=groups.get('Terrain')
                on=terrain is not None and any(actor.GetVisibility() for row,actor,_ in layers if row.parent() is terrain)
                height=window._visual_overlay_height*window._vertical_exaggeration if on else 0.
                for row,actor,_ in layers:
                    if row.parent() in (groups.get('Navigation'),groups.get('Waypoints'),groups.get('Seismic curtains'),groups.get('Horizons')):
                        actor.SetPosition(0.,0.,height);sync_waypoint_text(row,actor)
            reconcile_navigation()
            for group in groups.values():
                states=[group.child(i).checkState(0) for i in range(group.childCount())
                        if not suppressed_variant(group.child(i))]
                if not states:continue
                group.setCheckState(0, checked if all(s == checked for s in states)
                                    else unchecked if all(s == unchecked for s in states)
                                    else partial)
            base=groups.get('Basemap')
            basemap_credit.setVisible(base is not None and any(actor.GetVisibility() for layer,actor,_ in layers if layer.parent() is base))
            water_notice.setVisible(water_group is not None and any(actor.GetVisibility() for layer,actor,_ in layers if layer.parent() is water_group))
            refresh_live_cursor()
            sync_profile_labels()
            sync_reference_grid()
            side_group=groups.get("SideVu plan")
            radar_group=groups.get("Radar instrument-relative")
            air_group=groups.get("Airborne instrument-relative")
            sonar_group=groups.get("Sonar acoustic range")
            bottom_group=groups.get('Recorded bottom (relative)')
            placed_bottom_group=groups.get('Placed RSD bottom')
            aligned_group=groups.get('Airborne terrain-aligned')
            physical_group=groups.get("Radar curtains")
            if placed_bottom_group is not None and any(actor.GetVisibility() for layer,actor,_ in layers if layer.parent() is placed_bottom_group):
                notice.setText('Recorded bottom placed using user-documented constant transducer elevation and datum. No datum conversion, draft or per-ping platform motion is inferred; see layer provenance.')
            elif bottom_group is not None and any(actor.GetVisibility() for layer,actor,_ in layers if layer.parent() is bottom_group):
                if window._recorded_basemap_overlay and base is not None and any(
                        actor.GetVisibility() for layer,actor,_ in layers if layer.parent() is base):
                    notice.setText('Recorded RSD bottom with satellite imagery on an arbitrary transducer-relative display plane. '
                        'User-confirmed visual overlay only: not terrain, bathymetry, a water level or an absolute vertical datum; '
                        'transducer draft and inter-profile height differences are not estimated.')
                else:
                    notice.setText('Recorded sonar bottom interpreted as depth below each transducer by user confirmation. Relative frame only: no draft, common water level or vertical datum is established. Other layers are hidden.')
            elif side_group is not None and any(actor.GetVisibility() for layer,actor,_ in layers if layer.parent() is side_group):
                placement=window._sidevu_placement
                if placement is None:
                    sonar_visible=sonar_group is not None and any(actor.GetVisibility() for layer,actor,_ in layers if layer.parent() is sonar_group)
                    if sonar_visible:
                        notice.setText('Approximate horizontal SideVu and sonar overlay on an arbitrary Z plane. '
                            'There is no established vertical relation or common datum; do not measure distances between these layers. '
                            'SideVu is not measured bathymetry; sonar range is not verified depth.')
                    else:
                        notice.setText("SideVu flat-plane projection using the selected bottom source. This is an approximate relative display, not measured bathymetry or a vertical datum. Other layers are hidden.")
                else:
                    message=f"SideVu flat plane at {placement.points[0,2]:g} m ({placement.reference}), source: {placement.provenance}. Approximate display, not measured bathymetry."
                    if window._terrain_data is not None and window._terrain_data.source.startswith('Copernicus DEM'):
                        message+=' '+_copernicus_credit(window._terrain_data.source)
                    if window._terrain_satellite:
                        message+=' Imagery: Esri, Maxar, Earthstar Geographics, and GIS User Community.'
                    notice.setText(message)
            elif aligned_group is not None and any(actor.GetVisibility() for layer,actor,_ in layers if layer.parent() is aligned_group):
                notice.setText('Airborne radar visually aligned to the DEM under a user-confirmed surface and datum interpretation. '
                               'DEM heights and radar depths are estimates; gaps remain empty. No vertical datum conversion was performed.')
            elif sonar_group is not None and any(actor.GetVisibility() for layer,actor,_ in layers if layer.parent() is sonar_group):
                notice.setText("Sonar acoustic range shown vertically as an isolated display. It is not verified physical depth, bathymetry or an absolute vertical datum. Other layers are hidden.")
            elif air_group is not None and any(actor.GetVisibility() for layer,actor,_ in layers if layer.parent() is air_group):
                surface=any(actor.GetVisibility() and layer_metadata.get(id(layer),{}).get('airborne_reference')=='surface_relative'
                            for layer,actor,_ in layers if layer.parent() is air_group)
                notice.setText("Airborne radar surface-relative time shown as equivalent distance. This is not elevation, topographic correction or a vertical datum. Other layers are hidden." if surface else
                    "Airborne radar instrument time shown as signed equivalent distance. This is not physical depth, topography or a vertical datum; the timing interpretation is listed on the layer. Other layers are hidden.")
            elif radar_group is not None and any(actor.GetVisibility() for layer,actor,_ in layers if layer.parent() is radar_group):
                notice.setText("GPR instrument-relative equivalent distance; time zero is unknown. This is not physical depth or an absolute vertical datum. Other layers are hidden.")
            elif window._vertical_placement is None and physical_group is not None and any(actor.GetVisibility() for layer,actor,_ in layers if layer.parent() is physical_group):
                notice.setText("GPR estimated depth is relative to its declared time zero, not an absolute vertical datum. Other layers are hidden until a common reference is documented.")
            elif water_group is not None and any(actor.GetVisibility() for layer,actor,_ in layers if layer.parent() is water_group) and not any(
                    actor.GetVisibility() and layer.parent() is not water_group for layer,actor,_ in layers):
                notice.setText('Documented water reference plane; not a shoreline or bathymetry.')
            else:
                terrain_group=groups.get("Terrain")
                if terrain_group is not None and any(actor.GetVisibility() for layer,actor,_ in layers if layer.parent() is terrain_group):
                    reference=(window._terrain_data.vertical_reference if window._terrain_data is not None else "Unknown vertical datum")
                    placement=window._vertical_placement
                    if placement is not None and reference.startswith("Unknown"):
                        reference+=f"; user-declared terrain datum: {placement.reference}"
                    message=(f"DEM elevations: {reference}. Approximate visual overlay: the seismic zero plane was shifted for display only; no common datum or 3D measurements are established."
                             if window._visual_overlay_height is not None else
                             f"DEM elevations: {reference}. Navigation hidden: its relative Z = 0 is not the DEM datum."
                             if placement is None else
                             f"DEM elevations: {reference}. Navigation and zero-time curtains placed at {placement.points[0,2]:g} m ({placement.reference}); uniform display plane, not individual measured elevations. Source: {placement.provenance}.")
                    if window._terrain_data is not None:
                        message+=" "+" ".join(window._terrain_data.warnings)
                        if window._terrain_data.source.startswith("Copernicus DEM"):
                            message+=" "+_copernicus_credit(window._terrain_data.source)
                    if window._terrain_textured:
                        message+=" RGB colours are sampled on a display mesh and interpolated; elevation refinement is not new measurement."
                        if window._terrain_neutral_faces:
                            message+=f" Gray indicates unavailable or uncertain imagery ({window._terrain_neutral_faces} faces)."
                    if window._terrain_satellite:
                        message+=" Imagery: Esri, Maxar, Earthstar Geographics, and GIS User Community."
                    notice.setText(message)
                else:
                    message="Relative navigation and seismic zero-time plane: Z = 0. It is not an elevation, water level or vertical datum."
                    if terrain_group is not None:message+=" Select Terrain to view the DEM separately."
                    notice.setText(message)
        # Layer changes also fire while the dialog is being constructed.
        # Defer the first render until the window and its graphics target are
        # ready; reopening schedules a redraw through ViewportRedraw.
        if window.isVisible():
            if item.checkState(0)==checked:
                from .camera_controls import focus_new_distant_layer
                now_visible={id(layer) for layer,actor,_ in layers if actor.GetVisibility()}
                selected_visible={id(layer) for layer,actor,_ in layers
                                  if actor.GetVisibility() and (layer is item or layer.parent() is item)}
                replaced_frame=bool(prior_visible-now_visible and selected_visible-prior_visible)
                focus_new_distant_layer(renderer,layers,item,force=replaced_frame)
            widget.GetRenderWindow().Render()
    # Populate the tree before connecting itemChanged. Setting a tooltip also
    # emits that signal; treating it as a visibility toggle can otherwise hide
    # the active curtain while an unrelated modality is being constructed.
    for track in payload["tracks"]:
        points=vtkPoints()
        for x,y,z in track["points"]:
            points.InsertNextPoint(float(x),float(y),float(z))
        lines=vtkCellArray()
        verts=vtkCellArray()
        for start,end in track["segments"]:
            target=verts if end-start == 1 else lines
            target.InsertNextCell(end-start)
            for index in range(start,end):
                target.InsertCellPoint(index)
        data=vtkPolyData()
        data.SetPoints(points)
        data.SetLines(lines)
        data.SetVerts(verts)
        mapper=vtkPolyDataMapper()
        mapper.SetInputData(data)
        actor=vtkActor()
        actor.SetMapper(mapper)
        color=track["color"].lstrip("#")
        if len(color)!=6:
            raise ValueError("Invalid 3D track color.")
        actor.GetProperty().SetColor(*(int(color[i:i+2],16)/255. for i in (0,2,4)))
        actor.GetProperty().SetLineWidth(4. if track["active"] else 2.5)
        actor.GetProperty().SetPointSize(5.)
        renderer.AddActor(actor)
        track_label=(channel_labels.get(track.get('entry_id'),track['modality'])+' — '+track['name']
                     if track.get('modality') in ('Traditional','ClearVu','SideVu') else track['name'])
        navigation_row=add_layer("Navigation", track_label, actor,
                  {'entry_id':track.get('entry_id'),'recording_id':track.get('recording_id'),
                   'vertical_reference':'Relative navigation plane; z=0, not an elevation or datum',
                   'provenance':track['name']+'; navigation preview; native unplaced coordinates'})
        # The track actors remain controllable through each profile's context
        # menu; a second visible tree category only duplicates those entries.
        navigation_row.setCheckState(0,checked)
        groups['Navigation'].setCheckState(0,checked)
        actor.SetVisibility(True)
    from types import SimpleNamespace
    from .curtain_render import build_curtain_actor
    processed_ids={c.get("entry_id") for c in payload.get("curtains",[]) if c["data_layer"]=="PROCESSED"}
    initial_active_entry=next((t.get('entry_id') for t in payload['tracks'] if t.get('active')),None)
    def initially_active(curtain):
        entry=curtain.get('entry_id')
        return entry==initial_active_entry if entry is not None and initial_active_entry is not None else bool(curtain.get('active'))
    active_instrument=None
    for curtain in payload.get("curtains",[]):
        airborne=curtain.get("modality")=="Airborne radar"
        sonar=curtain.get("modality") in ("Traditional","ClearVu")
        radar=curtain.get("modality") in ("GPR","Airborne radar")
        if sonar:
            import numpy as np
            actor=build_curtain_actor(SimpleNamespace(**curtain),clip=curtain["clip"],palette="sonar",
                                      levels=curtain['display_levels'],lut_rgb=np.asarray(curtain['colors'],dtype=np.uint8))
        else:
            actor=build_curtain_actor(SimpleNamespace(**curtain),clip=curtain["clip"],palette="radar" if radar else "seismic")
        renderer.AddActor(actor)
        name=(curtain["name"] + (f" — {curtain['modality']} | {curtain['data_layer']}, acoustic range" if sonar else
              f" — {curtain['data_layer']}, v={curtain['velocity_m_s']:g} m/s; relative Z"
              + ("; inverted polarity" if curtain["display_reversed"] else "")
              + f"; clip P{curtain['clip_percentile']:g}"))
        if 'bottom_horizon_id' in curtain:
            name=name.replace(f"v={curtain['velocity_m_s']:g} m/s",f"water v={curtain['velocity_m_s']:g} m/s",1)
            name+=f"; sediment v={curtain['sediment_velocity_m_s']:g} m/s, bottom P{curtain['bottom_horizon_id']}"
        group=("Sonar acoustic range" if sonar else "Airborne instrument-relative" if airborne else "Radar instrument-relative" if curtain.get("radar_mode")=="instrument_relative" else
               "Radar curtains" if radar else "Seismic curtains")
        if airborne:
            if curtain.get('airborne_reference')=='surface_relative':
                name+='; surface-relative equivalent distance, not elevation'
            else:name+=("; stored instrument time" if curtain['delay_mode']=='stored_axis' else "; header delay added")+", not physical depth"
        elif radar:
            name+=("; instrument-relative, not physical depth" if curtain["radar_mode"]=="instrument_relative" else
                   f"; time zero {curtain['zero_ns']:g} ns, offset {curtain['offset_m']:g} m")
        provenance=name
        if curtain.get('processing_operations'):
            provenance+='; processing: '+'; '.join(curtain['processing_operations'])
        if curtain.get('amplitude_interpretation'):
            provenance+='; '+curtain['amplitude_interpretation']
        if curtain.get('delay_provenance'):
            provenance+='; '+curtain['delay_provenance']
        if curtain.get('surface_provenance'):
            provenance+='; '+curtain['surface_provenance']+'; header delay cancels in stored-axis surface difference'
        label=(channel_labels.get(curtain.get('entry_id'),curtain['modality'])+' — '+curtain['name'] if sonar else curtain['name'])
        item=add_layer(group,label,actor,{'entry_id':curtain.get('entry_id'),
                                       'recording_id':curtain.get('recording_id'),
                                       'modality':curtain.get('modality'),
                                       'kind':'curtain','data_layer':curtain['data_layer'],
                                       'cut_view_token':curtain.get('cut_view_token'),
                                       'processing_details':curtain.get('processing_details',curtain.get('processing_operations',[])),
                                       'airborne_reference':curtain.get('airborne_reference'),
                                       'clip':curtain.get('clip'),
                                       'vertical_reference':curtain['vertical_reference'],
                                       'provenance':provenance+'; native unplaced coordinates'})
        if sonar:
            item.setToolTip(0,curtain['vertical_quantity']+'; '+curtain['amplitude_interpretation']+'; palette '+curtain['palette_name'])
        if airborne:
            item.setToolTip(0,provenance)
        if curtain["data_layer"]=="PROCESSED":
            item.setToolTip(0,"Processing stack: " + "; ".join(curtain.get('processing_details',curtain["processing_operations"]))
                + ('; '+curtain['surface_provenance'] if curtain.get('surface_provenance') else ''))
        elif curtain.get("entry_id") in processed_ids:
            item.setCheckState(0,unchecked)
            set_suppressed_variant(item,True)
        if not initially_active(curtain):
            item.setCheckState(0,unchecked)
        if airborne or radar or sonar:
            selected_rsd=payload.get('rsd_modes',{}).get(curtain.get('recording_id')) if sonar else None
            if (sonar and selected_rsd is not None and selected_rsd!=curtain['modality']) or (
                    not initially_active(curtain) and (not sonar or selected_rsd is None)):
                item.setCheckState(0,unchecked)
            if initially_active(curtain) and item.checkState(0)==checked:
                active_instrument=item
    from .horizon_render import build_horizon_actor
    horizon_rows={}
    active_curtain_ids={c.get('entry_id') for c in payload.get('curtains',[]) if initially_active(c)}
    for horizon in payload.get("horizons",[]):
        actor=build_horizon_actor(horizon)
        renderer.AddActor(actor)
        name=f"{horizon['profile_name']} — P{horizon['horizon_id']} {horizon['name']}"
        modality=horizon.get('modality')
        group=('Sonar acoustic range' if modality in ('Traditional','ClearVu') else
               'Radar instrument-relative' if modality=='GPR' and horizon['radar_mode']=='instrument_relative' else
               'Radar curtains' if modality=='GPR' else 'Horizons')
        velocity=horizon.get('velocity_m_s')
        provenance=name+(f"; v={velocity:g} m/s" if velocity is not None else '')+'; native unplaced coordinates'
        if 'bottom_horizon_id' in horizon:
            provenance+=f"; sediment v={horizon['sediment_velocity_m_s']:g} m/s, bottom P{horizon['bottom_horizon_id']}"
        item=add_layer(group,name,actor,{'entry_id':horizon['entry_id'],'recording_id':horizon.get('recording_id'),
                                       'modality':modality,'vertical_reference':horizon['vertical_reference'],
                                       'provenance':provenance,'kind':'horizon'})
        if group=='Horizons' or (modality=='GPR' and horizon['radar_mode']=='physical'):
            horizon_rows[id(item)]=horizon
        if modality is not None:item.setToolTip(0,horizon['vertical_quantity'])
        elif 'bottom_horizon_id' in horizon:item.setToolTip(0,provenance)
        selected_rsd=payload.get('rsd_modes',{}).get(horizon.get('recording_id')) if modality in ('Traditional','ClearVu') else None
        if not horizon["visible"] or horizon['entry_id'] not in active_curtain_ids:
            item.setCheckState(0,unchecked)
    recorded_rows=[]
    for bottom in payload.get('recorded_bottom',[]):
        actor=build_horizon_actor(bottom);renderer.AddActor(actor)
        name=f"{bottom['profile_name']} — recorded bottom"
        row=add_layer('Recorded bottom (relative)',name,actor,{'entry_id':bottom['entry_id'],
            'vertical_reference':bottom['vertical_reference'],'provenance':bottom['provenance'],'kind':'horizon'})
        row.setToolTip(0,bottom['provenance'])
        row.setCheckState(0,unchecked)
        horizon_rows[id(row)]={**bottom,'modality':'Recorded bottom','display_label':'Recorded bottom'}
        recorded_rows.append(row)
    for waypoint in payload.get('waypoints',[]):
        points=vtkPoints();points.InsertNextPoint(*waypoint['position'])
        cells=vtkCellArray();cells.InsertNextCell(1);cells.InsertCellPoint(0)
        data=vtkPolyData();data.SetPoints(points);data.SetVerts(cells)
        mapper=vtkPolyDataMapper();mapper.SetInputData(data);mapper.ScalarVisibilityOff()
        actor=vtkActor();actor.SetMapper(mapper);actor.GetProperty().SetPointSize(10.)
        color=waypoint['color'];actor.GetProperty().SetColor(*(int(color[i:i+2],16)/255. for i in (1,3,5)))
        renderer.AddActor(actor)
        name=f"{waypoint['name']} — {waypoint['profile_name']}"
        provenance=f"{waypoint['horizontal_provenance']}; {waypoint['source_stream']}; record {waypoint['record_id']}"
        group='SideVu markers' if waypoint['frame']=='sidevu' else 'Waypoints'
        row=add_layer(group,name,actor,{'entry_id':waypoint['entry_id'],
            'vertical_reference':waypoint['vertical_reference'],'provenance':provenance,
            'annotation_label':waypoint['name']})
        row.setToolTip(0,provenance+'; relative display plane, not elevation')
        from vtkmodules.vtkRenderingCore import vtkBillboardTextActor3D
        label=vtkBillboardTextActor3D();label.SetInput(waypoint['name']);label.SetDisplayOffset(8,8);label.GetTextProperty().SetFontSize(14)
        label.GetTextProperty().SetColor(*(int(color[i:i+2],16)/255. for i in (1,3,5)))
        renderer.AddActor(label);waypoint_text[id(row)]=label;sync_waypoint_text(row,actor)
    tree.itemChanged.connect(change_visibility)
    side_items=payload.get("sidevu",[])
    first_side=None
    if side_items:
        import numpy as np
        from .sidevu_render import sidevu_actor
        values=np.concatenate([np.asarray(item['amplitudes']) for item in side_items])
        lo,hi=np.percentile(values,[2.,98.])
        if lo==hi:lo,hi=lo-1.,hi+1.
        # Setting a tooltip emits itemChanged too; do not let layer creation
        # switch the isolated frame before all initial layers exist.
        side_blocker=QSignalBlocker(tree)
        for side in side_items:
            low,high=side.get('display_levels',(lo,hi))
            actor=sidevu_actor(side,vmin=float(low),vmax=float(high),colors=side.get('colors'))
            renderer.AddActor(actor)
            name=f"{side['name']} — {side['side']}, {side['data_layer']}, {side['resolution_m']:g} m"
            depth=side['depth_method']
            if 'depth_source' in side:
                depth+=f"; {side['depth_source']}; {side['depth_horizon_name']}; tolerance {side['picking_time_tolerance_ms']:g} ms"
            side_id=side.get('entry_id')
            if side_id is None:
                # Old snapshots can only be associated when the active track
                # was itself SideVu; never infer it from unrelated 2D data.
                side_id=next((track.get('entry_id') for track in payload['tracks']
                              if track.get('active') and track.get('modality')=='SideVu'),None)
            item=add_layer("SideVu plan",name,actor,{'entry_id':side_id,'recording_id':side.get('recording_id'),
                    'modality':'SideVu','vertical_reference':side['vertical_reference'],
                    'provenance':name+'; '+depth+'; '+side['interpretation']+'; native unplaced plane'})
            item.setToolTip(0,depth+'; '+side['interpretation']+'; palette '+side.get('palette_name','Thermal'))
            selected_rsd=payload.get('rsd_modes',{}).get(side.get('recording_id'))
            if selected_rsd is not None and selected_rsd!='SideVu':item.setCheckState(0,unchecked)
            active_track=next((track for track in payload['tracks'] if track.get('active')),None)
            if (active_track is None or active_track.get('modality')!='SideVu' or
                    (side_id is not None and side_id!=active_track.get('entry_id'))):
                item.setCheckState(0,unchecked)
            if first_side is None:first_side=item
        del side_blocker
    if payload.get('rsd_modes') and groups.get('Sonar acoustic range') is not None:
        # Enforce one displayed channel/variant for every recording, including
        # recordings that are not currently active in the 2D viewer.
        sonar_group=groups['Sonar acoustic range'];children=[sonar_group.child(i) for i in range(sonar_group.childCount())]
        selected={}
        active_entry=next((t.get('entry_id') for t in payload['tracks'] if t.get('active')),None)
        def initial_key(row):
            meta=layer_metadata.get(id(row),{})
            return meta.get('recording_id') or ('entry',meta.get('entry_id') or id(row))
        with QSignalBlocker(tree):
            for row in children:
                meta=layer_metadata.get(id(row),{})
                if meta.get('kind')!='curtain' or row.checkState(0)!=checked:continue
                key=initial_key(row);old=selected.get(key)
                old_meta=layer_metadata.get(id(old),{}) if old is not None else {}
                score=(int(meta.get('entry_id')==active_entry),int(meta.get('data_layer')=='PROCESSED'))
                old_score=(int(old_meta.get('entry_id')==active_entry),int(old_meta.get('data_layer')=='PROCESSED'))
                if old is None or score>old_score:selected[key]=row
            for row in children:
                meta=layer_metadata.get(id(row),{});chosen=selected.get(initial_key(row))
                if chosen is None:row.setCheckState(0,unchecked);continue
                chosen_meta=layer_metadata.get(id(chosen),{})
                if (meta.get('entry_id')!=chosen_meta.get('entry_id') or
                        (meta.get('kind')=='curtain' and row is not chosen)):
                    row.setCheckState(0,unchecked)
            for key,row in selected.items():
                if isinstance(key,str):
                    meta=layer_metadata.get(id(row),{})
                    window._rsd_sonar_choice[key]=(meta.get('entry_id'),meta.get('data_layer'))
    # Build both independent groups before deciding the initial isolated frame.
    # Previously an existing recorded-bottom layer prevented SideVu layers
    # from being created at all, even though both were present in the payload.
    if recorded_rows and any(row.checkState(0)==checked for row in recorded_rows):
        change_visibility(recorded_rows[0].parent(),0)
    elif payload.get('rsd_modes'):
        active_track=next((track for track in payload['tracks'] if track.get('active')),None)
        active_recording=active_track.get('recording_id') if active_track else None
        active_mode=active_track.get('modality') if active_track else None
        if active_mode=='SideVu':
            side=next((row for row,_,_ in layers if row.parent() is groups.get('SideVu plan')
                       and layer_metadata.get(id(row),{}).get('recording_id')==active_recording
                       and row.checkState(0)==checked),None)
            if side is None:side=next((row for row,_,_ in layers if row.checkState(0)==checked),None)
            if side is not None:change_visibility(side,0)
        elif active_mode in ('Traditional','ClearVu') and active_instrument is not None:
            change_visibility(active_instrument,0)
        else:
            initial=next((row for row,_,_ in layers if row.parent() is groups.get('Seismic curtains')
                          and row.checkState(0)==checked),None)
            if initial is None and active_instrument is not None:initial=active_instrument
            if initial is None:initial=next((row for row,_,_ in layers if row.checkState(0)==checked),None)
            if initial is not None:change_visibility(initial,0)
    elif first_side is not None:
        change_visibility(first_side,0)
    elif active_instrument is not None:
        change_visibility(active_instrument,0)
    else:
        # Apply the initial check states to the actors even when the active
        # data is seismic (which has no isolated instrument-relative frame).
        initial=next((item for item,_,_ in layers
                      if item.parent() is groups.get('Seismic curtains')
                      and item.checkState(0)==checked),None)
        if initial is None:
            initial=next((item for item,_,_ in layers if item.checkState(0)==checked),None)
        if initial is not None:change_visibility(initial,0)
    from .track_visibility import TrackVisibility
    initial_tracks=[]
    for row,actor,_ in layers:
        if row.parent() is not groups.get('Navigation'):continue
        meta=layer_metadata.get(id(row),{});entry=meta.get('entry_id');recording=meta.get('recording_id')
        if not isinstance(entry,str) or not entry.strip() or identities[entry]!=1 or entry in navigation_records:continue
        if recording is not None and (not isinstance(recording,str) or not recording.strip()):continue
        if len(entry)>1024 or any(ord(c)<32 or ord(c)==127 for c in entry):continue
        if recording is not None and (len(recording)>1024 or any(ord(c)<32 or ord(c)==127 for c in recording)):continue
        navigation_records[entry]=(row,actor,bool(actor.GetPickable()),row.toolTip(0))
        # All known tracks are requested initially. Frame gating may still
        # hide or make them non-pickable when vertical references differ.
        initial_tracks.append(dict(entry_id=entry,recording_id=recording,requested=True,frame_allowed=True))
    if initial_tracks:
        window._track_visibility=TrackVisibility(initial_tracks)
        reconcile_navigation();sync_profile_labels()
    sync_reference_grid()
    renderer.ResetCamera()
    from .camera_controls import focus_distant_initial_profile
    active_id=next((track.get('entry_id') for track in payload['tracks'] if track.get('active')),None)
    focus_distant_initial_profile(renderer,layers,layer_metadata,active_id)
    camera=renderer.GetActiveCamera()
    from .camera_controls import initial_oblique_camera
    initial_oblique_camera(camera)
    renderer.ResetCameraClippingRange()
    from vtkmodules.vtkRenderingCore import vtkCamera
    initial_camera=vtkCamera();initial_camera.DeepCopy(camera)
    controls=QHBoxLayout()
    terrain_controls=QHBoxLayout()
    reset=QPushButton("Reset camera")
    reset.setObjectName('resetCamera3D')
    controls.addWidget(reset)
    from .camera_controls import camera_menu,navigation_button
    navigation=navigation_button(renderer,widget.GetRenderWindow(),window,constrain=window._enforce_navigation_limits)
    controls.addWidget(navigation)
    from .camera_controls import navigation_overlay
    window._navigation_overlay=navigation_overlay(widget,navigation,reset)
    def camera_reference_key():
        return (tuple(sorted(id(item) for item,actor,_ in layers if actor.GetVisibility())),
                id(window._terrain_data),id(window._vertical_placement),
                id(window._sidevu_placement),id(window._water_level))
    camera_views=camera_menu(renderer,widget.GetRenderWindow(),window,
        get_exaggeration=lambda:exaggeration.value(),set_exaggeration=lambda value:exaggeration.setValue(value),
        reference_key=camera_reference_key)
    controls.addWidget(camera_views)
    from .camera_bookmarks import CameraBookmarks,bookmark_button
    def render_camera():renderer.ResetCameraClippingRange();widget.GetRenderWindow().Render()
    window._camera_bookmarks=CameraBookmarks(camera,lambda:exaggeration.value(),
        lambda value:exaggeration.setValue(value),camera_reference_key,render_camera)
    bookmarks=bookmark_button(window._camera_bookmarks,window)
    controls.addWidget(bookmarks)
    focus_button=QPushButton('Focus selection')
    focus_button.setObjectName('focusSelection3D')
    focus_button.setToolTip('Fit the visible selected layers or groups without changing their data.')
    controls.addWidget(focus_button)
    flat_basemap_button=QPushButton('Satellite plane')
    flat_basemap_button.setObjectName('satellitePlane3D')
    flat_basemap_button.setEnabled(payload.get('origin_lon') is not None)
    flat_basemap_button.setToolTip('Load Esri imagery on a relative display plane; no elevation is inferred.')
    controls.addWidget(flat_basemap_button)
    recorded_overlay_button=QPushButton('RSD + satellite (relative)')
    recorded_overlay_button.setObjectName('recordedBasemapOverlay3D')
    recorded_overlay_button.setCheckable(True);recorded_overlay_button.setEnabled(False)
    recorded_overlay_button.setToolTip('Allow an explicitly confirmed visual overlay; the satellite plane has no measured height.')
    controls.addWidget(recorded_overlay_button)
    surface_button=QPushButton('Interpolate surface…')
    surface_button.setObjectName('interpolateSurface3D')
    controls.addWidget(surface_button)
    clip_curtain_button=QPushButton('Clip curtain…')
    clip_curtain_button.setObjectName('clipCurtain3D')
    clip_curtain_button.setToolTip('Create a separate display-only curtain clipped in its native Z reference.')
    controls.addWidget(clip_curtain_button)
    scene_export_button=QPushButton('Export…')
    scene_export_button.setObjectName('exportScene3D')
    controls.addWidget(scene_export_button)
    scene_import_button=QPushButton('Open scene…')
    scene_import_button.setObjectName('openScene3D')
    controls.addWidget(scene_import_button)
    refresh_button=QPushButton('↻')
    refresh_button.setObjectName('refreshScene3D');refresh_button.setEnabled(False)
    refresh_button.setAccessibleName('Refresh from 2D')
    refresh_button.setToolTip('Rebuild from the connected 2D project; 3D-only work is not transferred.')
    controls.addWidget(refresh_button)
    window._refresh_callback=None
    refresh_button.clicked.connect(lambda:window._refresh_callback() if window._refresh_callback is not None else None)
    window._refresh_button=refresh_button
    exaggeration=QDoubleSpinBox()
    exaggeration.setObjectName("verticalExaggeration3D")
    exaggeration.setRange(.01,100.)
    exaggeration.setDecimals(2)
    exaggeration.setValue(1.)
    exaggeration.setSuffix("×")
    exaggeration.setToolTip("Display-only vertical exaggeration; 1× uses the same scale in all metric axes.")
    controls.addWidget(QLabel("Vertical exaggeration"))
    controls.addWidget(exaggeration)
    load_dem=QPushButton("Load local DEM…")
    load_dem.setObjectName("loadDem")
    terrain_controls.addWidget(load_dem)
    online_dem=QPushButton("Copernicus DEM…")
    online_dem.setObjectName("onlineDem")
    online_dem.setToolTip("Download surface terrain for the displayed geographic area (not bathymetry).")
    terrain_controls.addWidget(online_dem)
    load_imagery=QPushButton("Load local RGB…")
    load_imagery.setObjectName("loadImagery")
    load_imagery.setEnabled(False)
    load_imagery.setToolTip("RGB GeoTIFF; unavailable imagery remains neutral. Colours are sampled on a display mesh, not as new terrain measurements.")
    terrain_controls.addWidget(load_imagery)
    esri_imagery=QPushButton("Esri imagery")
    esri_imagery.setObjectName("esriImagery")
    esri_imagery.setEnabled(False)
    esri_imagery.setToolTip("Download map tile indices for the DEM area; imagery is a visual preview.")
    terrain_controls.addWidget(esri_imagery)
    place_vertical=QPushButton("Set vertical reference…")
    place_vertical.setObjectName("placeVertical")
    place_vertical.setEnabled(False)
    terrain_controls.addWidget(place_vertical)
    place_sidevu=QPushButton("Set SideVu plane…")
    place_sidevu.setObjectName("placeSideVu")
    place_sidevu.setEnabled(False)
    terrain_controls.addWidget(place_sidevu)
    place_bottom=QPushButton('Place RSD bottom…')
    place_bottom.setObjectName('placeRecordedBottom3D')
    place_bottom.setEnabled(False)
    place_bottom.setToolTip('Place one selected recorded-bottom profile using its documented transducer elevation and terrain datum.')
    terrain_controls.addWidget(place_bottom)
    water_button=QPushButton('Water level…')
    water_button.setObjectName('waterLevel3D')
    water_button.setToolTip('Add a documented horizontal reference plane; it is not a shoreline.')
    terrain_controls.addWidget(water_button)
    align_airborne=QPushButton('Align radar…')
    align_airborne.setObjectName('alignAirborneToDem3D')
    align_airborne.setEnabled(False)
    align_airborne.setToolTip('Create a display-only terrain-aligned layer from a selected surface-relative airborne curtain.')
    terrain_controls.addWidget(align_airborne)
    units=QComboBox()
    units.addItem("DEM unit: embedded",None)
    units.addItem("DEM unit: metres","m")
    units.addItem("DEM unit: feet","ft")
    terrain_controls.addWidget(units)
    progress=QProgressBar()
    progress.setRange(0,0)
    progress.setMaximumWidth(120)
    progress.hide()
    terrain_controls.addWidget(progress)
    cancel=QPushButton("Cancel")
    cancel.hide()
    terrain_controls.addWidget(cancel)
    controls.addWidget(QLabel("Drag: rotate  |  Middle drag: pan  |  Wheel: zoom"))
    controls.addStretch(1)
    from .compact_controls import build_compact_controls
    window._request_scene_mode=None
    bar,window._compact_menus,_=build_compact_controls(tree_container,tree_panel,reset=reset,
        navigation=navigation,camera=camera_views,exaggeration=exaggeration,progress=progress,cancel=cancel,
        scene=(scene_import_button,scene_export_button,refresh_button),
        tools=(bookmarks,focus_button,surface_button,clip_curtain_button),
        terrain=(flat_basemap_button,recorded_overlay_button,load_dem,online_dem,load_imagery,
                 esri_imagery,place_vertical,place_sidevu,place_bottom,water_button,align_airborne,units),
        on_sidevu=lambda:window._request_scene_mode('sidevu') if window._request_scene_mode else None,
        on_recorded_bottom=lambda:window._request_scene_mode('bottom') if window._request_scene_mode else None,
        orientation='vertical')
    for name in ('openSideVu3D','openRecordedBottom3D'):
        window._compact_menus['Scene'].findChild(QAction,name).setEnabled(False)
    tree_layout.insertWidget(0,bar)
    interaction_controls=QHBoxLayout()
    details_text=payload.get("description","")
    if skipped_labels:
        details_text+=f' | {skipped_labels} profile name(s) unavailable: missing or ambiguous navigation or label budget.'
    details=QLabel(details_text)
    details.setWordWrap(True)
    details.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    layout.addWidget(details)
    details.hide()
    notice.setToolTip(notice.toolTip()+'\n\nScene details: '+details_text)
    legend=QLabel()
    legend.setObjectName('sceneActiveLegend3D')
    legend.setWordWrap(True)
    layout.addWidget(legend)
    legend.hide()
    cursor_info=QLabel('')
    cursor_info.setObjectName('sceneCursorInfo3D')
    cursor_info.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    cursor_info.setToolTip('Scene-local X/Y and display Z. Trace number is the nearest rendered source vertex and may be approximate.')
    layout.addWidget(cursor_info)
    from .hover_info import HoverInfo
    window._hover_info=HoverInfo(window,interactor,renderer,layers,layer_metadata,cursor_info)
    known_track_ids={track.get('entry_id') for track in payload['tracks'] if isinstance(track.get('entry_id'),str)}
    def update_legend(missing=False):
        tracks=payload['tracks']
        shown=tracks if len(tracks)<=3 else [track for track in tracks if track['active']][:1]
        text=" | ".join(
            f'<span style="color:{html.escape(track["color"])}">●</span> '
            f'{html.escape(track["name"][:100])}{"…" if len(track["name"])>100 else ""} ({html.escape(track["modality"])})'
            + (" — active" if track['active'] else "") for track in shown)
        if len(tracks)>3:
            count=len(tracks)-len(shown)
            text+=(' | ' if text else '')+f'{count} other profiles — see Scene Layers'
        if missing:text+=(' | ' if text else '')+'Active 2D profile not in this scene.'
        legend.setText(text)
    def set_active_profile(entry_id, *, render=True):
        if entry_id is not None and entry_id not in known_track_ids:
            raise ValueError('Active profile is not present in the 3D snapshot.')
        for track in payload['tracks']:
            track['active']=entry_id is not None and track.get('entry_id')==entry_id
        for item,actor,_ in layers:
            if item.parent() is groups.get('Navigation'):
                actor.GetProperty().SetLineWidth(4. if entry_id is not None and
                    layer_metadata.get(id(item),{}).get('entry_id')==entry_id else 2.5)
        update_legend(missing=entry_id is None)
        if render:widget.GetRenderWindow().Render()
    initial_active=next((track.get('entry_id') for track in payload['tracks'] if track.get('active')),None)
    if initial_active is None:update_legend()
    else:set_active_profile(initial_active,render=False)
    window._set_active_profile=set_active_profile
    layout.addWidget(basemap_credit)
    def reset_camera():
        camera.DeepCopy(initial_camera)
        renderer.ResetCamera()
        renderer.ResetCameraClippingRange()
        widget.GetRenderWindow().Render()
    reset.clicked.connect(reset_camera)
    def set_exaggeration(value):
        if hasattr(window,'_detail_controller'):window._detail_controller.invalidate()
        if hasattr(window,'_section_button') and window._section_button.isChecked():window._section_button.setChecked(False)
        window._vertical_exaggeration=float(value)
        if hasattr(window,'_measurement_tool'):
            window._measurement_tool.set_exaggeration(value)
        terrain=groups.get('Terrain')
        overlay_on=window._visual_overlay_height is not None and terrain is not None and any(actor.GetVisibility() for row,actor,_ in layers if row.parent() is terrain)
        height=(float(window._visual_overlay_height) if overlay_on else
                float(window._vertical_placement.points[0,2]) if window._vertical_placement is not None else 0.)
        for item,actor,_ in layers:
            actor.SetScale(1.,1.,value)
            if item.parent() in (groups.get("Navigation"),groups.get("Waypoints"),groups.get("Seismic curtains"),groups.get("Radar curtains"),groups.get("Horizons")):
                actor.SetPosition(0.,0.,height*value)
            elif item.parent() in (groups.get('SideVu plan'),groups.get('SideVu markers')):
                side_height=float(window._sidevu_placement.points[0,2]) if window._sidevu_placement is not None else 0.
                actor.SetPosition(0.,0.,side_height*value)
            sync_waypoint_text(item,actor)
        profile_labels.set_vertical_transform(value)
        reconcile_navigation()
        sync_profile_labels()
        refresh_live_cursor()
        renderer.ResetCameraClippingRange()
        widget.GetRenderWindow().Render()
    exaggeration.valueChanged.connect(set_exaggeration)
    class TerrainThread(QThread):
        progressChanged=Signal(int,str)
        def __init__(self,path,unit,terrain=None,online=False,satellite=False,options=None,style=None):
            super().__init__(window)
            from echodzpro.readers.io import CancellationToken
            self.token=CancellationToken()
            self.path,self.unit=path,unit
            self.terrain=terrain
            self.online=online
            self.satellite=satellite
            self.options=options or {}
            self.style=style or self.options.get('style')
            self.result=None
            self.error=None
        def run(self):
            from types import SimpleNamespace
            try:
                from .terrain import load_terrain
                from .geometry import SceneError
                scene=SimpleNamespace(origin_lon=payload.get("origin_lon"),
                                      origin_lat=payload.get("origin_lat"),
                                      local_crs=payload.get("local_crs"),
                                      tracks=tuple(SimpleNamespace(points=t["points"]) for t in payload["tracks"]))
                from .terrain_render import build_terrain_actors
                face_coverage=None
                render_terrain=None
                if self.online:
                    from PySide6.QtCore import QStandardPaths
                    from pathlib import Path
                    from .terrain_online import prepare_online_terrain
                    cache=Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation))/"copernicus-dem"
                    terrain=prepare_online_terrain(scene,cache,token=self.token,
                        radius_km=self.options.get('radius_km'),resolution_m=self.options.get('resolution_m',30),
                        fallback=self.options.get('fallback',True),water_mask_path=self.options.get('water_mask_path'),
                        progress=lambda done,total,message:self.progressChanged.emit(int(100*done/max(total,1)),message))
                    if self.style=='elevation':
                        from .terrain_display import elevation_rgba
                        rgba=elevation_rgba(terrain)
                    else:rgba=None
                elif self.terrain is None:
                    terrain=load_terrain(self.path,scene,vertical_unit=self.unit,check=self.token.check)
                    rgba=None
                elif self.style in ('elevation','wireframe'):
                    terrain=self.terrain
                    if self.style=='elevation':
                        from .terrain_display import elevation_rgba
                        rgba=elevation_rgba(terrain)
                    else:rgba=None
                elif self.satellite:
                    import numpy as np
                    from .tilemap import plan_tiles
                    from .esri_tiles import fetch_mosaic
                    from .esri_terrain import sample_mosaic_on_terrain
                    terrain=self.terrain
                    ids=np.unique(terrain.faces.ravel())
                    image_scene=SimpleNamespace(origin_lon=scene.origin_lon,origin_lat=scene.origin_lat,
                                                local_crs=scene.local_crs,
                                                tracks=(SimpleNamespace(points=terrain.vertices[ids]),))
                    plan=plan_tiles(image_scene,cap=16)
                    mosaic=fetch_mosaic(plan,check=self.token.check)
                    from .imagery_mesh import refine_imagery_mesh
                    render_terrain=refine_imagery_mesh(terrain,check=self.token.check)
                    rgba,face_coverage=sample_mosaic_on_terrain(mosaic,render_terrain,scene,
                        check=self.token.check,include_face_coverage=True)
                else:
                    from .imagery import sample_terrain_imagery
                    from .imagery_mesh import refine_imagery_mesh
                    terrain=self.terrain
                    render_terrain=refine_imagery_mesh(terrain,check=self.token.check)
                    rgba,face_coverage=sample_terrain_imagery(self.path,render_terrain,scene,
                        check=self.token.check,include_face_coverage=True)
                actors=build_terrain_actors(render_terrain if render_terrain is not None else terrain,
                                            rgba,check=self.token.check,texture_faces=face_coverage)
                if self.style=='wireframe':
                    from .terrain_display import apply_wireframe
                    apply_wireframe(actors,True)
                if face_coverage is not None and not actors.textured_faces:
                    raise SceneError('No terrain triangles have reliable image coverage; the previous terrain is unchanged.')
                self.result=(terrain,actors,rgba is not None)
                self.token.check()
            except Exception as exc:
                self.error=exc

    class TerrainVisual:
        def __init__(self,parts):
            self.parts=tuple(p for p in parts if p is not None)
            self.assembly=vtkAssembly()
            for part in self.parts:
                self.assembly.AddPart(part)
        def SetVisibility(self,value):
            self.assembly.SetVisibility(value)
        def GetVisibility(self):
            return self.assembly.GetVisibility()
        def SetScale(self,x,y,z):
            self.assembly.SetScale(x,y,z)
        def GetProperty(self):
            return self
        def SetOpacity(self,value):
            for part in self.parts:
                part.GetProperty().SetOpacity(value)
        def GetOpacity(self):
            return self.parts[0].GetProperty().GetOpacity()

    class BasemapThread(QThread):
        def __init__(self):
            super().__init__(window)
            from echodzpro.readers.io import CancellationToken
            self.token=CancellationToken();self.result=None;self.error=None
        def run(self):
            from types import SimpleNamespace
            import numpy as np
            try:
                from .basemap_plane import prepare_basemap_plane
                from .terrain_render import build_terrain_actors
                from .geometry import SceneError
                scene=SimpleNamespace(origin_lon=payload.get('origin_lon'),origin_lat=payload.get('origin_lat'),
                    local_crs=payload.get('local_crs'),
                    tracks=tuple(SimpleNamespace(points=np.asarray(t['points'],dtype=float)) for t in payload['tracks']))
                terrain,colors,coverage=prepare_basemap_plane(scene,check=self.token.check,include_face_coverage=True)
                # Avoid concurrent VTK work while the viewport reads its
                # framebuffer; downloading imagery itself remains asynchronous.
                lock=getattr(widget, '_capture_lock', None)
                if lock is None:
                    actors=build_terrain_actors(terrain,colors,check=self.token.check,texture_faces=coverage)
                else:
                    with lock:
                        actors=build_terrain_actors(terrain,colors,check=self.token.check,texture_faces=coverage)
                if not actors.textured_faces:raise SceneError('No reliable satellite coverage in this view.')
                self.result=(terrain,actors);self.token.check()
            except Exception as exc:self.error=exc

    def basemap_finished(job):
        from echodzpro.readers.io import Cancelled
        window._basemap_job=None;flat_basemap_button.setEnabled(payload.get('origin_lon') is not None)
        if window._close_when_ready:
            window.close();job.deleteLater();return
        if job.error is None:
            terrain,actors=job.result
            basemap_credit.setText('Imagery: Esri, Maxar, Earthstar Geographics, and the GIS User Community. '
                'Relative display plane; not terrain or bathymetry.'+
                (' Gray indicates unavailable or uncertain imagery.' if actors.neutral_faces else ''))
            visual=TerrainVisual((actors.textured,actors.neutral))
            old=groups.pop('Basemap',None)
            if old is not None:
                for record in list(layers):
                    if record[0].parent() is old:
                        renderer.RemoveViewProp(record[1].assembly);layer_metadata.pop(id(record[0]),None);layers.remove(record)
                tree.takeTopLevelItem(tree.indexOfTopLevelItem(old))
            renderer.AddViewProp(visual.assembly)
            row=add_layer('Basemap','Esri satellite — relative plane',visual,
                {'vertical_reference':terrain.vertical_reference,
                 'provenance':f'Esri imagery sampled on a display plane; not terrain or bathymetry; {actors.textured_faces} textured faces, {actors.neutral_faces} neutral faces; conservative coverage approximation; {ESRI_CREDIT}',
                 'attribution':ESRI_CREDIT})
            # An opaque plane at zero time hides every curtain below it from
            # the initial camera. Keep the user's contextual opacity control.
            if any(meta.get('kind')=='curtain' for meta in layer_metadata.values()):
                layers[-1][2].setValue(60)
            with QSignalBlocker(tree):
                row.setToolTip(0,terrain.vertical_reference+f'; imagery is visual only; {actors.neutral_faces} faces without reliable coverage remain neutral')
            recorded_overlay_button.setEnabled(groups.get('Recorded bottom (relative)') is not None)
            incompatible=any(actor.GetVisibility() and item.parent() in
                (groups.get('Terrain'),groups.get('Radar instrument-relative'),groups.get('Radar curtains'),
                 groups.get('Airborne instrument-relative'),groups.get('Sonar acoustic range'),
                 None if window._recorded_basemap_overlay else groups.get('Recorded bottom (relative)'),
                 groups.get('Placed RSD bottom')) for item,actor,_ in layers)
            if window._sidevu_placement is not None:incompatible=True
            if incompatible:row.setCheckState(0,unchecked)
            else:change_visibility(row,0)
            widget.GetRenderWindow().Render()
        elif not isinstance(job.error,Cancelled):
            details.setText(details.text()+' | Esri satellite plane unavailable: '+str(job.error))
        job.deleteLater()

    def start_basemap():
        if window._vtk_closed or window._close_when_ready or window._basemap_job is not None or payload.get('origin_lon') is None:return
        job=BasemapThread();window._basemap_job=job;flat_basemap_button.setEnabled(False)
        job.finished.connect(lambda:basemap_finished(job));job.start()
    flat_basemap_button.clicked.connect(start_basemap)
    def toggle_recorded_basemap(enabled):
        base=groups.get('Basemap');bottom=groups.get('Recorded bottom (relative)')
        if enabled:
            if base is None or bottom is None or not base.childCount() or not bottom.childCount():
                with QSignalBlocker(recorded_overlay_button):recorded_overlay_button.setChecked(False)
                return
            answer=QMessageBox.question(window,'Relative RSD and satellite overlay',
                'Place satellite imagery on an arbitrary display plane near the RSD transducer zero '
                '(with a −0.01 m visual offset)? '
                'This is not terrain, bathymetry, water level or an absolute datum. '
                'No transducer draft or height differences between recordings are inferred. '
                'Only compare multiple recordings if their relative zeros are compatible.')
            if answer!=QMessageBox.StandardButton.Yes:
                with QSignalBlocker(recorded_overlay_button):recorded_overlay_button.setChecked(False)
                return
            window._recorded_basemap_overlay=True
            with QSignalBlocker(tree):
                base.child(0).setCheckState(0,checked)
                selected=next((bottom.child(i) for i in range(bottom.childCount())
                               if bottom.child(i).checkState(0)==checked),bottom.child(0))
                selected.setCheckState(0,checked)
            change_visibility(selected,0)
            reset_camera()
        else:
            window._recorded_basemap_overlay=False
            both_visible=base is not None and bottom is not None and all(
                any(actor.GetVisibility() for row,actor,_ in layers if row.parent() is group)
                for group in (base,bottom))
            if both_visible and base.childCount():
                with QSignalBlocker(tree):base.child(0).setCheckState(0,unchecked)
                change_visibility(base.child(0),0)
    recorded_overlay_button.toggled.connect(toggle_recorded_basemap)
    if payload.get('basemap_enabled'):
        from PySide6.QtCore import QTimer
        QTimer.singleShot(0,start_basemap)

    def install_terrain(terrain,actors,textured,satellite=False,imagery_source=None,style=None,visual_overlay=None):
        from pathlib import Path
        actor=TerrainVisual((actors.textured,actors.neutral))
        if terrain is not window._terrain_data:
            if visual_overlay:
                import numpy as np
                finite=np.asarray(terrain.vertices)[:,2]
                finite=finite[np.isfinite(finite)]
                if not len(finite):raise ValueError('The DEM has no finite height for a visual overlay.')
                window._visual_overlay_height=float(np.median(finite))
            else:window._visual_overlay_height=None
        if window._terrain_data is not None and terrain is not window._terrain_data:
            old_bottom=groups.pop('Placed RSD bottom',None)
            if old_bottom is not None:
                for record in list(layers):
                    if record[0].parent() is old_bottom:
                        renderer.RemoveViewProp(record[1]);layer_metadata.pop(id(record[0]),None);horizon_rows.pop(id(record[0]),None);layers.remove(record)
                tree.takeTopLevelItem(tree.indexOfTopLevelItem(old_bottom))
            old_aligned=groups.pop('Airborne terrain-aligned',None)
            if old_aligned is not None:
                for record in list(layers):
                    if record[0].parent() is old_aligned:
                        renderer.RemoveViewProp(record[1]);layer_metadata.pop(id(record[0]),None);layers.remove(record)
                tree.takeTopLevelItem(tree.indexOfTopLevelItem(old_aligned))
            window._aligned_terrain_datum=None
            window._track_terrain_binding=None
            window._vertical_placement=None
            window._sidevu_placement=None
            for item,relative_actor,_ in layers:
                if item.parent() in (groups.get("Navigation"),groups.get("Waypoints"),groups.get("Seismic curtains"),groups.get("Radar curtains"),groups.get("Horizons"),groups.get('SideVu plan'),groups.get('SideVu markers')):
                    relative_actor.SetPosition(0,0,0)
        old=groups.pop("Terrain",None)
        was_visible=True
        opacity=100
        if old is not None:
            for record in list(layers):
                if record[0].parent() is old:
                    if textured:
                        was_visible=bool(record[1].GetVisibility())
                        opacity=record[2].value()
                    renderer.RemoveViewProp(record[1].assembly)
                    layer_metadata.pop(id(record[0]),None)
                    layers.remove(record)
            tree.takeTopLevelItem(tree.indexOfTopLevelItem(old))
        renderer.AddViewProp(actor.assembly)
        provenance=terrain.source+'; display terrain mesh; '+'; '.join(terrain.warnings)
        if textured and style!='elevation':
            provenance+=f'; imagery: {imagery_source or ("Esri" if satellite else "local RGB")}; '
            provenance+=f'{actors.textured_faces} textured faces, {actors.neutral_faces} neutral faces; '
            provenance+=f'{actors.refinement_levels} linear display refinements; conservative coverage approximation'
        credits=[]
        if terrain.source.startswith('Copernicus DEM'):credits.append(_copernicus_credit(terrain.source))
        if satellite:credits.append(ESRI_CREDIT)
        if credits:provenance+='; '+' '.join(credits)
        item=add_layer("Terrain",Path(terrain.source).name,actor,{'vertical_reference':terrain.vertical_reference,
                       'provenance':provenance,'attribution':' '.join(credits)})
        if textured:
            item.setToolTip(0,f'Imagery preview: {actors.textured_faces} textured faces; {actors.neutral_faces} neutral faces. '
                               f'{actors.refinement_levels} display refinements add imagery samples, not elevation detail. '
                               'Coverage is conservatively approximated; source resolution and gaps are not reproduced exactly.')
        layers[-1][2].setValue(opacity)
        window._terrain_data=terrain
        window._terrain_textured=textured and style!='elevation'
        window._terrain_style=style or ('satellite' if satellite else 'neutral')
        window._terrain_neutral_faces=actors.neutral_faces if textured else 0
        window._terrain_satellite=satellite
        align_airborne.setEnabled(any(layer_metadata.get(id(row),{}).get('airborne_reference')=='surface_relative' for row,_,_ in layers))
        load_imagery.setEnabled(True)
        esri_imagery.setEnabled(True)
        place_vertical.setEnabled(True)
        place_sidevu.setEnabled(groups.get('SideVu plan') is not None)
        place_bottom.setEnabled(groups.get('Recorded bottom (relative)') is not None)
        if textured and not was_visible:
            item.setCheckState(0,unchecked)
            widget.GetRenderWindow().Render()
            return
        # Trigger the same exclusivity logic used for subsequent manual changes.
        change_visibility(item,0)
        if textured and window._vertical_placement is None and window._visual_overlay_height is None and style!='elevation':
            extra=" "+_copernicus_credit(terrain.source) if terrain.source.startswith("Copernicus DEM") else ""
            if satellite:
                extra+=" Imagery: Esri, Maxar, Earthstar Geographics, and GIS User Community."
            notice.setText(f"DEM: {terrain.vertical_reference}; navigation hidden. RGB colours are sampled on the display mesh ({actors.refinement_levels} linear refinements), not full-resolution imagery or new elevation measurements. "
                           f"{actors.neutral_faces} faces have no reliable imagery and remain neutral. " + " ".join(terrain.warnings) + extra)
        reset_camera()

    def terrain_finished(job):
        from pathlib import Path
        from echodzpro.readers.io import Cancelled
        window._terrain_job=None
        popup=window._terrain_progress_dialog;window._terrain_progress_dialog=None
        if popup is not None:
            try:popup.canceled.disconnect()
            except (RuntimeError,TypeError):pass
            popup.close();popup.deleteLater()
        progress.hide()
        progress.setRange(0,0)
        cancel.hide()
        surface_button.setEnabled(True)
        load_dem.setEnabled(True)
        online_dem.setEnabled(True)
        load_imagery.setEnabled(window._terrain_data is not None)
        esri_imagery.setEnabled(window._terrain_data is not None)
        place_vertical.setEnabled(window._terrain_data is not None)
        place_sidevu.setEnabled(window._terrain_data is not None and groups.get('SideVu plan') is not None)
        units.setEnabled(True)
        if window._close_when_ready:
            window.close()
        elif job.error is None:
            try:
                job.token.check()
                imagery_source=(Path(job.path).name if job.terrain is not None and not job.satellite and job.path else None)
                install_terrain(*job.result,satellite=job.satellite,imagery_source=imagery_source,
                    style=job.style,visual_overlay=job.options.get('visual_overlay') if job.online else None)
                if job.terrain is None and (not job.online or job.style=='satellite'):
                    start_terrain(None,imagery=True,satellite=True,options=job.options,style='satellite',show_progress=job.online)
            except Cancelled:
                pass
            except (ValueError,MemoryError,RuntimeError) as exc:
                QMessageBox.warning(window,"Terrain",str(exc))
        elif job.error is not None and not isinstance(job.error,Cancelled):
            if job.satellite:
                notice.setText(notice.text() + " Esri imagery unavailable; terrain remains unchanged. " + str(job.error))
            else:
                QMessageBox.warning(window,"Terrain",str(job.error))
        job.deleteLater()

    def start_terrain(path,unit=None,imagery=False,online=False,satellite=False,options=None,style=None,show_progress=False):
        if window._vtk_closed or window._close_when_ready or window._terrain_job is not None:
            return
        if payload.get("origin_lon") is None or payload.get("origin_lat") is None:
            QMessageBox.warning(window,"Terrain","A geographic reference is required for a local DEM.")
            return
        if imagery and window._terrain_data is None:
            return
        job=TerrainThread(path,unit,window._terrain_data if imagery else None,online=online,satellite=satellite,options=options,style=style)
        window._terrain_job=job
        load_dem.setEnabled(False)
        surface_button.setEnabled(False)
        online_dem.setEnabled(False)
        load_imagery.setEnabled(False)
        esri_imagery.setEnabled(False)
        place_vertical.setEnabled(False)
        place_sidevu.setEnabled(False)
        units.setEnabled(False)
        progress.show()
        cancel.show()
        if online or show_progress:
            popup=QProgressDialog('Downloading Copernicus DEM...' if online else 'Downloading satellite imagery...',
                                  'Cancel',0,100 if online else 0,window)
            popup.setWindowTitle('Preparing 3D terrain');popup.setWindowModality(Qt.WindowModality.WindowModal)
            popup.setAutoClose(False);popup.setAutoReset(False);popup.setMinimumDuration(0)
            popup.canceled.connect(job.token.cancel);window._terrain_progress_dialog=popup
            if online:
                progress.setRange(0,100)
                def update_terrain_progress(value,message):
                    progress.setValue(value);popup.setLabelText(message);popup.setValue(value)
                job.progressChanged.connect(update_terrain_progress)
            popup.show()
        job.finished.connect(lambda:terrain_finished(job))
        job.start()
    class AirborneTerrainThread(QThread):
        def __init__(self,terrain,vertices,faces,amplitudes,reference,metadata,label):
            super().__init__(window)
            from echodzpro.readers.io import CancellationToken
            self.token=CancellationToken();self.terrain=terrain;self.vertices=vertices;self.faces=faces
            self.amplitudes=amplitudes;self.reference=reference;self.metadata=metadata;self.label=label
            self.result=None;self.error=None
        def run(self):
            try:
                from types import SimpleNamespace
                from .terrain_curtain import align_curtain_to_terrain
                from .curtain_render import build_curtain_actor
                result=align_curtain_to_terrain(self.terrain,self.vertices,self.faces,self.amplitudes,check=self.token.check)
                source=SimpleNamespace(vertices=result.vertices,faces=result.faces,amplitudes=result.amplitudes,
                    vertical_reference=self.reference.datum)
                actor=build_curtain_actor(source,clip=self.metadata['clip'],palette='radar',check=self.token.check)
                self.result=(result,actor);self.token.check()
            except Exception as exc:self.error=exc
    def airborne_alignment_finished(job):
        from echodzpro.readers.io import Cancelled
        window._terrain_job=None;progress.hide();cancel.hide();align_airborne.setEnabled(window._terrain_data is not None)
        surface_button.setEnabled(True);load_dem.setEnabled(True);online_dem.setEnabled(True);units.setEnabled(True)
        load_imagery.setEnabled(window._terrain_data is not None);esri_imagery.setEnabled(window._terrain_data is not None)
        place_vertical.setEnabled(window._terrain_data is not None)
        place_sidevu.setEnabled(window._terrain_data is not None and groups.get('SideVu plan') is not None)
        if window._close_when_ready:window.close()
        elif job.error is None:
            try:
                job.token.check()
                if window._terrain_data is not job.terrain:raise ValueError('The DEM changed; start alignment again.')
                result,actor=job.result
                provenance=(job.metadata['provenance']+'; DEM: '+job.terrain.source+'; user-declared datum: '+job.reference.datum
                    +'; interpretation: '+job.reference.provenance+'; display-only interpolation; '
                    +f'{result.covered_intervals}/{result.total_intervals} intervals covered by valid DEM faces')
                renderer.AddActor(actor)
                row=add_layer('Airborne terrain-aligned',job.label+' — DEM aligned (estimate)',actor,
                    {'entry_id':job.metadata.get('entry_id'),'kind':'curtain','data_layer':job.metadata.get('data_layer'),
                     'vertical_reference':'User-declared DEM datum: '+job.reference.datum,'provenance':provenance})
                row.setToolTip(0,provenance);window._aligned_terrain_datum=job.reference.datum
                change_visibility(row,0);reset_camera()
            except Cancelled:pass
            except (ValueError,MemoryError,RuntimeError) as exc:QMessageBox.warning(window,'Airborne alignment',str(exc))
        elif not isinstance(job.error,Cancelled):QMessageBox.warning(window,'Airborne alignment',str(job.error))
        job.deleteLater()
    def start_airborne_alignment(item,reference):
        import numpy as np
        from .terrain_curtain_ui import TerrainCurtainReference
        from vtkmodules.util.numpy_support import vtk_to_numpy
        if window._terrain_job is not None:
            QMessageBox.information(window,'Airborne alignment','Wait for the current 3D operation to finish.');return
        if window._terrain_data is None or not isinstance(reference,TerrainCurtainReference):
            QMessageBox.warning(window,'Airborne alignment','A DEM and confirmed surface reference are required.');return
        metadata=layer_metadata.get(id(item),{});visual=next((actor for row,actor,_ in layers if row is item),None)
        if metadata.get('airborne_reference')!='surface_relative' or visual is None:
            QMessageBox.warning(window,'Airborne alignment','Select a surface-relative airborne curtain.');return
        datum=reference.datum.strip()
        known='EGM2008' if 'EGM2008' in window._terrain_data.vertical_reference else None
        water_datum=(window._water_level.terrain_datum if window._water_level is not None
                     and window._water_terrain is window._terrain_data else None)
        nav_datum=window._vertical_placement.reference if window._vertical_placement is not None else None
        side_datum=window._sidevu_placement.reference if window._sidevu_placement is not None else None
        if (not datum or datum.casefold() in ('unknown','none','relative','unassigned') or not reference.provenance.strip()
                or (known is not None and datum.casefold()!=known.casefold())
                or any(other is not None and datum.casefold()!=other.casefold()
                       for other in (window._aligned_terrain_datum,water_datum,nav_datum,side_datum))):
            QMessageBox.warning(window,'Airborne alignment','The DEM datum or interpretation is missing or incompatible with existing aligned layers.');return
        mesh=visual.GetMapper().GetInput();n=mesh.GetNumberOfPoints();m=mesh.GetNumberOfPolys()
        if n*180+m*120>128*1024**2 or mesh.GetPointData().GetScalars() is None:
            QMessageBox.warning(window,'Airborne alignment','Curtain exceeds the snapshot budget or lacks amplitudes.');return
        try:
            vertices=vtk_to_numpy(mesh.GetPoints().GetData()).copy()
            raw=vtk_to_numpy(mesh.GetPolys().GetData()).copy().reshape(-1,4)
            if np.any(raw[:,0]!=3):raise ValueError('Curtain must contain triangular faces.')
            faces=raw[:,1:].copy();amplitudes=vtk_to_numpy(mesh.GetPointData().GetScalars()).copy()
        except (ValueError,AttributeError,TypeError) as exc:
            QMessageBox.warning(window,'Airborne alignment',str(exc));return
        job=AirborneTerrainThread(window._terrain_data,vertices,faces,amplitudes,reference,dict(metadata),item.text(0))
        window._terrain_job=job;align_airborne.setEnabled(False);surface_button.setEnabled(False)
        load_dem.setEnabled(False);online_dem.setEnabled(False);load_imagery.setEnabled(False);esri_imagery.setEnabled(False)
        place_vertical.setEnabled(False);place_sidevu.setEnabled(False);units.setEnabled(False);progress.show();cancel.show()
        job.finished.connect(lambda:airborne_alignment_finished(job));job.start()
    def choose_airborne_alignment():
        selected=[item for item in tree.selectedItems() if layer_metadata.get(id(item),{}).get('airborne_reference')=='surface_relative']
        if len(selected)!=1:
            QMessageBox.information(window,'Airborne alignment','Select one surface-relative airborne curtain in Scene Layers.');return
        from .terrain_curtain_ui import TerrainCurtainDialog
        datum='EGM2008' if 'EGM2008' in window._terrain_data.vertical_reference else (window._aligned_terrain_datum or '')
        dialog=TerrainCurtainDialog(window,terrain_datum=datum)
        if dialog.exec()==QDialog.DialogCode.Accepted:start_airborne_alignment(selected[0],dialog.reference)
    align_airborne.clicked.connect(choose_airborne_alignment)
    class SurfaceThread(QThread):
        def __init__(self,lines,options):
            super().__init__(window)
            from echodzpro.readers.io import CancellationToken
            self.token=CancellationToken();self.lines=lines;self.options=options;self.result=None;self.error=None
        def run(self):
            try:
                from .horizon_surface import interpolate_horizon_surface
                from .terrain_render import build_terrain_actors
                from .section_compare import horizontal_reference
                surface=interpolate_horizon_surface(self.lines,max_edge_m=self.options.max_edge_m,
                    horizontal_reference=horizontal_reference(payload),check=self.token.check)
                actors=build_terrain_actors(surface,neutral_color=(.1,.8,.65),check=self.token.check)
                self.result=(surface,actors.neutral);self.token.check()
            except Exception as exc:self.error=exc
    def surface_finished(job):
        from echodzpro.readers.io import Cancelled
        window._terrain_job=None;progress.hide();cancel.hide();surface_button.setEnabled(True)
        load_dem.setEnabled(True);online_dem.setEnabled(True);units.setEnabled(True)
        load_imagery.setEnabled(window._terrain_data is not None);esri_imagery.setEnabled(window._terrain_data is not None)
        place_vertical.setEnabled(window._terrain_data is not None)
        place_sidevu.setEnabled(window._terrain_data is not None and groups.get('SideVu plan') is not None)
        if window._close_when_ready:window.close()
        elif job.error is None:
            try:
                job.token.check();surface,actor=job.result
                renderer.AddActor(actor)
                row=add_layer(job.options.group,f'Interpolated surface — max edge {job.options.max_edge_m:g} m',actor,
                    {'vertical_reference':surface.vertical_reference,'provenance':surface.description+'; '+job.options.provenance,
                     'kind':'interpolated_surface','datum':job.options.datum,
                     'source_ids':tuple(getattr(line,'source_id',None) for line in job.lines)})
                row.setToolTip(0,surface.description+' Reference: '+job.options.provenance)
                if window._vertical_placement is not None and job.options.group in ('Horizons','Radar curtains'):
                    actor.SetPosition(0,0,float(window._vertical_placement.points[0,2])*window._vertical_exaggeration)
                change_visibility(row,0);reset_camera()
            except Cancelled:pass
        elif not isinstance(job.error,Cancelled):QMessageBox.warning(window,'Surface',str(job.error))
        job.deleteLater()
    def start_surface(lines,options):
        if window._terrain_job is not None:return
        job=SurfaceThread(lines,options);window._terrain_job=job
        surface_button.setEnabled(False);load_dem.setEnabled(False);online_dem.setEnabled(False)
        load_imagery.setEnabled(False);esri_imagery.setEnabled(False);units.setEnabled(False)
        place_vertical.setEnabled(False);place_sidevu.setEnabled(False);progress.show();cancel.show()
        job.finished.connect(lambda:surface_finished(job));job.start()
    def choose_surface():
        from types import SimpleNamespace
        from .surface_ui import SurfaceDialog
        selected=[horizon_rows[id(item)] for item in tree.selectedItems() if id(item) in horizon_rows]
        if len(selected)<2:
            QMessageBox.information(window,'Surface','Select at least two horizon layers in the tree.')
            return
        modalities={item.get('modality') or 'Seismics' for item in selected}
        if modalities not in ({'Seismics'},{'GPR'},{'Recorded bottom'},{'Placed recorded bottom'}):
            QMessageBox.information(window,'Surface','Select horizons from the same measurement type and reference.')
            return
        if len({item['entry_id'] for item in selected})!=len(selected):
            QMessageBox.information(window,'Surface','Select one horizon per profile, from at least two different profiles.')
            return
        dialog=SurfaceDialog(window,selected)
        if dialog.exec()!=QDialog.DialogCode.Accepted:return
        lines=[];sources=[]
        for item,segment in zip(selected,dialog.options.segments,strict=True):
            start,end=item['segments'][segment]
            vertices=item['vertices'][start:end]
            lines.append(SimpleNamespace(vertices=vertices,segments=((0,len(vertices)),),vertical_reference=item['vertical_reference'],source_id=item['entry_id']))
            if item.get('modality') in ('Recorded bottom','Placed recorded bottom'):
                source=f"{item['profile_name']} recorded bottom segment {segment+1}; {item['provenance']}"
            else:source=f"{item['profile_name']} P{item['horizon_id']} segment {segment+1}; v={item['velocity_m_s']:g} m/s"
            if item.get('modality')=='GPR':
                source+=f"; time zero={item['zero_ns']:g} ns; antenna separation={item['offset_m']:g} m; estimated relative GPR depth"
            if 'bottom_horizon_id' in item:
                source+=f"; sediment v={item['sediment_velocity_m_s']:g} m/s; bottom P{item['bottom_horizon_id']}"
            sources.append(source)
        from .surface_ui import SurfaceOptions
        provenance=dialog.options.provenance+'; sources: '+', '.join(sources)
        group=('Placed RSD bottom' if modalities=={'Placed recorded bottom'} else 'Radar curtains' if modalities=={'GPR'} else
               'Recorded bottom (relative)' if modalities=={'Recorded bottom'} else 'Horizons')
        datum=selected[0].get('datum','') if modalities=={'Placed recorded bottom'} else ''
        start_surface(lines,SurfaceOptions(dialog.options.max_edge_m,provenance,dialog.options.segments,group,datum))
    surface_button.clicked.connect(choose_surface)
    class CurtainClipThread(QThread):
        def __init__(self,source,item,actor,metadata,interval):
            super().__init__(window)
            from echodzpro.readers.io import CancellationToken
            self.token=CancellationToken();self.source=source;self.item=item;self.actor=actor
            self.metadata=metadata;self.interval=interval;self.result=None;self.error=None
        def run(self):
            try:
                from .curtain_clip import clip_curtain
                self.result=clip_curtain(self.source,*self.interval,check=self.token.check)
                self.token.check()
            except Exception as exc:self.error=exc
    def curtain_clip_finished(job):
        from echodzpro.readers.io import Cancelled
        window._terrain_job=None;progress.hide();cancel.hide();clip_curtain_button.setEnabled(True)
        surface_button.setEnabled(True);load_dem.setEnabled(True);online_dem.setEnabled(True);units.setEnabled(True)
        load_imagery.setEnabled(window._terrain_data is not None);esri_imagery.setEnabled(window._terrain_data is not None)
        place_vertical.setEnabled(window._terrain_data is not None)
        place_sidevu.setEnabled(window._terrain_data is not None and groups.get('SideVu plan') is not None)
        if window._close_when_ready:window.close()
        elif job.error is None:
            actor=None;row=None;source_state=job.item.checkState(0)
            try:
                job.token.check()
                from vtkmodules.vtkRenderingCore import vtkActor,vtkPolyDataMapper
                mapper=vtkPolyDataMapper();mapper.ShallowCopy(job.actor.GetMapper());mapper.SetInputData(job.result)
                actor=vtkActor();actor.SetMapper(mapper);actor.GetProperty().DeepCopy(job.actor.GetProperty())
                actor.SetTexture(job.actor.GetTexture())
                actor.SetPosition(*job.actor.GetPosition());renderer.AddActor(actor)
                low,high=job.interval;metadata=dict(job.metadata)
                metadata.update(display_clipped=True,data_layer='CLIPPED',
                    provenance=metadata['provenance']+f'; native Z display clip [{low:g}, {high:g}] m; '
                    'edge geometry interpolated, not a new measurement; source unchanged; trace selection unavailable')
                name=job.item.text(0)+f' — Z [{low:g}, {high:g}] m'
                row=add_layer(job.item.parent().text(0),name,actor,metadata)
                row.setToolTip(0,metadata['vertical_reference']+'; '+metadata['provenance'])
                with QSignalBlocker(tree):job.item.setCheckState(0,unchecked)
                change_visibility(row,0)
            except Cancelled:pass
            except (ValueError,TypeError,KeyError,MemoryError,RuntimeError) as exc:
                if row is not None:
                    layers[:]=[record for record in layers if record[0] is not row]
                    layer_metadata.pop(id(row),None)
                    row.parent().removeChild(row)
                if actor is not None:renderer.RemoveActor(actor)
                with QSignalBlocker(tree):job.item.setCheckState(0,source_state)
                change_visibility(job.item,0)
                QMessageBox.warning(window,'Clip curtain',str(exc))
        elif not isinstance(job.error,Cancelled):QMessageBox.warning(window,'Clip curtain',str(job.error))
        job.deleteLater()
    def start_curtain_clip(item,interval):
        from vtkmodules.vtkCommonDataModel import vtkPolyData
        if window._terrain_job is not None:return
        metadata=layer_metadata.get(id(item),{})
        actor=next((visual for row,visual,_ in layers if row is item),None)
        if metadata.get('kind')!='curtain' or actor is None or getattr(actor,'parts',None):
            QMessageBox.information(window,'Clip curtain','Select one individual curtain layer.');return
        mapper=actor.GetMapper();data=mapper.GetInput() if mapper else None
        if (not isinstance(data,vtkPolyData) or
                data.GetNumberOfCells()*512+data.GetActualMemorySize()*8192>256*1024**2):
            QMessageBox.warning(window,'Clip curtain','Curtain geometry exceeds the working-memory budget.');return
        source=vtkPolyData();source.DeepCopy(data)
        job=CurtainClipThread(source,item,actor,metadata,interval);window._terrain_job=job
        clip_curtain_button.setEnabled(False);surface_button.setEnabled(False)
        load_dem.setEnabled(False);online_dem.setEnabled(False);load_imagery.setEnabled(False)
        esri_imagery.setEnabled(False);units.setEnabled(False);place_vertical.setEnabled(False);place_sidevu.setEnabled(False)
        progress.show();cancel.show();job.finished.connect(lambda:curtain_clip_finished(job));job.start()
    def choose_curtain_clip():
        import numpy as np
        from vtkmodules.util.numpy_support import vtk_to_numpy
        from .curtain_clip_ui import CurtainClipDialog
        if window._terrain_job is not None:return
        selected=[item for item in tree.selectedItems() if layer_metadata.get(id(item),{}).get('kind')=='curtain']
        if len(selected)!=1:
            QMessageBox.information(window,'Clip curtain','Select one individual curtain layer.');return
        item=selected[0];metadata=layer_metadata[id(item)]
        actor=next((visual for row,visual,_ in layers if row is item),None)
        mapper=actor.GetMapper() if actor is not None else None;data=mapper.GetInput() if mapper else None
        if data is None or data.GetPoints() is None or not data.GetNumberOfPolys():
            QMessageBox.warning(window,'Clip curtain','Selected curtain has no available faces.');return
        points=vtk_to_numpy(data.GetPoints().GetData())
        indices=vtk_to_numpy(data.GetPolys().GetConnectivityArray())
        if not len(indices) or np.any(indices<0) or np.any(indices>=len(points)):
            QMessageBox.warning(window,'Clip curtain','Selected curtain connectivity is invalid.');return
        z=points[indices,2]
        if not np.isfinite(z).all() or np.min(z)>=np.max(z):
            QMessageBox.warning(window,'Clip curtain','Selected curtain has no finite native Z range.');return
        dialog=CurtainClipDialog(float(np.min(z)),float(np.max(z)),metadata['vertical_reference'],window)
        if dialog.exec()==QDialog.DialogCode.Accepted:start_curtain_clip(item,dialog.interval)
    clip_curtain_button.clicked.connect(choose_curtain_clip)

    # Picking clips are independent 3D snapshots. VTK is only accessed here on
    # the owning GUI thread; the worker receives immutable NumPy snapshots.
    def invalidate_picking_cuts():
        job=window._terrain_job
        if getattr(job,'_picking_clip_job',False):job.token.cancel()
        if not window._picking_cut_links:return
        with QSignalBlocker(tree):
            for row,actor,_ in tuple(layers):
                source=window._picking_cut_links.get(id(row))
                if source is None:continue
                was_visible=bool(actor.GetVisibility())
                if was_visible:
                    original=next((rec for rec in layers if rec[0] is source),None)
                    if original is not None:
                        source.setCheckState(0,checked);original[1].SetVisibility(True)
                renderer.RemoveActor(actor)
                layers[:]=[record for record in layers if record[0] is not row]
                layer_metadata.pop(id(row),None);window._picking_cut_links.pop(id(row),None)
                if row.parent() is not None:row.parent().removeChild(row)
            for group in groups.values():
                states=[group.child(i).checkState(0) for i in range(group.childCount())
                        if not suppressed_variant(group.child(i))]
                if states:group.setCheckState(0,checked if all(s==checked for s in states) else
                    unchecked if all(s==unchecked for s in states) else partial)
        sync_profile_labels()
        widget.GetRenderWindow().Render()
    window._invalidate_picking_cuts=invalidate_picking_cuts

    def restore_picking_clip(item):
        """Remove one derived picking snapshot and show its unchanged source."""
        if window._terrain_job is not None or window._picking_check_pending:return
        source=window._picking_cut_links.get(id(item))
        derived=next((record for record in layers if record[0] is item),None)
        original=next((record for record in layers if record[0] is source),None)
        if derived is None or original is None:
            QMessageBox.warning(window,'Restore full curtain','The source curtain is unavailable. Refresh the 3D scene.');return
        group=item.parent()
        with QSignalBlocker(tree):
            renderer.RemoveActor(derived[1])
            layers.remove(derived);layer_metadata.pop(id(item),None)
            window._picking_cut_links.pop(id(item),None)
            group.removeChild(item)
            source.setCheckState(0,checked);original[1].SetVisibility(True)
            tree.clearSelection();source.setSelected(True)
        # Re-apply vertical-reference visibility rules and redraw after both
        # the derived removal and restoration have finished.
        change_visibility(source,0)
    window._restore_picking_clip=restore_picking_clip

    def picking_records(item):
        candidates=[record for record in layers if record[0] is item or record[0].parent() is item]
        by_entry={}
        for record in candidates:
            row,actor,_=record;meta=layer_metadata.get(id(row),{})
            if (meta.get('kind')!='curtain' or meta.get('display_clipped') or suppressed_variant(row)
                    or meta.get('data_layer') not in ('ORIGINAL','PROCESSED')):continue
            entry=meta.get('entry_id')
            if not isinstance(entry,str) or entry in by_entry:continue
            by_entry[entry]=record
        return by_entry

    class PickingClipThread(QThread):
        _picking_clip_job=True
        def __init__(self, snapshots, records, epoch):
            super().__init__(window)
            from echodzpro.readers.io import CancellationToken
            self.token=CancellationToken();self.snapshots=snapshots;self.records=records
            self.epoch=epoch;self.result=None;self.error=None
        def run(self):
            try:
                from .picking_clip_batch_prototype import clip_picking_batch
                self.result=clip_picking_batch([s.numeric for s in self.snapshots],check=self.token.check)
                self.token.check()
            except Exception as exc:self.error=exc

    def reset_picking_job(job):
        if window._terrain_job is job:window._terrain_job=None
        tree.setEnabled(True);exaggeration.setEnabled(True)
        progress.hide();cancel.hide();clip_curtain_button.setEnabled(True);surface_button.setEnabled(True)
        load_dem.setEnabled(True);online_dem.setEnabled(True);units.setEnabled(True)
        load_imagery.setEnabled(window._terrain_data is not None);esri_imagery.setEnabled(window._terrain_data is not None)
        place_vertical.setEnabled(window._terrain_data is not None)
        place_sidevu.setEnabled(window._terrain_data is not None and groups.get('SideVu plan') is not None)
        if job.isFinished():job.deleteLater()
        if window._close_when_ready:window.close()

    def picking_clip_finished(job):
        from echodzpro.readers.io import Cancelled
        if job.error is not None or window._snapshot_stale or window._picking_cuts_invalid:
            error=job.error;reset_picking_job(job)
            if error is not None and not isinstance(error,Cancelled):QMessageBox.warning(window,'Hide above by picking',str(error))
            return
        if window._request_cut_check is None:
            reset_picking_job(job)
            QMessageBox.warning(window,'Hide above by picking','The 2D project cannot be verified. The scene was unchanged.')
            return
        def checked_before_commit(ok):
            if window._terrain_job is not job:return
            if not ok or window._snapshot_stale or window._snapshot_epoch!=job.epoch or window._picking_cuts_invalid:
                reset_picking_job(job)
                QMessageBox.warning(window,'Hide above by picking','The 2D project changed or could not be verified. Refresh the 3D scene.')
                return
            created=[];added=[];before=[];group_states={id(g):g.checkState(0) for g in groups.values()}
            prior_children={id(g):{id(g.child(i)) for i in range(g.childCount())} for g in groups.values()}
            try:
                job.token.check()
                from .picking_subdivision_vtk_prototype import rebuild_vtk_picking_mesh
                from vtkmodules.vtkRenderingCore import vtkActor,vtkPolyDataMapper,vtkProperty
                prepared=[]
                for snapshot,outcome,record in zip(job.snapshots,job.result,job.records,strict=True):
                    row,source,spin,signature,horizon=record
                    if (not any(r is row and a is source for r,a,_ in layers)
                            or source.GetMapper() is not signature[0]
                            or source.GetMapper().GetInput() is not signature[1]
                            or source.GetMTime()!=signature[2]
                            or layer_metadata.get(id(row),{}).get('cut_view_token')!=snapshot.numeric.key.rsplit('|',1)[1]):
                        raise ValueError('The source curtain changed while clipping; no layers were added.')
                    data=rebuild_vtk_picking_mesh(snapshot,outcome,check=job.token.check)
                    mapper=vtkPolyDataMapper();mapper.ShallowCopy(source.GetMapper());mapper.SetInputData(data)
                    actor=vtkActor();actor.ShallowCopy(source);actor.SetMapper(mapper)
                    prop=vtkProperty();prop.DeepCopy(source.GetProperty());actor.SetProperty(prop);actor.SetTexture(source.GetTexture())
                    prepared.append((row,source,spin,actor,horizon,outcome))
                job.token.check()
                with QSignalBlocker(tree):
                    for row,source,spin,actor,horizon,outcome in prepared:
                        was_visible=bool(source.GetVisibility());before.append((row,source,row.checkState(0),was_visible))
                        metadata=dict(layer_metadata[id(row)])
                        metadata.update(data_layer='CLIPPED',display_clipped=True,cut_view_token=None,
                            provenance=metadata['provenance']+f"; picking P{horizon['id']} ({horizon['name']}); snapshot revision {horizon['horizon_revision']}; missing picking intervals unchanged")
                        added.append(actor);renderer.AddActor(actor)
                        new=window._scene_add_layer(row.parent().text(0),row.text(0)+f" — below P{horizon['id']} [snapshot]",actor,metadata)
                        created.append(new);actor.SetScale(*source.GetScale())
                        new.setToolTip(0,metadata['vertical_reference']+'; '+metadata['provenance'])
                        new_spin=tree.itemWidget(new,1)
                        with QSignalBlocker(new_spin):new_spin.setValue(spin.value())
                        actor.GetProperty().SetOpacity(spin.value()/100.)
                        row.setCheckState(0,unchecked);source.SetVisibility(False)
                        new.setCheckState(0,checked if was_visible else unchecked);actor.SetVisibility(was_visible)
                        window._picking_cut_links[id(new)]=row
                    for group in groups.values():
                        states=[group.child(i).checkState(0) for i in range(group.childCount()) if not suppressed_variant(group.child(i))]
                        if states:group.setCheckState(0,checked if all(s==checked for s in states) else
                            unchecked if all(s==unchecked for s in states) else partial)
                sync_profile_labels()
                widget.GetRenderWindow().Render()
                missing=sum(outcome.result.report['missing_pick_intervals'] for outcome in job.result)
                reset_picking_job(job)
                if missing:QMessageBox.information(window,'Hide above by picking',
                    f'{missing} trace intervals without picking remain unchanged. Results are 3D snapshots.')
            except Exception as exc:
                with QSignalBlocker(tree):
                    for group in groups.values():
                        for i in reversed(range(group.childCount())):
                            row=group.child(i)
                            if id(row) not in prior_children.get(id(group),set()):
                                window._picking_cut_links.pop(id(row),None)
                                layers[:]=[record for record in layers if record[0] is not row]
                                layer_metadata.pop(id(row),None);group.removeChild(row)
                    for actor in added:renderer.RemoveActor(actor)
                    for row,actor,state,visible in before:row.setCheckState(0,state);actor.SetVisibility(visible)
                    for group in groups.values():
                        if id(group) in group_states:group.setCheckState(0,group_states[id(group)])
                widget.GetRenderWindow().Render();reset_picking_job(job)
                if not isinstance(exc,Cancelled):QMessageBox.warning(window,'Hide above by picking',str(exc))
        window._request_cut_check(checked_before_commit)

    def start_picking_clip(selection, records):
        import numpy as np
        from .picking_subdivision_vtk_prototype import extract_vtk_picking_snapshot
        if window._terrain_job is not None or window._basemap_job is not None:return
        if window._snapshot_stale or window._picking_cuts_invalid:raise ValueError('Refresh the 3D scene before clipping.')
        by_entry={snap['entry_id']:snap for snap in payload.get('cut_pickings',[])}
        snapshots=[];captured=[]
        for entry,horizon_id in selection.items():
            record=records.get(entry);snap=by_entry.get(entry)
            if record is None or snap is None:raise ValueError('The selected curtain or picking is unavailable.')
            row,actor,spin=record;meta=layer_metadata.get(id(row),{})
            horizon=next((h for h in snap['horizons'] if h['id']==horizon_id),None)
            if horizon is None or meta.get('cut_view_token')!=snap['view_token']:
                raise ValueError('The selected picking no longer matches the curtain.')
            mapper=actor.GetMapper();data=mapper.GetInput() if mapper else None
            values=np.asarray([float('nan') if v is None else v for v in horizon['z']],dtype=float)
            key=entry+'|'+snap['view_token']
            snapshot=extract_vtk_picking_snapshot(data,values,key=key,horizon=str(horizon_id),
                curtain_reference=meta['vertical_reference'],picking_reference=snap['reference'])
            snapshots.append(snapshot);captured.append((row,actor,spin,(mapper,data,actor.GetMTime()),dict(horizon)))
        if not snapshots:raise ValueError('Select at least one picking.')
        job=PickingClipThread(snapshots,captured,window._snapshot_epoch);window._terrain_job=job
        tree.setEnabled(False);exaggeration.setEnabled(False)
        clip_curtain_button.setEnabled(False);surface_button.setEnabled(False)
        load_dem.setEnabled(False);online_dem.setEnabled(False);load_imagery.setEnabled(False)
        esri_imagery.setEnabled(False);units.setEnabled(False);place_vertical.setEnabled(False);place_sidevu.setEnabled(False)
        progress.show();cancel.show();job.finished.connect(lambda:picking_clip_finished(job));job.start()

    def choose_picking_clip(item):
        from .picking_clip_ui import PickingClipDialog,PickingClipEntry,PickingOption
        if window._terrain_job is not None or window._basemap_job is not None or window._picking_check_pending:return
        if window._snapshot_stale or window._picking_cuts_invalid:
            QMessageBox.warning(window,'Hide above by picking','The 3D snapshot is outdated. Refresh it from 2D first.');return
        records=picking_records(item);by_entry={snap['entry_id']:snap for snap in payload.get('cut_pickings',[])}
        entries=[]
        for entry,(row,actor,spin) in records.items():
            snap=by_entry.get(entry);meta=layer_metadata.get(id(row),{})
            choices=tuple(PickingOption(h['id'],h['name'] or f"Horizon {h['id']}") for h in snap['horizons']) if snap and meta.get('cut_view_token')==snap['view_token'] else ()
            entries.append(PickingClipEntry(entry,row.text(0),choices))
        if not entries:return
        dialog=PickingClipDialog(entries,window)
        if dialog.exec()!=QDialog.DialogCode.Accepted:return
        if window._request_cut_check is None:
            QMessageBox.warning(window,'Hide above by picking','The 2D project cannot be verified. The scene was unchanged.');return
        window._picking_check_pending=True
        def checked_before_start(ok):
            window._picking_check_pending=False
            if not ok or window._snapshot_stale or window._picking_cuts_invalid:
                QMessageBox.warning(window,'Hide above by picking','The 2D project changed or could not be verified. Refresh the 3D scene.');return
            try:start_picking_clip(dialog.selection,records)
            except (ValueError,TypeError,KeyError,MemoryError,RuntimeError) as exc:QMessageBox.warning(window,'Hide above by picking',str(exc))
        window._request_cut_check(checked_before_start)
    window._start_picking_clip=start_picking_clip
    class ExportThread(QThread):
        def __init__(self,data,path,metadata,scene_camera=None):
            super().__init__(window)
            from echodzpro.readers.io import CancellationToken
            self.token=CancellationToken();self.data=data;self.path=path;self.metadata=metadata;self.scene_camera=scene_camera;self.error=None
        def run(self):
            try:
                from .section_compare import horizontal_reference
                reference=horizontal_reference(payload)
                if self.scene_camera is not None:
                    from .export_scene import export_scene
                    export_scene(self.data,self.path,horizontal_reference=reference,
                                 camera=self.scene_camera,check=self.token.check)
                else:
                    from .export_vtp import export_vtp
                    export_vtp(self.data,self.path,horizontal_reference=reference,
                               vertical_reference=self.metadata['vertical_reference'],provenance=self.metadata['provenance'],
                               check=self.token.check)
            except Exception as exc:self.error=exc
    def export_finished(job):
        from echodzpro.readers.io import Cancelled
        window._terrain_job=None;progress.hide();cancel.hide();surface_button.setEnabled(True)
        load_dem.setEnabled(True);online_dem.setEnabled(True);units.setEnabled(True)
        load_imagery.setEnabled(window._terrain_data is not None);esri_imagery.setEnabled(window._terrain_data is not None)
        place_vertical.setEnabled(window._terrain_data is not None)
        place_sidevu.setEnabled(window._terrain_data is not None and groups.get('SideVu plan') is not None)
        if window._close_when_ready:window.close()
        elif job.error is None:QMessageBox.information(window,'Export 3D',
            'Scene interchange archive exported. Native coordinates and display transforms are stored separately.'
            if job.scene_camera is not None else 'Native, unplaced layer exported successfully.')
        elif not isinstance(job.error,Cancelled):QMessageBox.warning(window,'Export 3D',str(job.error))
        job.deleteLater()
    def start_export(item,path):
        if window._terrain_job is not None:return
        metadata=layer_metadata.get(id(item))
        visual=next((actor for row,actor,_ in layers if row is item),None)
        if not metadata or visual is None:
            QMessageBox.warning(window,'Export 3D','This layer has no exportable reference metadata.')
            return
        from vtkmodules.vtkCommonDataModel import vtkPolyData
        from vtkmodules.vtkFiltersCore import vtkAppendPolyData, vtkCleanPolyData
        parts=getattr(visual,'parts',(visual,))
        if any(part.GetTexture() is not None for part in parts):
            answer=QMessageBox.question(window,'Export layer without texture?',
                'A VTP file does not include the image texture. Export only the reduced geometry and amplitudes? '
                'Export the complete 3D scene to preserve the texture.',
                QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)
            if answer!=QMessageBox.StandardButton.Yes:return
        inputs=[part.GetMapper().GetInput() for part in parts]
        if (not inputs or any(not isinstance(data,vtkPolyData) for data in inputs) or
                sum(data.GetNumberOfPoints()*128+data.GetNumberOfCells()*128 for data in inputs)>256*1024**2):
            QMessageBox.warning(window,'Export 3D','Layer geometry exceeds the export memory budget.')
            return
        append=vtkAppendPolyData()
        for data in inputs:append.AddInputData(data)
        append.Update()
        compact=vtkCleanPolyData();compact.PointMergingOff()
        compact.ConvertLinesToPointsOff();compact.ConvertPolysToLinesOff();compact.ConvertStripsToPolysOff()
        compact.SetInputConnection(append.GetOutputPort());compact.Update()
        snapshot=vtkPolyData();snapshot.DeepCopy(compact.GetOutput())
        job=ExportThread(snapshot,path,metadata);window._terrain_job=job
        surface_button.setEnabled(False);load_dem.setEnabled(False);online_dem.setEnabled(False)
        load_imagery.setEnabled(False);esri_imagery.setEnabled(False);units.setEnabled(False)
        place_vertical.setEnabled(False);place_sidevu.setEnabled(False);progress.show();cancel.show()
        job.finished.connect(lambda:export_finished(job));job.start()
    def start_scene_export(path):
        if window._terrain_job is not None:return
        from vtkmodules.vtkCommonDataModel import vtkPolyData
        from vtkmodules.vtkFiltersCore import vtkCleanPolyData
        snapshots=[];estimated=0
        def matrix(actor):
            value=actor.GetMatrix()
            return [[float(value.GetElement(i,j)) for j in range(4)] for i in range(4)]
        overlay_visible=(window._recorded_basemap_overlay and all(any(
            actor.GetVisibility() for row,actor,_ in layers if row.parent() is groups.get(name))
            for name in ('Basemap','Recorded bottom (relative)')))
        for item,visual,opacity in layers:
            metadata=layer_metadata.get(id(item),{})
            if not metadata.get('vertical_reference') or not metadata.get('provenance'):
                QMessageBox.warning(window,'Export 3D','A layer lacks reference metadata.');return
            parts=getattr(visual,'parts',(visual,))
            parent=getattr(visual,'assembly',None)
            for index,part in enumerate(parts):
                mapper=part.GetMapper();data=mapper.GetInput() if mapper else None
                if not isinstance(data,vtkPolyData):
                    QMessageBox.warning(window,'Export 3D','A layer cannot be exported as VTK PolyData.');return
                estimated+=data.GetNumberOfPoints()*128+data.GetNumberOfCells()*128
                if estimated>256*1024**2:
                    QMessageBox.warning(window,'Export 3D','Scene geometry exceeds the export memory budget.');return
                clean=vtkCleanPolyData();clean.PointMergingOff();clean.ConvertLinesToPointsOff()
                clean.ConvertPolysToLinesOff();clean.ConvertStripsToPolysOff();clean.SetInputData(data);clean.Update()
                snapshot=vtkPolyData();snapshot.DeepCopy(clean.GetOutput())
                lut=mapper.GetLookupTable()
                colors=([list(lut.GetTableValue(i)) for i in range(lut.GetNumberOfTableValues())]
                        if lut is not None and hasattr(lut,'GetNumberOfTableValues') else [])
                prop=part.GetProperty()
                try:
                    from .texture_payload import extract_actor_texture
                    texture=extract_actor_texture(part)
                except (ValueError,TypeError,MemoryError,RuntimeError) as exc:
                    QMessageBox.warning(window,'Export 3D','Cannot preserve scene texture: '+str(exc));return
                if texture is not None:
                    estimated+=len(texture['rgba'])
                    if estimated>256*1024**2:
                        QMessageBox.warning(window,'Export 3D','Scene textures exceed the export memory budget.');return
                provenance=metadata['provenance']
                if overlay_visible and item.parent() in (groups.get('Basemap'),groups.get('Recorded bottom (relative)')) and visual.GetVisibility():
                    provenance+='; user-confirmed arbitrary transducer-relative satellite overlay; not terrain, water level or absolute datum'
                snapshots.append({'data':snapshot,'texture':texture,'name':item.text(0),'group':item.parent().text(0),
                    'part':index,'vertical_reference':metadata['vertical_reference'],
                    'provenance':provenance,'attribution':metadata.get('attribution',''),'visible':bool(visual.GetVisibility()),
                    'opacity':float(prop.GetOpacity()),'color':list(prop.GetColor()),
                    'point_size':float(prop.GetPointSize()),'line_width':float(prop.GetLineWidth()),
                    'visual_matrix':matrix(part),'parent_visual_matrix':matrix(parent) if parent is not None else None,
                    'scalar_visibility':bool(mapper.GetScalarVisibility()),'scalar_range':list(mapper.GetScalarRange()),
                    'color_mode':int(mapper.GetColorMode()),'scalar_mode':int(mapper.GetScalarMode()),
                    'scalar_array':mapper.GetArrayName(),
                    'use_lookup_table_range':bool(mapper.GetUseLookupTableScalarRange()),
                    'lookup_table_range':list(lut.GetRange()) if lut is not None else None,'lookup_table':colors,
                    'annotation_label':metadata.get('annotation_label')})
        tool=getattr(window,'_measurement_tool',None)
        if tool is not None and tool.measurements():
            from .measurement_archive import measurement_layers
            try:
                for index,(result,origin) in enumerate(tool.measurements(),1):
                    snapshots.extend(measurement_layers(result,window._vertical_exaggeration,origin,index=index))
            except (ValueError,TypeError,AttributeError) as exc:
                QMessageBox.warning(window,'Export 3D','Measurement could not be exported: '+str(exc));return
        cam=renderer.GetActiveCamera()
        camera={'position':list(cam.GetPosition()),'focal_point':list(cam.GetFocalPoint()),
                'view_up':list(cam.GetViewUp()),'parallel_projection':bool(cam.GetParallelProjection()),
                'parallel_scale':float(cam.GetParallelScale()),'view_angle':float(cam.GetViewAngle()),
                'background':list(renderer.GetBackground()),'vertical_exaggeration':window._vertical_exaggeration}
        job=ExportThread(snapshots,path,None,camera);window._terrain_job=job
        surface_button.setEnabled(False);load_dem.setEnabled(False);online_dem.setEnabled(False)
        load_imagery.setEnabled(False);esri_imagery.setEnabled(False);units.setEnabled(False)
        place_vertical.setEnabled(False);place_sidevu.setEnabled(False);progress.show();cancel.show()
        job.finished.connect(lambda:export_finished(job));job.start()
    def choose_scene_export():
        import re
        active=next((item['name'] for item in payload.get('tracks',[]) if item.get('active')), 'EchoDZPRO')
        name=re.sub(r'[\\/:*?"<>|]+','_',active).strip()[:100] or 'EchoDZPRO'
        path,_=QFileDialog.getSaveFileName(window,'Export 3D scene interchange',name+'_scene_3D.zip','Scene archive (*.zip)')
        if path:
            if not path.lower().endswith('.zip'):path+='.zip'
            start_scene_export(path)
    def capture_caption():
        caption=notice.text()+' '+(water_notice.text() if water_notice.isVisible() else '')+' '+(stale_notice.text() if stale_notice.isVisible() else '')+f' Vertical exaggeration: {window._vertical_exaggeration:g}×.'
        credits=list(dict.fromkeys(layer_metadata.get(id(item),{}).get('attribution','')
            for item,actor,_ in layers if actor.GetVisibility() and layer_metadata.get(id(item),{}).get('attribution')))
        for credit in credits:
            if credit not in caption:caption+=' '+credit
        return caption
    def choose_image_export():
        import re
        active=next((item['name'] for item in payload.get('tracks',[]) if item.get('active')), 'EchoDZPRO')
        name=re.sub(r'[\\/:*?"<>|]+','_',active).strip()[:100] or 'EchoDZPRO'
        path,_=QFileDialog.getSaveFileName(window,'Save 3D image',name+'_3D.png','PNG image (*.png)')
        if not path:return
        if not path.lower().endswith('.png'):path+='.png'
        try:
            from .capture import save_viewport_png
            w,h,scale=save_viewport_png(widget.GetRenderWindow(),path,capture_caption())
            QMessageBox.information(window,'Save 3D image',f'Saved {w} × {h} viewport pixels ({scale}× render scale).')
        except (ValueError,RuntimeError,OSError,MemoryError) as exc:
            QMessageBox.warning(window,'Save 3D image',str(exc))
    export_menu=QMenu(scene_export_button)
    export_menu.addAction('Scene archive…',choose_scene_export)
    export_menu.addAction('Image PNG…',choose_image_export)
    scene_export_button.setMenu(export_menu)
    window._archive_windows=[]
    class ImportThread(QThread):
        def __init__(self,path):
            super().__init__(window)
            from echodzpro.readers.io import CancellationToken
            self.path=path;self.token=CancellationToken();self.result=None;self.error=None
        def run(self):
            try:
                from .import_scene import load_scene
                self.result=load_scene(self.path,check=self.token.check)
            except Exception as exc:self.error=exc
    def import_finished(job):
        from echodzpro.readers.io import Cancelled
        window._terrain_job=None;progress.hide();cancel.hide();surface_button.setEnabled(True)
        load_dem.setEnabled(True);online_dem.setEnabled(True);units.setEnabled(True)
        load_imagery.setEnabled(window._terrain_data is not None);esri_imagery.setEnabled(window._terrain_data is not None)
        place_vertical.setEnabled(window._terrain_data is not None)
        place_sidevu.setEnabled(window._terrain_data is not None and groups.get('SideVu plan') is not None)
        if window._close_when_ready:window.close()
        elif job.error is not None:
            if not isinstance(job.error,Cancelled):QMessageBox.warning(window,'Open 3D scene',str(job.error))
        else:
            try:
                from .archive_viewer import create_archive_window
                viewer=create_archive_window(*job.result,parent=window)
                viewer._retain_on_close=True;viewer._archive_path=str(Path(job.path).resolve())
                viewer.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
                window._archive_windows.append(viewer)
                viewer.destroyed.connect(lambda obj=None,v=viewer:window._archive_windows.remove(v) if v in window._archive_windows else None)
                viewer.showMaximized();viewer._vtk_widget.Initialize();viewer._vtk_widget.GetRenderWindow().Render()
            except (ValueError,TypeError,RuntimeError,MemoryError) as exc:
                QMessageBox.warning(window,'Open 3D scene',str(exc))
        job.deleteLater()
    def start_scene_import(path):
        if window._terrain_job is not None:return
        resolved=str(Path(path).resolve())
        for viewer in window._archive_windows:
            if getattr(viewer,'_archive_path',None)==resolved:
                viewer.showMaximized();viewer.raise_();viewer.activateWindow();return
        job=ImportThread(path);window._terrain_job=job
        surface_button.setEnabled(False);load_dem.setEnabled(False);online_dem.setEnabled(False)
        load_imagery.setEnabled(False);esri_imagery.setEnabled(False);units.setEnabled(False)
        place_vertical.setEnabled(False);place_sidevu.setEnabled(False);progress.show();cancel.show()
        job.finished.connect(lambda:import_finished(job));job.start()
    def choose_scene_import():
        path,_=QFileDialog.getOpenFileName(window,'Open 3D scene snapshot','','Scene archive (*.zip)')
        if path:start_scene_import(path)
    scene_import_button.clicked.connect(choose_scene_import)
    def make_layer_menu(item):
        from .layer_tree_ui import layer_context_menu
        def set_opacity(records,value):
            for row,actor,spin in records:
                with QSignalBlocker(spin):spin.setValue(value)
                actor.GetProperty().SetOpacity(value/100.)
                if id(row) in waypoint_text:waypoint_text[id(row)].GetTextProperty().SetOpacity(value/100.)
            sync_profile_labels()
            widget.GetRenderWindow().Render()
        def export_layer():
            import re
            name=re.sub(r'[\\/:*?"<>|]+','_',item.text(0)).strip()[:100] or 'layer'
            path,_=QFileDialog.getSaveFileName(window,'Export native 3D layer',name+'_3D.vtp','VTK PolyData (*.vtp)')
            if path:
                if not path.lower().endswith('.vtp'):path+='.vtp'
                start_export(item,path)
        clip=choose_curtain_clip if layer_metadata.get(id(item),{}).get('kind')=='curtain' else None
        is_layer=any(row is item for row,_,_ in layers)
        def face_on():
            from .camera_controls import view_curtain_face_on
            actor=next(actor for row,actor,_ in layers if row is item)
            if not view_curtain_face_on(renderer,widget.GetRenderWindow(),actor):
                QMessageBox.information(window,'View curtain','The track direction cannot be determined from this curtain.')
        def show_processing(row):
            metadata=layer_metadata.get(id(row),{})
            details=metadata.get('processing_details',[])
            text=('Original amplitudes; no processing filters.' if metadata.get('data_layer')=='ORIGINAL' else
                  '\n'.join(details) if details else 'Processing details are unavailable for this snapshot.')
            if metadata.get('display_clipped'):text+='\n\nThis is a clipped 3D snapshot.'
            QMessageBox.information(window,'Processing details',text)
        cut_records=picking_records(item)
        cut_entries={snap['entry_id'] for snap in payload.get('cut_pickings',[]) if snap['horizons']}
        can_pick_clip=bool(cut_entries.intersection(cut_records)) and not window._picking_cuts_invalid
        metadata=layer_metadata.get(id(item),{})
        entry_id=metadata.get('entry_id')
        source_track=next((track for track in payload['tracks'] if track.get('entry_id')==entry_id),None) if entry_id else None
        def show_profile_information(row):
            from .profile_information import profile_information
            info=profile_information(row.text(0),layer_metadata.get(id(row),{}),source_track,
                                     local_crs=payload.get('local_crs'))
            QMessageBox.information(window,'Profile information',info)
        def change_local_profile_name(row):
            # A scene alias never renames the acquisition or the 2D project.
            current=layer_metadata.get(id(row),{}).get('local_profile_name',source_track['name'])
            name,accepted=QInputDialog.getText(window,'Change local name','Name in this 3D scene:',text=current)
            name=name.strip()
            if not accepted or not name:return
            if len(name)>200 or any(ord(ch)<32 for ch in name):
                QMessageBox.warning(window,'Change local name','Use a name of at most 200 printable characters.');return
            with QSignalBlocker(tree):
                for target,_,_ in layers:
                    meta=layer_metadata.get(id(target),{})
                    if meta.get('entry_id')!=entry_id:continue
                    old_base=meta.get('local_profile_name',source_track['name'])
                    label=target.text(0)
                    target.setText(0,label.replace(old_base,name,1) if old_base in label else name)
                    meta['local_profile_name']=name
            if entry_id in profile_label_actors:
                profile_labels.set_name(entry_id,name)
                sync_profile_labels()
                widget.GetRenderWindow().Render()
        label_targets=tuple(dict.fromkeys(
            layer_metadata.get(id(row),{}).get('entry_id') for row,_,_ in layers
            if (row is item or row.parent() is item) and
               layer_metadata.get(id(row),{}).get('entry_id') in profile_label_actors))
        def toggle_profile_names(_item,visible):
            for key in label_targets:
                profile_name_enabled[key]=visible
                profile_labels.set_visible(key,visible)
            sync_profile_labels()
            widget.GetRenderWindow().Render()
        track_targets=()
        if window._track_visibility is not None:
            track_targets=tuple(dict.fromkeys(key for row,_,_ in layers
                if row is item or row.parent() is item
                for key in [window._track_visibility.resolve_layer(layer_metadata.get(id(row),{}))]
                if key in navigation_records))
        def toggle_track(_item,visible):request_navigation(track_targets,visible)
        menu=layer_context_menu(tree,item,layers,focus_selection,clip=clip,
                                export=export_layer if is_layer else None,opacity=set_opacity,
                                face_on=face_on if clip is not None else None,
                                processing_details=show_processing if clip is not None else None,
                                hide_above_picking=choose_picking_clip if can_pick_clip else None,
                                restore_full_curtain=restore_picking_clip if id(item) in window._picking_cut_links else None,
                                profile_information=show_profile_information if source_track is not None else None,
                                change_local_name=change_local_profile_name if source_track is not None else None,
                                toggle_track=toggle_track if track_targets else None,
                                track_visible=any(window._track_visibility.state(key).requested for key in track_targets) if track_targets else None,
                                toggle_names=toggle_profile_names if label_targets else None,
                                names_visible=any(profile_name_enabled[key] for key in label_targets) if label_targets else None,
                                fit_scene=reset_camera)
        if menu is not None and (item is groups.get('Terrain') or item.parent() is groups.get('Terrain')):
            menu.addSeparator()
            imagery_action=menu.addAction('Satellite imagery')
            elevation_action=menu.addAction('Elevation colours')
            wire_action=menu.addAction('Triangle mesh')
            imagery_action.triggered.connect(lambda:start_terrain(None,imagery=True,satellite=True,style='satellite',show_progress=True))
            elevation_action.triggered.connect(lambda:start_terrain(None,imagery=True,style='elevation'))
            def show_wireframe():
                for row,visual,_ in layers:
                    if row.parent() is groups.get('Terrain'):
                        for part in visual.parts:part.GetProperty().SetRepresentationToWireframe()
                window._terrain_style='wireframe';widget.GetRenderWindow().Render()
            wire_action.triggered.connect(show_wireframe)
        variant=metadata.get('data_layer')
        if menu is not None and variant in ('ORIGINAL','PROCESSED'):
            other=next((record for record in layers if record[0] is not item and
                        layer_metadata.get(id(record[0]),{}).get('entry_id')==metadata.get('entry_id') and
                        layer_metadata.get(id(record[0]),{}).get('data_layer')==
                        ('ORIGINAL' if variant=='PROCESSED' else 'PROCESSED')),None)
            if other is not None:
                action=menu.addAction('Show original data' if variant=='PROCESSED' else 'Show processed data')
                action.setObjectName('switchDataVariant3D')
                def switch_variant():
                    current=next(record for record in layers if record[0] is item)
                    target,target_actor,_=other;was_visible=bool(current[1].GetVisibility())
                    with QSignalBlocker(tree):
                        item.setCheckState(0,unchecked);current[1].SetVisibility(False)
                        set_suppressed_variant(item,True);set_suppressed_variant(target,False)
                        target.setCheckState(0,checked if was_visible else unchecked)
                        target_actor.SetVisibility(was_visible)
                        tree.clearSelection();target.setSelected(True)
                    change_visibility(target,0)
                action.triggered.connect(switch_variant)
        if menu is not None and layer_metadata.get(id(item),{}).get('kind')=='interpolated_surface':
            action=menu.addAction('Export interpolated surface as GeoTIFF…')
            action.setObjectName('exportSurfaceGrid3D')
            action.triggered.connect(lambda:choose_surface_grid(item))
        return menu

    class SurfaceGridThread(QThread):
        def __init__(self,vertices,faces,path,resolution,reference,provenance):
            super().__init__(window)
            from echodzpro.readers.io import CancellationToken
            self.token=CancellationToken();self.vertices=vertices;self.faces=faces
            self.path=path;self.resolution=resolution;self.reference=reference
            self.provenance=provenance;self.error=None;self.result=None
        def run(self):
            try:
                from .surface_grid import export_grid
                self.result=export_grid(self.vertices,self.faces,self.path,resolution=self.resolution,
                    crs=payload.get('local_crs'),vertical_reference=self.reference,
                    provenance=self.provenance,check=self.token.check)
            except Exception as exc:self.error=exc

    def choose_surface_grid(item):
        import numpy as np
        if window._terrain_job is not None:return
        if payload.get('origin_lon') is None or not payload.get('local_crs'):
            QMessageBox.warning(window,'Export surface','A known horizontal coordinate reference is required.');return
        visual=next((actor for row,actor,_ in layers if row is item),None)
        if visual is None:return
        try:
            from .section_snapshot import surface_mesh
            vertices,faces=surface_mesh(visual,window._vertical_exaggeration)
            part=getattr(visual,'parts',(visual,))[0]
            reference=frame_for(part)
            if reference is None:raise ValueError('Surface has no explicit vertical reference.')
            metadata=layer_metadata.get(id(item),{})
            vertical=reference['vertical_reference']+'; surface: '+metadata.get('vertical_reference','unspecified')
            provenance=metadata.get('provenance','Interpolated surface')+'; '+reference['provenance']
        except (ValueError,RuntimeError,MemoryError) as exc:
            QMessageBox.warning(window,'Export surface',str(exc));return
        span=max(float(np.ptp(vertices[:,0])),float(np.ptp(vertices[:,1])))
        resolution,accepted=QInputDialog.getDouble(window,'Export surface','Grid resolution (m per pixel):',
                                                  max(0.01,span/500),0.000001,1000000,6)
        if not accepted:return
        import re
        name=re.sub(r'[\\/:*?"<>|]+','_',item.text(0)).strip()[:100] or 'surface'
        path,_=QFileDialog.getSaveFileName(window,'Export interpolated surface',name+'_surface.tif','GeoTIFF (*.tif)')
        if not path:return
        if not path.lower().endswith(('.tif','.tiff')):path+='.tif'
        job=SurfaceGridThread(vertices,faces,path,resolution,vertical,provenance);window._terrain_job=job
        surface_button.setEnabled(False);load_dem.setEnabled(False);online_dem.setEnabled(False)
        load_imagery.setEnabled(False);esri_imagery.setEnabled(False);units.setEnabled(False)
        place_vertical.setEnabled(False);place_sidevu.setEnabled(False);progress.show();cancel.show()
        def finished():
            from echodzpro.readers.io import Cancelled
            window._terrain_job=None;progress.hide();cancel.hide();surface_button.setEnabled(True)
            load_dem.setEnabled(True);online_dem.setEnabled(True);units.setEnabled(True)
            load_imagery.setEnabled(window._terrain_data is not None);esri_imagery.setEnabled(window._terrain_data is not None)
            place_vertical.setEnabled(window._terrain_data is not None)
            place_sidevu.setEnabled(window._terrain_data is not None and groups.get('SideVu plan') is not None)
            if window._close_when_ready:window.close()
            elif job.error is None:
                QMessageBox.information(window,'Export surface',
                    f"Exported {job.result['valid_pixels']} sampled pixels; {job.result['conflicting_pixels']} conflicting pixels are NoData. "
                    'Sampling uses pixel centres; gaps smaller than a pixel may not appear. Values are interpolated.')
            elif not isinstance(job.error,Cancelled):QMessageBox.warning(window,'Export surface',str(job.error))
            job.deleteLater()
        job.finished.connect(finished);job.start()
    def layer_menu(position):
        item=tree.itemAt(position)
        if item is None:return
        menu=make_layer_menu(item)
        if menu is not None:menu.exec(tree.viewport().mapToGlobal(position));menu.deleteLater()
    window._make_layer_menu=make_layer_menu
    tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
    tree.customContextMenuRequested.connect(layer_menu)
    def choose_terrain():
        path,_=QFileDialog.getOpenFileName(window,"Open local elevation model","","GeoTIFF (*.tif *.tiff)")
        if path:
            start_terrain(path,units.currentData())
    load_dem.clicked.connect(choose_terrain)
    def choose_online_terrain():
        if payload.get("origin_lon") is None:
            QMessageBox.warning(window,"Copernicus DEM","A geographic reference is required.")
            return
        from .copernicus_ui import CopernicusOptionsDialog
        dialog=CopernicusOptionsDialog(window)
        try:
            if dialog.exec()==QDialog.DialogCode.Accepted:
                start_terrain(None,online=True,options=dialog.settings)
        finally:dialog.deleteLater()
    online_dem.clicked.connect(choose_online_terrain)
    def choose_imagery():
        path,_=QFileDialog.getOpenFileName(window,"Open local RGB imagery","","GeoTIFF (*.tif *.tiff)")
        if path:
            start_terrain(path,imagery=True)
    load_imagery.clicked.connect(choose_imagery)
    esri_imagery.clicked.connect(lambda:start_terrain(None,imagery=True,satellite=True))
    def apply_water_level(level):
        from types import SimpleNamespace
        from .water_level import WaterLevel,water_level,water_plane
        from .terrain_render import build_terrain_actors
        if window._terrain_job is not None:raise ValueError('Wait for the current 3D operation to finish.')
        if not isinstance(level,WaterLevel):raise ValueError('A documented water-level reference is required.')
        level=water_level(level.elevation_m,level.datum,level.provenance,terrain_datum=level.terrain_datum)
        if level.terrain_datum is not None:
            if window._terrain_data is None:raise ValueError('A loaded DEM is required for this reference.')
            known='EGM2008' if 'EGM2008' in window._terrain_data.vertical_reference else None
            references=[known,window._aligned_terrain_datum,
                window._vertical_placement.reference if window._vertical_placement is not None else None,
                window._sidevu_placement.reference if window._sidevu_placement is not None else None]
            references.extend(layer_metadata.get(id(row),{}).get('datum') for row,_,_ in layers
                              if row.parent() is groups.get('Placed RSD bottom'))
            if any(ref is not None and ref.casefold()!=level.datum.casefold() for ref in references):
                raise ValueError('The water datum conflicts with an existing DEM or placement reference.')
        vertices,faces=water_plane([track['points'] for track in payload['tracks']],level)
        actors=build_terrain_actors(SimpleNamespace(vertices=vertices,faces=faces),neutral_color=(.12,.48,.9))
        actor=actors.neutral;actor.PickableOff()
        old=groups.pop('Water level',None)
        if old is not None:
            for record in list(layers):
                if record[0].parent() is old:
                    renderer.RemoveViewProp(record[1]);layer_metadata.pop(id(record[0]),None);layers.remove(record)
            tree.takeTopLevelItem(tree.indexOfTopLevelItem(old))
        window._water_level=level;window._water_terrain=window._terrain_data if level.terrain_datum is not None else None
        provenance=f'User-documented water level {level.elevation_m:g} m; {level.provenance}; horizontal reference only, not a shoreline'
        renderer.AddActor(actor)
        row=add_layer('Water level',f'Water reference — {level.elevation_m:g} m',actor,
            {'vertical_reference':'Water vertical datum: '+level.datum,'provenance':provenance})
        row.setToolTip(0,provenance+'; datum: '+level.datum)
        layers[-1][2].setValue(35)
        water_notice.setText(f'Water reference: {level.elevation_m:g} m ({level.datum}); {level.provenance}. Horizontal plane, not a shoreline.')
        change_visibility(row,0);renderer.ResetCameraClippingRange();widget.GetRenderWindow().Render()
    def choose_water_level():
        from .water_level_ui import WaterLevelDialog
        if window._terrain_job is not None:
            QMessageBox.information(window,'Water level','Wait for the current 3D operation to finish.');return
        datum=('EGM2008' if window._terrain_data is not None and 'EGM2008' in window._terrain_data.vertical_reference else '')
        dialog=WaterLevelDialog(window,has_terrain=window._terrain_data is not None,terrain_datum=datum)
        if dialog.exec()==QDialog.DialogCode.Accepted:
            try:apply_water_level(dialog.level)
            except (ValueError,TypeError,MemoryError,RuntimeError) as exc:QMessageBox.warning(window,'Water level',str(exc))
    water_button.clicked.connect(choose_water_level)
    def apply_vertical_placement(placement):
        water_datum=(window._water_level.terrain_datum if window._water_level is not None
                     and window._water_terrain is window._terrain_data else None)
        if any(value is not None and value.casefold()!=placement.reference.casefold()
               for value in (window._aligned_terrain_datum,water_datum)):
            raise ValueError('The placement datum conflicts with an existing DEM reference.')
        if hasattr(window,'_measurement_tool'):window._measurement_tool.clear()
        window._visual_overlay_height=None
        window._vertical_placement=placement
        if window._terrain_data is not None:
            window._track_terrain_binding=(window._terrain_data,placement.reference)
        height=float(placement.points[0,2])
        with QSignalBlocker(tree):
            for item,actor,_ in layers:
                if item.parent() in (groups.get("Navigation"),groups.get("Waypoints"),groups.get("Seismic curtains"),groups.get("Radar curtains"),groups.get("Horizons")):
                    actor.SetPosition(0,0,height*window._vertical_exaggeration)
                    item.setCheckState(0,checked if window._relative_visibility.get(id(item),
                        item.checkState(0)==checked) else unchecked)
                elif item.parent() is groups.get("Terrain"):
                    item.setCheckState(0,checked)
                elif item.parent() in (groups.get("Radar instrument-relative"),groups.get("Airborne instrument-relative"),groups.get("Airborne terrain-aligned"),groups.get("SideVu plan"),groups.get("SideVu markers"),groups.get("Sonar acoustic range"),groups.get('Placed RSD bottom')):
                    item.setCheckState(0,unchecked)
            if "Terrain" in groups:
                groups["Terrain"].setCheckState(0,checked)
        change_visibility(groups["Terrain"],0)
        reset_camera()
    def choose_vertical_placement():
        if window._terrain_data is None:
            return
        from .vertical_ui import VerticalPlacementDialog
        datum="EGM2008" if "EGM2008" in window._terrain_data.vertical_reference else ""
        if not datum and window._sidevu_placement is not None:
            datum=window._sidevu_placement.reference
        dialog=VerticalPlacementDialog(window,terrain_datum=datum)
        if datum:
            dialog.terrain_datum.setReadOnly(True)
        if dialog.exec()==QDialog.DialogCode.Accepted:
            try:apply_vertical_placement(dialog.placement)
            except ValueError as exc:QMessageBox.warning(window,'Vertical reference',str(exc))
    place_vertical.clicked.connect(choose_vertical_placement)
    def apply_sidevu_placement(placement):
        if hasattr(window,'_measurement_tool'):window._measurement_tool.clear()
        if window._terrain_data is None or groups.get('SideVu plan') is None:
            raise ValueError('Terrain and SideVu are required.')
        reference=window._terrain_data.vertical_reference
        expected=('EGM2008' if 'EGM2008' in reference else
                  window._vertical_placement.reference if window._vertical_placement is not None else None)
        if expected is not None and placement.reference.casefold()!=expected.casefold():
            raise ValueError('SideVu and terrain vertical datums do not match.')
        water_datum=(window._water_level.terrain_datum if window._water_level is not None
                     and window._water_terrain is window._terrain_data else None)
        if any(value is not None and value.casefold()!=placement.reference.casefold()
               for value in (window._aligned_terrain_datum,water_datum)):
            raise ValueError('The SideVu datum conflicts with an existing DEM reference.')
        window._sidevu_placement=placement
        height=float(placement.points[0,2])
        group=groups['SideVu plan']
        with QSignalBlocker(tree):
            for item,actor,_ in layers:
                if item.parent() in (group,groups.get('SideVu markers')):
                    actor.SetPosition(0,0,height*window._vertical_exaggeration)
                    item.setCheckState(0,checked if window._sidevu_visibility.get(id(item),True) else unchecked)
                elif item.parent() is groups.get('Terrain'):
                    item.setCheckState(0,checked)
            groups['Terrain'].setCheckState(0,checked)
        selected=next((item for item,_,_ in layers if item.parent() is group and item.checkState(0)==checked),None)
        if selected is not None:
            change_visibility(selected,0)
        else:
            reconcile_navigation()
        reset_camera()
    def choose_sidevu_placement():
        if window._terrain_data is None:return
        from .vertical_ui import VerticalPlacementDialog
        datum=("EGM2008" if "EGM2008" in window._terrain_data.vertical_reference else
               window._vertical_placement.reference if window._vertical_placement is not None else "")
        dialog=VerticalPlacementDialog(window,terrain_datum=datum,subject='sidevu')
        if datum:dialog.terrain_datum.setReadOnly(True)
        if dialog.exec()==QDialog.DialogCode.Accepted:
            try:apply_sidevu_placement(dialog.placement)
            except ValueError as exc:QMessageBox.warning(window,'SideVu reference',str(exc))
    place_sidevu.clicked.connect(choose_sidevu_placement)
    def choose_recorded_bottom_placement():
        import numpy as np
        from .recorded_bottom import RecordedBottomLine
        from .recorded_bottom_placement_ui import RecordedBottomPlacementDialog
        if window._terrain_job is not None or window._terrain_data is None:
            QMessageBox.information(window,'Place RSD bottom','Load terrain and wait for the current operation to finish.');return
        selected=[horizon_rows[id(item)] for item in tree.selectedItems()
                  if id(item) in horizon_rows and horizon_rows[id(item)].get('modality')=='Recorded bottom']
        if len(selected)!=1:
            QMessageBox.information(window,'Place RSD bottom','Select exactly one recorded-bottom line in Scene Layers.');return
        source=selected[0]
        line=RecordedBottomLine(np.asarray(source['vertices'],dtype=float),
            tuple(tuple(segment) for segment in source['segments']),np.asarray(source['positions'],dtype=int),
            source['vertical_reference'],source['provenance'])
        existing=[layer_metadata.get(id(item),{}).get('datum') for item,_,_ in layers
                  if item.parent() is groups.get('Placed RSD bottom')]
        water_datum=(window._water_level.datum if window._water_level is not None and
                     window._water_terrain is window._terrain_data and window._water_level.terrain_datum is not None else '')
        known='EGM2008' if 'EGM2008' in window._terrain_data.vertical_reference else (existing[0] if existing else water_datum)
        dialog=RecordedBottomPlacementDialog(line,source['profile_name'],terrain_datum=known,parent=window)
        if dialog.exec()!=QDialog.DialogCode.Accepted:return
        result=dialog.placed;datum=dialog.terrain_datum.text().strip()
        if (existing and any(datum.casefold()!=str(value).casefold() for value in existing)) or (water_datum and datum.casefold()!=water_datum.casefold()):
            QMessageBox.warning(window,'Place RSD bottom','The datum differs from another placed recording.');return
        data={**source,'vertices':result.vertices.tolist(),'segments':[list(segment) for segment in result.segments],
              'vertical_reference':result.vertical_reference}
        try:
            actor=build_horizon_actor(data)
        except (ValueError,TypeError,MemoryError) as exc:
            QMessageBox.warning(window,'Place RSD bottom',str(exc));return
        group=groups.get('Placed RSD bottom')
        if group is not None:
            replacing=any(record[0].parent() is group and
                          layer_metadata.get(id(record[0]),{}).get('entry_id')==source['entry_id'] for record in layers)
            for record in list(layers):
                if record[0].parent() is group and layer_metadata.get(id(record[0]),{}).get('entry_id')==source['entry_id']:
                    renderer.RemoveViewProp(record[1]);layer_metadata.pop(id(record[0]),None);horizon_rows.pop(id(record[0]),None);layers.remove(record)
                    group.removeChild(record[0])
                elif (replacing and record[0].parent() is group and
                      layer_metadata.get(id(record[0]),{}).get('kind')=='interpolated_surface' and
                      (not layer_metadata.get(id(record[0]),{}).get('source_ids') or
                       None in layer_metadata[id(record[0])]['source_ids'] or
                       source['entry_id'] in layer_metadata[id(record[0])]['source_ids'])):
                    renderer.RemoveViewProp(record[1]);layer_metadata.pop(id(record[0]),None);layers.remove(record)
                    group.removeChild(record[0])
        renderer.AddActor(actor)
        row=add_layer('Placed RSD bottom',source['profile_name']+' — placed recorded bottom',actor,
            {'entry_id':source['entry_id'],'vertical_reference':result.vertical_reference,
             'provenance':result.provenance,'datum':datum,'kind':'placed_recorded_bottom'})
        horizon_rows[id(row)]={**data,'modality':'Placed recorded bottom','display_label':'Placed recorded bottom',
                               'vertical_reference':'User-declared '+datum.casefold()+' datum',
                               'provenance':result.provenance,'datum':datum}
        with QSignalBlocker(tree):row.setToolTip(0,result.provenance)
        change_visibility(row,0);reset_camera()
    place_bottom.clicked.connect(choose_recorded_bottom_placement)
    cancel.clicked.connect(lambda:window._terrain_job.token.cancel() if window._terrain_job else None)
    from vtkmodules.vtkInteractionStyle import vtkInteractorStyleUser
    from .measurement_tool import MeasurementTool
    measurement_status=QLabel('')
    measurement_status.setWordWrap(True)
    layout.addWidget(measurement_status)
    def focus_selection():
        from .camera_controls import focus_selected_layers
        count=focus_selected_layers(tree,layers,renderer,widget.GetRenderWindow())
        measurement_status.setText(f'Focused on {count} visible layer(s).' if count else 'Select at least one visible layer or group to focus.')
    focus_button.clicked.connect(focus_selection)
    def frame_for(actor):
        terrain_group=groups.get('Terrain')
        if (window._visual_overlay_height is not None and terrain_group is not None and
                any(obj.GetVisibility() for row,obj,_ in layers if row.parent() is terrain_group)):
            # The shared height is illustrative; do not expose a metric frame
            # that could be mistaken for a datum or measured cross-distance.
            return None
        for item,visual,_ in layers:
            parts=getattr(visual,'parts',(visual,))
            if not any(part is actor or part==actor for part in parts):
                continue
            clipped_metadata=layer_metadata.get(id(item),{})
            group=item.parent().text(0)
            if group=='Basemap':return None
            terrain_visible=groups.get('Terrain') is not None and any(
                obj.GetVisibility() for row,obj,_ in layers if row.parent() is groups['Terrain'])
            side_visible=groups.get('SideVu plan') is not None and any(
                obj.GetVisibility() for row,obj,_ in layers if row.parent() is groups['SideVu plan'])
            placement=(window._sidevu_placement if side_visible else window._vertical_placement)
            placed=[layer_metadata.get(id(row),{}) for row,obj,_ in layers
                    if row.parent() is groups.get('Placed RSD bottom') and obj.GetVisibility()]
            datums={str(meta.get('datum','')).strip().casefold() for meta in placed}
            if terrain_visible and placed and len(datums)==1 and '' not in datums and group in ('Terrain','Placed RSD bottom'):
                frame='terrain-placed-rsd';reference='User-declared shared terrain and recorded-bottom datum: '+next(iter(datums))
                meta=layer_metadata.get(id(item),{})
                provenance=meta.get('provenance','Terrain or recorded bottom; independently verify datum and source')
            elif terrain_visible and placement is not None and group in ('Terrain','Navigation','Waypoints','Seismic curtains','Radar curtains','Horizons','SideVu plan','SideVu markers'):
                frame='terrain-common'; reference=placement.reference
                provenance='User-declared uniform display plane and modelled terrain; '+placement.provenance
            elif group=='Terrain':
                frame='terrain'; reference='Terrain metric reference: '+window._terrain_data.vertical_reference
                provenance='Terrain model; datum and acquisition limitations apply'
            elif group in ('Navigation','Waypoints','Seismic curtains','Horizons'):
                frame='relative-scene'; reference='Relative zero-time plane, not an absolute vertical datum'
                provenance='Relative navigation and estimated constant-velocity seismic geometry'
            elif group in ('SideVu plan','SideVu markers'):
                meta=layer_metadata.get(id(item),{})
                # Planes from independent recordings have no shared vertical
                # reference, even though their screen Z values both equal zero.
                frame='sidevu-relative-'+str(meta.get('recording_id') or meta.get('entry_id') or id(item))
                reference='Relative SideVu flat display plane'
                provenance='Approximate recorded-bottom projection, not measured bathymetry'
            elif group=='Airborne terrain-aligned':
                meta=layer_metadata.get(id(item),{})
                frame='aligned-airborne-'+str(meta.get('entry_id',id(item)))
                reference=meta.get('vertical_reference','User-declared DEM datum')
                provenance=meta.get('provenance','User-confirmed display interpolation on terrain')
            else:
                frame='isolated-'+group+'-'+str(layer_metadata.get(id(item),{}).get('entry_id',id(item)))
                reference=group+' relative display reference'
                provenance='Instrumental or acoustic-range display; not verified physical depth'
            if clipped_metadata.get('display_clipped'):
                provenance+='; '+clipped_metadata.get('provenance','Clipped display geometry')
            return dict(frame_id=frame,vertical_reference=reference,provenance=provenance,
                        vertical_exaggeration=window._vertical_exaggeration,vertical_origin_m=0.)
        return None
    measurement=MeasurementTool(interactor,renderer,frame_for,measurement_status.setText)
    camera_style=interactor.GetInteractorStyle()
    measure_style=vtkInteractorStyleUser()
    measure_button=QPushButton('Measure 3D')
    measure_button.setObjectName('measure3D')
    measure_button.setCheckable(True)
    interaction_controls.addWidget(measure_button)
    clear_measurements=QPushButton('Clear measurements')
    clear_measurements.setObjectName('clearMeasurements3D')
    def clear_all_measurements():
        measurement.clear(scene_changed=False)
        widget.GetRenderWindow().Render()
    clear_measurements.clicked.connect(clear_all_measurements)
    interaction_controls.addWidget(clear_measurements)
    select_button=QPushButton('Select profile')
    select_button.setObjectName('selectProfile3D');select_button.setCheckable(True)
    interaction_controls.addWidget(select_button)
    section_button=QPushButton('Extract section')
    section_button.setObjectName('extractSection3D');section_button.setCheckable(True)
    section_button.setToolTip('Select a visible terrain or interpolated surface, then click two endpoints.')
    interaction_controls.addWidget(section_button)
    interaction_controls.addWidget(orientation_button)
    interaction_controls.addStretch()
    from PySide6.QtWidgets import QApplication,QWidgetAction
    from echodzpro.ui.icons import tool_icon
    for control in (clear_measurements,select_button,section_button,orientation_button):
        action=QWidgetAction(window._compact_menus['Tools']);action.setDefaultWidget(control)
        window._compact_menus['Tools'].addAction(action)
        control.clicked.connect(window._compact_menus['Tools'].close)
    measure_button.setIcon(tool_icon('measure_ab'));measure_button.setText('');measure_button.setFixedSize(32,32)
    measure_button.setProperty('sceneIcon3d','measure_ab')
    measure_button.setToolTip('Measure 3D distance within or between compatible profiles')
    measure_button.setAccessibleName('Measure 3D distance')
    measure_button.setStyleSheet('QPushButton:checked { background: #a7dace; border: 2px solid #158070; }')
    measure_button.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
    def measure_menu(position):
        menu=QMenu(measure_button);menu.addAction('Clear measurements',clear_all_measurements)
        menu.exec(measure_button.mapToGlobal(position))
    measure_button.customContextMenuRequested.connect(measure_menu)
    theme_button=QPushButton();theme_button.setObjectName('sceneTheme3D');theme_button.setFixedSize(32,32)
    theme_button.setCheckable(True);theme_button.setIcon(tool_icon('theme_3d'))
    theme_button.setProperty('sceneIcon3d','theme_3d')
    theme_button.setToolTip('Toggle light/dark 3D theme');theme_button.setAccessibleName('Toggle light/dark theme')
    def set_theme(dark):
        renderer.SetBackground(*((.06,.09,.13) if dark else (.95,.96,.97)))
        if reference_grid is not None:style_reference_grid(reference_grid,dark=bool(dark))
        measurement.set_display_color((.1,1.,.25) if dark else (.0,.38,.22))
        for actor in profile_label_actors.values():
            actor.GetTextProperty().SetColor(*((.94,.97,1.) if dark else (.05,.12,.17)))
        window.setStyleSheet('QDialog, QWidget { background: #19232d; color: #e9f0f6; } '
            'QTreeWidget, QLineEdit, QComboBox, QDoubleSpinBox, QSpinBox { background: #101820; color: #edf4f8; } '
            'QPushButton, QToolButton { background: #263744; color: #edf4f8; border: 1px solid #526777; } '
            'QMenu { background: #19232d; color: #edf4f8; }' if dark else '')
        from .compact_controls import apply_icon_theme_3d
        apply_icon_theme_3d(bar,bool(dark))
        widget.GetRenderWindow().Render()
    theme_button.toggled.connect(set_theme);measurement.set_display_color((.0,.38,.22))
    clipboard_button=QPushButton();clipboard_button.setObjectName('copyScene3D');clipboard_button.setFixedSize(32,32)
    clipboard_button.setProperty('sceneIcon3d','clipboard_3d')
    clipboard_button.setIcon(tool_icon('clipboard_3d'));clipboard_button.setToolTip('Copy 3D view to clipboard')
    clipboard_button.setAccessibleName('Copy 3D view to clipboard')
    def copy_scene():
        if window._terrain_job is not None or window._basemap_job is not None:
            measurement_status.setText('Wait for the current 3D operation before copying.');return
        lock=window._vtk_capture_lock
        if lock is not None and not lock.acquire(blocking=False):
            measurement_status.setText('The 3D view is busy; try copying again.');return
        try:
            from .capture import capture_viewport_image
            image,_,_,_=capture_viewport_image(widget.GetRenderWindow(),capture_caption())
            QApplication.clipboard().setImage(image)
            measurement_status.setText('3D view copied to the clipboard.')
        except (ValueError,RuntimeError,MemoryError) as exc:
            measurement_status.setText('Could not copy 3D view: '+str(exc))
        finally:
            if lock is not None:lock.release()
    clipboard_button.clicked.connect(copy_scene)
    bar.layout().insertWidget(0,theme_button);bar.layout().insertWidget(1,clipboard_button)
    bar.layout().insertWidget(4,measure_button)
    window._scene_theme_button=theme_button;window._copy_scene_button=clipboard_button
    window._profile_selection_callback=None
    selectable_ids={track.get('entry_id') for track in payload['tracks'] if isinstance(track.get('entry_id'),str)}
    def selectable_profiles():
        result=[]
        for item,visual,_ in layers:
            if not visual.GetVisibility():continue
            meta=layer_metadata.get(id(item),{});entry_id=meta.get('entry_id')
            if meta.get('display_clipped'):continue
            if entry_id not in selectable_ids or item.parent().text(0) not in (
                    'Navigation','Seismic curtains','Radar curtains','Radar instrument-relative',
                    'Airborne instrument-relative','Airborne terrain-aligned','Sonar acoustic range','Recorded bottom (relative)','Placed RSD bottom','Horizons','Waypoints','SideVu plan','SideVu markers'):
                continue
            group=item.parent().text(0)
            hit_kind=True if group=='Navigation' else 'bottom_line' if group in ('Recorded bottom (relative)','Placed RSD bottom') else 'curtain' if group in (
                'Seismic curtains','Radar curtains','Radar instrument-relative',
                'Airborne instrument-relative','Airborne terrain-aligned','Sonar acoustic range') else False
            result.extend((part,entry_id,hit_kind) for part in getattr(visual,'parts',(visual,)))
        return result
    def selected_profile(entry_id,hit):
        callback=window._profile_selection_callback
        if callback is not None:callback(entry_id,hit)
        else:measurement_status.setText('Profile selection is available when the 2D project is connected.')
    from .profile_selection import ProfileSelectionTool
    selection=ProfileSelectionTool(interactor,renderer,selectable_profiles,selected_profile,measurement_status.setText)
    section_target={};window._section_dialogs=[]
    def section_actors():
        targets=section_target.get('items',())
        if not targets or window._vertical_exaggeration!=section_target.get('exaggeration'):return ()
        actors=[]
        for target in targets:
            row,visual=target['item'],target['visual']
            if (not row.isSelected() or not visual.GetVisibility() or
                    not any(item is row and actor is visual for item,actor,_ in layers)):return ()
            actors.extend(getattr(visual,'parts',(visual,)))
        return tuple(actors)
    class SectionThread(QThread):
        def __init__(self,meshes,start,end,meta):
            super().__init__(window)
            from echodzpro.readers.io import CancellationToken
            self.token=CancellationToken();self.meshes=meshes;self.start_xy=start;self.end_xy=end
            self.meta=meta;self.result=None;self.error=None
        def run(self):
            try:
                from .section import sample_section
                self.result=[sample_section(v,f,self.start_xy,self.end_xy,check=self.token.check) for v,f in self.meshes]
                self.token.check()
            except Exception as exc:self.error=exc
    def section_finished(job):
        from echodzpro.readers.io import Cancelled
        window._terrain_job=None;progress.hide();cancel.hide();section_button.setEnabled(True)
        surface_button.setEnabled(True);load_dem.setEnabled(True);online_dem.setEnabled(True);units.setEnabled(True)
        load_imagery.setEnabled(window._terrain_data is not None);esri_imagery.setEnabled(window._terrain_data is not None)
        place_vertical.setEnabled(window._terrain_data is not None)
        place_sidevu.setEnabled(window._terrain_data is not None and groups.get('SideVu plan') is not None)
        if window._close_when_ready:window.close()
        elif job.error is None:
            try:
                job.token.check()
                from .section_dialog import SectionDialog
                sources=job.meta['sources'];primary=sources[0]
                comparisons=[dict(source,section=result) for source,result in zip(sources[1:],job.result[1:],strict=True)]
                dialog=SectionDialog(job.result[0],parent=window,horizontal_reference=job.meta['horizontal_reference'],
                    vertical_reference=primary['vertical_reference'],provenance=primary['provenance'],
                    primary_name=primary['name'],comparisons=comparisons,default_name=job.meta['default_name'])
                window._section_dialogs.append(dialog)
                dialog.destroyed.connect(lambda:window._section_dialogs.remove(dialog) if dialog in window._section_dialogs else None)
                dialog.show();measurement_status.setText('Section ready; blank intervals have no continuous support.')
            except Cancelled:pass
            except (ValueError,TypeError,RuntimeError,MemoryError) as exc:QMessageBox.warning(window,'3D section',str(exc))
        elif not isinstance(job.error,Cancelled):QMessageBox.warning(window,'3D section',str(job.error))
        job.deleteLater()
    def complete_section(start,end):
        import re
        target=dict(section_target)
        if not section_actors():
            section_button.setChecked(False);measurement_status.setText('Surface changed; select it again.');return
        section_button.setChecked(False)
        if window._terrain_job is not None:return
        try:
            from .section_snapshot import surface_mesh
            from .section_compare import horizontal_reference
            frame=horizontal_reference(payload);meshes=[];remaining=256*1024**2
            for entry in target['items']:
                if remaining<4096:raise ValueError('The selected surfaces exceed the section memory budget.')
                vertices,faces=surface_mesh(entry['visual'],target['exaggeration'],max_bytes=remaining)
                remaining-=len(vertices)*120+len(faces)*220
                meshes.append((vertices,faces))
        except (ValueError,TypeError,MemoryError,RuntimeError) as exc:
            QMessageBox.warning(window,'3D section',str(exc));return
        sources=[]
        for entry in target['items']:
            meta=entry['metadata'];reference=meta['vertical_reference'];provenance=meta['provenance']
            if entry['item'].parent() in (groups.get('Horizons'),groups.get('Radar curtains')) and window._vertical_placement is not None:
                placement=window._vertical_placement
                reference='User-declared '+placement.reference+' display plane; '+reference
                provenance+='; plane: '+placement.provenance
            if target.get('relative_confirmed'):
                provenance+='; user confirmed a common vertical zero for this section comparison'
            sources.append({'name':entry['item'].text(0),'vertical_reference':reference,'provenance':provenance})
        name=re.sub(r'[\\/:*?"<>|]+','_',sources[0]['name']).strip()[:100] or 'surface'
        info={'horizontal_reference':frame,'sources':sources,'default_name':name+'_section_3D.csv'}
        job=SectionThread(meshes,start,end,info);window._terrain_job=job
        section_button.setEnabled(False);surface_button.setEnabled(False);load_dem.setEnabled(False);online_dem.setEnabled(False)
        load_imagery.setEnabled(False);esri_imagery.setEnabled(False);units.setEnabled(False)
        place_vertical.setEnabled(False);place_sidevu.setEnabled(False);progress.show();cancel.show()
        job.finished.connect(lambda:section_finished(job));job.start()
    from .section_tool import SectionTool
    section=SectionTool(interactor,renderer,section_actors,complete_section,measurement_status.setText)
    def toggle_section(enabled):
        if not enabled:
            section.set_enabled(False);section_target.clear();interactor.SetInteractorStyle(camera_style);return
        selected=[(item,visual) for item,visual,_ in layers if item.isSelected() and visual.GetVisibility()
                  and (item.parent() is groups.get('Terrain') or layer_metadata.get(id(item),{}).get('kind')=='interpolated_surface')]
        if not 1<=len(selected)<=2 or window._terrain_job is not None:
            section_button.setChecked(False)
            QMessageBox.information(window,'3D section','Select one or two visible terrain or interpolated surfaces in Scene Layers.');return
        entries=[]
        for item,visual in selected:
            meta=dict(layer_metadata[id(item)])
            entries.append({'item':item,'visual':visual,'metadata':meta,
                            'kind':'terrain' if item.parent() is groups.get('Terrain') else 'surface',
                            'vertical_reference':meta.get('vertical_reference'),
                            'terrain_placement_applied':(item.parent() in (groups.get('Horizons'),groups.get('Radar curtains')) and window._vertical_placement is not None) or
                                (item.parent() is groups.get('Placed RSD bottom') and bool(meta.get('datum'))),
                            'absolute_datum':meta.get('datum') if item.parent() is groups.get('Placed RSD bottom') else None})
        try:
            from .section_compare import validate_comparison,horizontal_reference
            relative_pair=len(entries)==2 and all(entry['kind']=='surface' for entry in entries)
            validate_comparison(entries,window._vertical_placement,relative_confirmed=relative_pair);horizontal_reference(payload)
        except (ValueError,TypeError) as exc:
            section_button.setChecked(False);QMessageBox.information(window,'3D section',str(exc));return
        if relative_pair and QMessageBox.question(window,'Common vertical zero',
                'Do both surfaces use the same vertical zero and reference? Matching labels alone do not establish this. '
                'This comparison does not perform a datum conversion.',
                QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:
            section_button.setChecked(False);return
        if measure_button.isChecked():measure_button.setChecked(False)
        if select_button.isChecked():select_button.setChecked(False)
        section_target.update(items=entries,exaggeration=window._vertical_exaggeration,relative_confirmed=relative_pair)
        section.set_enabled(True);interactor.SetInteractorStyle(measure_style)
    section_button.toggled.connect(toggle_section)
    def toggle_selection(enabled):
        if enabled and measure_button.isChecked():measure_button.setChecked(False)
        if enabled and section_button.isChecked():section_button.setChecked(False)
        selection.set_enabled(enabled)
    select_button.toggled.connect(toggle_selection)
    def toggle_measurement(enabled):
        if enabled and select_button.isChecked():select_button.setChecked(False)
        if enabled and section_button.isChecked():section_button.setChecked(False)
        measurement.set_enabled(enabled)
        interactor.SetInteractorStyle(measure_style if enabled else camera_style)
    measure_button.toggled.connect(toggle_measurement)
    window._measurement_tool=measurement
    window._measurement_frame_for=frame_for
    window._measurement_button=measure_button
    window._profile_selection_tool=selection
    window._profile_selection_button=select_button
    window._section_button=section_button;window._section_tool=section;window._complete_section=complete_section
    window._start_terrain=start_terrain
    window._start_online_terrain=lambda:start_terrain(None,online=True)
    window._start_imagery=lambda path:start_terrain(path,imagery=True)
    window._start_airborne_alignment=start_airborne_alignment
    window._install_terrain=install_terrain
    window._apply_vertical_placement=apply_vertical_placement
    window._apply_water_level=apply_water_level
    window._apply_sidevu_placement=apply_sidevu_placement
    window._start_surface=start_surface
    window._start_curtain_clip=start_curtain_clip
    window._start_layer_export=start_export
    window._start_scene_export=start_scene_export
    window._start_scene_import=start_scene_import
    # Keep native VTK objects alive until the dialog has closed.
    window._vtk_widget=widget
    window._vtk_renderer=renderer
    window._vtk_interactor=interactor
    window._scene_layers_tree=tree
    window._scene_change_visibility=change_visibility
    window._scene_layers=layers
    window._scene_layer_metadata=layer_metadata
    window._waypoint_text=waypoint_text
    window._set_live_cursor=set_live_cursor
    window._live_cursor_actor=live_cursor
    window._scene_add_layer=add_layer
    def update_processing_curtains(updates):
        """Replace processing-derived curtains without rebuilding the 3D scene."""
        from types import SimpleNamespace
        from .curtain_render import build_curtain_actor
        import numpy as np
        if window._terrain_job is not None:raise ValueError('A 3D operation is still running.')
        staged=[];seen=set()
        for update in updates:
            if not isinstance(update,dict) or set(update) not in ({'entry_id','curtain'},{'entry_id','curtain','original'}):raise ValueError('Invalid processing update.')
            entry_id=update['entry_id'];curtain=update['curtain'];original_data=update.get('original')
            if not isinstance(entry_id,str) or entry_id in seen:raise ValueError('Invalid processing entry.')
            seen.add(entry_id)
            matching=[record for record in layers if layer_metadata.get(id(record[0]),{}).get('entry_id')==entry_id
                      and layer_metadata.get(id(record[0]),{}).get('kind')=='curtain']
            originals=[record for record in matching if layer_metadata[id(record[0])].get('data_layer')=='ORIGINAL']
            processed=[record for record in matching if layer_metadata[id(record[0])].get('data_layer')=='PROCESSED']
            if len(originals)!=1 or len(processed)>1:raise ValueError('The source curtain is missing or ambiguous.')
            actor=None
            source=curtain if curtain is not None else original_data
            if source is not None:
                if source.get('entry_id')!=entry_id or source.get('data_layer')!=('PROCESSED' if curtain is not None else 'ORIGINAL'):
                    raise ValueError('Invalid processing curtain.')
                mode=source.get('modality')
                if mode in ('Traditional','ClearVu'):
                    actor=build_curtain_actor(SimpleNamespace(**source),clip=source['clip'],palette='sonar',
                        levels=source['display_levels'],lut_rgb=np.asarray(source['colors'],dtype=np.uint8))
                else:
                    actor=build_curtain_actor(SimpleNamespace(**source),clip=source['clip'],
                        palette='radar' if mode in ('GPR','Airborne radar') else 'seismic')
            staged.append((entry_id,curtain,originals[0],processed[0] if processed else None,matching,actor))
        # Stage geometry first and retain enough state to undo an interrupted
        # installation. Clipped layers remain available as labelled snapshots.
        saved=[]
        for _,_,_,_,matching,_ in staged:
            for row,visual,_ in matching:
                saved.append((row,visual,dict(layer_metadata[id(row)]),row.text(0),row.toolTip(0),
                              row.checkState(0),visual.GetVisibility(),visual.GetMapper(),visual.GetTexture(),suppressed_variant(row)))
        original_children={id(group):{id(group.child(i)) for i in range(group.childCount())} for group in groups.values()}
        original_groups={id(group):group.checkState(0) for group in groups.values()}
        added_actors=[];remove_after=[]
        try:
          with QSignalBlocker(tree):
            for entry_id,curtain,original,previous,matching,actor in staged:
                original_item,original_actor,_=original
                was_visible=any(visual.GetVisibility() for row,visual,_ in matching)
                for row,visual,_ in matching:
                    meta=layer_metadata[id(row)]
                    if meta.get('display_clipped'):
                        if '[Previous 3D snapshot]' not in row.text(0):row.setText(0,row.text(0)+' [Previous 3D snapshot]')
                        meta['provenance']+='; snapshot predates 2D processing update'
                        row.setCheckState(0,unchecked);visual.SetVisibility(False)
                if curtain is None:
                    if actor is not None:
                        # Replace only the display mapper; retain the exact existing
                        # geometry, including any explicitly clipped 3D snapshot.
                        old_mapper=original_actor.GetMapper();new_mapper=actor.GetMapper()
                        new_mapper.SetInputData(old_mapper.GetInput())
                        if old_mapper.GetClippingPlanes() is not None:
                            new_mapper.SetClippingPlanes(old_mapper.GetClippingPlanes())
                        texture=actor.GetTexture()
                        if texture is not None and old_mapper.GetInput().GetPointData().GetTCoords() is None:
                            raise ValueError('The existing original curtain has no texture coordinates; refresh the 3D scene to update its display.')
                        original_actor.SetMapper(new_mapper)
                        original_actor.SetTexture(texture)
                    if previous is not None:
                        row,visual,_=previous;row.setCheckState(0,unchecked);visual.SetVisibility(False)
                        remove_after.append(previous)
                    original_item.setCheckState(0,checked if was_visible else unchecked)
                    set_suppressed_variant(original_item,False)
                    original_actor.SetVisibility(was_visible)
                    continue
                metadata=dict(layer_metadata[id(original_item)])
                metadata.update(data_layer='PROCESSED',clip=curtain.get('clip'),
                    processing_details=curtain.get('processing_details',curtain['processing_operations']),
                    provenance=metadata['provenance']+'; processing: '+'; '.join(curtain['processing_operations']))
                name=original_item.text(0)
                if previous is None:
                    actor.SetPosition(*original_actor.GetPosition());actor.SetOrientation(*original_actor.GetOrientation())
                    renderer.AddActor(actor);added_actors.append(actor)
                    row=add_layer(original_item.parent().text(0),name,actor,metadata)
                    opacity=round(original_actor.GetProperty().GetOpacity()*100)
                    spin=tree.itemWidget(row,1)
                    with QSignalBlocker(spin):spin.setValue(opacity)
                    actor.GetProperty().SetOpacity(opacity/100.)
                else:
                    row,old_actor,_=previous;old_actor.SetMapper(actor.GetMapper());old_actor.SetTexture(actor.GetTexture());actor=old_actor
                    row.setText(0,name);layer_metadata[id(row)]=metadata
                row.setToolTip(0,'Processing stack: '+'; '.join(curtain.get('processing_details',curtain['processing_operations'])))
                original_item.setCheckState(0,unchecked);original_actor.SetVisibility(False)
                set_suppressed_variant(original_item,True);set_suppressed_variant(row,False)
                row.setCheckState(0,checked if was_visible else unchecked);actor.SetVisibility(was_visible)
            for group in groups.values():
                states=[group.child(i).checkState(0) for i in range(group.childCount()) if not suppressed_variant(group.child(i))]
                if states:group.setCheckState(0,checked if all(s==checked for s in states) else
                    unchecked if all(s==unchecked for s in states) else partial)
          for row,visual,spin in remove_after:
              renderer.RemoveActor(visual);layers.remove((row,visual,spin));layer_metadata.pop(id(row),None)
              row.parent().removeChild(row)
          with QSignalBlocker(tree):
              for group in groups.values():
                  states=[group.child(i).checkState(0) for i in range(group.childCount()) if not suppressed_variant(group.child(i))]
                  if states:group.setCheckState(0,checked if all(s==checked for s in states) else
                      unchecked if all(s==unchecked for s in states) else partial)
        except Exception:
          with QSignalBlocker(tree):
            for row,visual,metadata,name,tooltip,state,visible,mapper,texture,suppressed in saved:
                layer_metadata[id(row)]=metadata;row.setText(0,name);row.setToolTip(0,tooltip)
                row.setCheckState(0,state);visual.SetVisibility(visible);visual.SetMapper(mapper);visual.SetTexture(texture)
                set_suppressed_variant(row,suppressed)
            for group in groups.values():
                for index in reversed(range(group.childCount())):
                    row=group.child(index)
                    if id(row) not in original_children.get(id(group),set()):
                        layers[:]=[record for record in layers if record[0] is not row]
                        layer_metadata.pop(id(row),None);group.removeChild(row)
                if id(group) in original_groups:group.setCheckState(0,original_groups[id(group)])
            for visual in added_actors:renderer.RemoveActor(visual)
          raise
        sync_profile_labels()
        window._picking_cuts_invalid=True
        invalidate_picking_cuts()
        if hasattr(window,'_detail_controller'):window._detail_controller.replace_curtains(updates)
        widget.GetRenderWindow().Render()
    window._update_processing_curtains=update_processing_curtains
    def append_recorded_bottom(lines):
        """Add validated relative bottom lines without changing current visibility."""
        if window._terrain_job is not None:raise ValueError('A 3D operation is still running.')
        if not isinstance(lines,list) or not lines:raise ValueError('No recorded bottom lines were prepared.')
        existing={layer_metadata.get(id(row),{}).get('entry_id') for row,_,_ in layers
                  if row.parent() is groups.get('Recorded bottom (relative)')}
        incoming=[line.get('entry_id') for line in lines]
        if len(set(incoming))!=len(incoming):raise ValueError('Duplicate recorded-bottom source.')
        # Stage every actor before publishing any layer.
        prepared=[(line,build_horizon_actor(line)) for line in lines if line['entry_id'] not in existing]
        created=[];actors=[];group_before=groups.get('Recorded bottom (relative)')
        previous_children=({id(group_before.child(i)) for i in range(group_before.childCount())}
                           if group_before is not None else set())
        previous_state=group_before.checkState(0) if group_before is not None else None
        try:
            with QSignalBlocker(tree):
                for line,actor in prepared:
                    renderer.AddActor(actor);actors.append(actor)
                    name=f"{line['profile_name']} — recorded bottom"
                    row=add_layer('Recorded bottom (relative)',name,actor,{'entry_id':line['entry_id'],
                        'vertical_reference':line['vertical_reference'],'provenance':line['provenance'],'kind':'horizon'})
                    created.append(row);row.setToolTip(0,line['provenance'])
                    row.setCheckState(0,unchecked);actor.SetVisibility(False)
                    horizon_rows[id(row)]={**line,'modality':'Recorded bottom','display_label':'Recorded bottom'}
                    recorded_rows.append(row)
                group=groups.get('Recorded bottom (relative)')
                if group is not None:
                    states=[group.child(i).checkState(0) for i in range(group.childCount())]
                    group.setCheckState(0,checked if all(s==checked for s in states) else
                        unchecked if all(s==unchecked for s in states) else partial)
        except Exception:
            with QSignalBlocker(tree):
                for row in created:
                    horizon_rows.pop(id(row),None);layer_metadata.pop(id(row),None)
                    if row in recorded_rows:recorded_rows.remove(row)
                    layers[:]=[record for record in layers if record[0] is not row]
                    row.parent().removeChild(row)
                for actor in actors:renderer.RemoveActor(actor)
                group=groups.get('Recorded bottom (relative)')
                if group is not None:
                    for index in reversed(range(group.childCount())):
                        row=group.child(index)
                        if id(row) not in previous_children:
                            horizon_rows.pop(id(row),None);layer_metadata.pop(id(row),None)
                            layers[:]=[record for record in layers if record[0] is not row]
                            group.removeChild(row)
                    if previous_state is not None:group.setCheckState(0,previous_state)
                if group_before is None and group is not None and group.childCount()==0:
                    groups.pop('Recorded bottom (relative)',None)
                    tree.takeTopLevelItem(tree.indexOfTopLevelItem(group))
            raise
        if groups.get('Basemap') is not None:recorded_overlay_button.setEnabled(True)
        if window._terrain_data is not None:place_bottom.setEnabled(True)
        measurement_status.setText(('Recorded bottom added. Enable it in Scene Layers to display its relative reference.'
                                    if prepared else 'Recorded bottom is already in Scene Layers.'))
        return len(prepared)
    window._append_recorded_bottom=append_recorded_bottom
    window._set_scene_feedback=lambda text:measurement_status.setText(str(text)[:1000])
    def restore_camera(value):
        from .camera_snapshot import validate_camera,apply
        value=validate_camera(value)
        exaggeration.setValue(value['exaggeration'])
        apply(camera,value)
        renderer.ResetCameraClippingRange()
        widget.GetRenderWindow().Render()
    window._restore_camera=restore_camera
    def capture_camera():
        from .camera_snapshot import capture
        return capture(camera,window._vertical_exaggeration)
    window._capture_camera=capture_camera
    from .detail_controller import DetailController
    window._detail_controller=DetailController(window,widget,renderer,layers,layer_metadata,payload.get('curtains',[]),None)
    return window


def run(socket_name):
    from PySide6.QtWidgets import QApplication
    from .window_icon import icon_3d,prepare_3d_process
    if QApplication.instance() is None:prepare_3d_process()
    app=QApplication.instance() or QApplication(sys.argv[:1])
    app.setWindowIcon(icon_3d())
    app.setQuitOnLastWindowClosed(False)
    socket=None
    try:
        payload,socket=receive_scene(socket_name)
        window=create_window(payload)
        def send_detail(request):
            data=b'DETAIL:'+json.dumps(request,separators=(',',':'),allow_nan=False).encode('utf-8')+b'\n'
            if socket.write(data)!=len(data):raise RuntimeError('Could not request 3D detail.')
            socket.flush()
        def cancel_detail(identifier):
            data=b'DETAIL_CANCEL:'+identifier.encode('ascii')+b'\n'
            socket.write(data);socket.flush()
        window._detail_controller.send=send_detail
        window._detail_controller.cancel=cancel_detail
        window._retain_on_close=True
        window.finished.connect(lambda _result:app.quit())
        from PySide6.QtCore import QTimer
        from PySide6.QtNetwork import QLocalSocket
        import uuid
        pending_cut_checks={}
        def request_cut_check(callback):
            if socket.state()!=QLocalSocket.LocalSocketState.ConnectedState:
                callback(False);return
            identifier=uuid.uuid4().hex
            pending_cut_checks[identifier]=callback
            packet=b'CUT_CHECK:'+identifier.encode('ascii')+b'\n'
            if socket.write(packet)!=len(packet):
                pending_cut_checks.pop(identifier,None);callback(False);return
            socket.flush()
            def timeout():
                pending=pending_cut_checks.pop(identifier,None)
                if pending is not None:pending(False)
            QTimer.singleShot(5000,timeout)
        window._request_cut_check=request_cut_check
        def hidden():
            socket.write(b'HIDDEN\n');socket.flush()
        window._on_scene_hidden=hidden
        def shutdown():
            job=getattr(window,'_project_scene_capture_job',None)
            if job is not None and job.isRunning():
                job.token.cancel()
                job.finished.connect(shutdown)
                return
            for callback in tuple(pending_cut_checks.values()):callback(False)
            pending_cut_checks.clear()
            window._force_close=True
            window.close()
        socket.disconnected.connect(shutdown)
        commands=bytearray()
        known={track.get('entry_id') for track in payload['tracks'] if track.get('entry_id') is not None}
        def select_profile(entry_id,hit):
            if entry_id not in known:return
            socket.write(b'SELECT:'+json.dumps({'entry_id':entry_id,'hit':hit},separators=(',',':'),allow_nan=False).encode('utf-8')+b'\n')
            socket.flush()
        window._profile_selection_callback=select_profile
        def request_refresh():
            try:
                snapshot=window._capture_camera()
                data=b'REFRESH:'+json.dumps(snapshot,separators=(',',':'),allow_nan=False).encode()+b'\n'
            except (ValueError,TypeError):data=b'REFRESH\n'
            socket.write(data);socket.flush()
        window._refresh_callback=request_refresh
        window._refresh_button.setEnabled(True)
        def request_scene_mode(mode):
            if mode not in ('sidevu','bottom'):return
            try:data=json.dumps(window._capture_camera(),separators=(',',':'),allow_nan=False).encode()
            except (ValueError,TypeError):data=b''
            socket.write(b'MODE:'+mode.encode()+b':'+data+b'\n');socket.flush()
        window._request_scene_mode=request_scene_mode
        from PySide6.QtGui import QAction
        for name in ('openSideVu3D','openRecordedBottom3D'):
            window._compact_menus['Scene'].findChild(QAction,name).setEnabled(True)
        def receive_command():
            commands.extend(bytes(socket.readAll()))
            if len(commands)>MAX_PACKET+4096:
                commands.clear();window._set_live_cursor(None);return
            while b'\n' in commands:
                line,_,rest=commands.partition(b'\n');commands[:]=rest
                if line==b'CLOSE':shutdown();return
                if line==b'HIDE':window.close();continue
                if line==b'SHOW':
                    window.showMaximized();window.raise_();window.activateWindow()
                    socket.write(b'SHOWN\n');socket.flush();continue
                if len(line)>2048 and not (line.startswith(b'{"type":"processing_update"') or
                                          line.startswith(b'{"type":"recorded_update"') or
                                          line.startswith(b'{"type":"detail_tile"') or
                                          line.startswith(b'{"type":"restore_project_scene"')):continue
                try:
                    message=json.loads(line.decode('utf-8'))
                    if not isinstance(message,dict) or set(message)!={'type','value'}:continue
                    if message['type']=='capture_project_scene':
                        from .project_scene_capture import request_capture
                        request_capture(window,payload,socket,message['value']);continue
                    if message['type']=='cancel_project_scene':
                        from .project_scene_capture import cancel_capture
                        cancel_capture(window,message['value']);continue
                    if message['type']=='restore_project_scene':
                        try:
                            from .project_scene import restore_scene
                            warnings=restore_scene(window,payload,message['value'])
                        except (ValueError,TypeError,KeyError,RuntimeError,MemoryError) as exc:
                            warnings=['Could not restore the saved 3D scene: '+str(exc)[:500]]
                        socket.write(b'PROJECT_SCENE_RESTORED:'+json.dumps(warnings,separators=(',',':'),allow_nan=False).encode()+b'\n')
                        socket.flush();continue
                    if message['type'] in ('detail_tile','detail_error'):
                        if window._detail_controller.receive(message['type'],message['value']):
                            socket.write(b'DETAIL_APPLIED:'+message['value']['id'].encode('ascii')+b'\n');socket.flush()
                        continue
                    if message['type']=='cut_check':
                        value=message['value']
                        if (not isinstance(value,dict) or set(value)!={'id','ok'}
                                or not isinstance(value['id'],str) or type(value['ok']) is not bool):continue
                        callback=pending_cut_checks.pop(value['id'],None)
                        if callback is not None:callback(value['ok'])
                        continue
                    if message['type']=='recorded_update':
                        try:
                            incoming=validate_payload(message['value'])
                            from .camera_snapshot import same_frame
                            if not same_frame(payload,incoming):raise ValueError('The 3D coordinate frame changed.')
                            old_tracks={t.get('entry_id'):t for t in payload['tracks']}
                            new_tracks={t.get('entry_id'):t for t in incoming['tracks']}
                            lines=incoming.get('recorded_bottom',[])
                            if not lines:raise ValueError('No recorded bottom was prepared.')
                            for bottom in lines:
                                key=bottom['entry_id']
                                if key not in known or key not in old_tracks or key not in new_tracks or any(
                                    old_tracks[key][name]!=new_tracks[key][name] for name in ('points','positions','segments')):
                                    raise ValueError('The 3D navigation changed.')
                            count=window._append_recorded_bottom(lines)
                            socket.write(('RECORDED:OK:'+str(count)+'\n').encode())
                        except (ValueError,TypeError,KeyError,MemoryError,RuntimeError) as exc:
                            socket.write(('RECORDED:ERROR:'+str(exc).replace('\n',' ')[:500]+'\n').encode('utf-8'))
                        socket.flush();continue
                    if message['type']=='feedback':
                        value=message['value']
                        if isinstance(value,str) and len(value)<=1000:window._set_scene_feedback(value)
                        continue
                    if message['type']=='processing_update':
                        try:
                            value=message['value']
                            if not isinstance(value,dict) or set(value)!={'payload','entry_ids'}:raise ValueError('Invalid update.')
                            incoming=validate_payload(value['payload']);ids=value['entry_ids']
                            if (not isinstance(ids,list) or not ids or len(ids)!=len(set(ids))
                                    or any(not isinstance(key,str) or key not in known for key in ids)):
                                raise ValueError('Invalid processing targets.')
                            if incoming['local_crs']!=payload['local_crs']:
                                raise ValueError('The 3D coordinate frame changed.')
                            before={t.get('entry_id'):t for t in payload['tracks']}
                            after={t.get('entry_id'):t for t in incoming['tracks']}
                            for key in ids:
                                if key not in before or key not in after or any(
                                    before[key][name]!=after[key][name] for name in ('points','positions','segments')):
                                    raise ValueError('The 3D navigation changed.')
                            updates=[]
                            for key in ids:
                                matches=[c for c in incoming['curtains'] if c.get('entry_id')==key and c['data_layer']=='PROCESSED']
                                if len(matches)>1:raise ValueError('Ambiguous processed curtain.')
                                originals=[c for c in incoming['curtains'] if c.get('entry_id')==key and c['data_layer']=='ORIGINAL']
                                if not matches and len(originals)!=1:raise ValueError('Missing or ambiguous original curtain.')
                                updates.append({'entry_id':key,'curtain':matches[0] if matches else None,
                                                'original':originals[0] if not matches else None})
                            window._update_processing_curtains(updates)
                            socket.write(b'PROCESS:OK\n')
                        except (ValueError,TypeError,KeyError,MemoryError,RuntimeError) as exc:
                            socket.write(('PROCESS:ERROR:'+str(exc).replace('\n',' ')[:500]+'\n').encode('utf-8'))
                        socket.flush();continue
                    if message['type']=='active':
                        value=message['value']
                        if value is not None and (not isinstance(value,str) or value not in known):continue
                        window._set_active_profile(value)
                        socket.write(b'ACTIVE:'+json.dumps(value,ensure_ascii=True).encode('utf-8')+b'\n')
                        continue
                    if message['type']=='stale':
                        value=message['value']
                        if type(value) is not bool:continue
                        window._set_snapshot_stale(value)
                        socket.write(b'STALE:1\n' if value else b'STALE:0\n')
                        continue
                    if message['type']=='camera':
                        try:window._restore_camera(message['value']);socket.write(b'CAMERA:1\n')
                        except (ValueError,TypeError,RuntimeError):socket.write(b'CAMERA:0\n')
                        socket.flush()
                        continue
                    if message['type']!='cursor':continue
                    value=message['value']
                    if value is None:window._set_live_cursor(None)
                    elif (isinstance(value,dict) and set(value)=={'entry_id','position'} and
                          value['entry_id'] in known and isinstance(value['position'],list) and
                          len(value['position'])==3 and all(type(x) in (int,float) for x in value['position'])):
                        window._set_live_cursor((value['entry_id'],value['position']))
                    else:continue
                    socket.write(b'CURSOR:1\n' if window._live_cursor_actor.GetVisibility() else b'CURSOR:0\n')
                except (ValueError,TypeError,UnicodeDecodeError,KeyError):
                    window._set_live_cursor(None)
        socket.readyRead.connect(receive_command)
        window.showMaximized()
        window._vtk_widget.Initialize()
        window._vtk_widget.GetRenderWindow().Render()
        socket.write(b"READY\n")
        socket.waitForBytesWritten(2000)
        result=app.exec()
        return result
    except Exception as exc:
        if socket is not None:
            socket.write(("ERROR: " + str(exc)[:1000] + "\n").encode("utf-8"))
            socket.waitForBytesWritten(2000)
        return 1
