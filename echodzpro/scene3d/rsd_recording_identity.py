"""Validate channel-to-recording links in newly prepared RSD scenes."""
import re

from .geometry import SceneError

_RSD=('Traditional','ClearVu','SideVu')


def select_rsd_modes(tracks):
    """Use each active RSD channel, otherwise Traditional when available."""
    available={}
    active={}
    for track in tracks:
        if track.get('modality') not in _RSD:continue
        recording=track.get('recording_id')
        if not isinstance(recording,str) or not re.fullmatch('[0-9a-f]{64}',recording):
            raise SceneError('Invalid RSD recording identity.')
        available.setdefault(recording,set()).add(track['modality'])
        if track.get('active'):active[recording]=track['modality']
    modes={recording:active.get(recording) or next(name for name in _RSD if name in channels)
           for recording,channels in available.items()}
    missing=tuple((recording,mode) for recording,mode in modes.items()
                  if recording not in active and mode!='Traditional')
    return modes,missing


def validate_rsd_recording_links(payload):
    tracks={}
    modalities={}
    for track in payload.get('tracks',()):
        if track.get('modality') not in _RSD:continue
        recording=track.get('recording_id')
        entry=track.get('entry_id')
        if (not isinstance(recording,str) or not re.fullmatch('[0-9a-f]{64}',recording)
                or not isinstance(entry,str) or not entry or entry in tracks):
            raise SceneError('Invalid RSD recording identity or track entry.')
        tracks[entry]=(recording,track['modality'])
        modalities.setdefault(recording,set()).add(track['modality'])
    for key in ('curtains','horizons'):
        for item in payload.get(key,()):
            if item.get('modality') not in _RSD[:2]:continue
            reference=tracks.get(item.get('entry_id'))
            if reference!=(item.get('recording_id'),item.get('modality')):
                raise SceneError('RSD layer does not match its recording and channel.')
    for item in payload.get('sidevu',()):
        reference=tracks.get(item.get('entry_id'))
        if reference!=(item.get('recording_id'),'SideVu'):
            raise SceneError('SideVu band does not match its recording track.')
    modes=payload.get('rsd_modes',{})
    if not isinstance(modes,dict) or set(modes)!=set(modalities):
        raise SceneError('RSD mode selections do not match scene recordings.')
    if any(mode not in modalities[recording] for recording,mode in modes.items()):
        raise SceneError('An RSD mode is not available in its recording.')
