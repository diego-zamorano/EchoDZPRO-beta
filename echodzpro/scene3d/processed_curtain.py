"""Prepare a display-only seismic curtain from an existing processing stack."""
import shutil
import tempfile

from echodzpro.projects.cut import subset
from .curtain_payload import prepare_curtain
from .geometry import SceneError


def prepare_processed_curtain(entry, track, *, velocity_m_s, reference_z_m,
                              vertical_reference, max_vertices=10000,
                              max_temp_bytes=2*1024**3, reserve_bytes=256*1024**2,
                              check=None,bottom_ms=None,sediment_velocity_m_s=None,bottom_horizon_id=None,
                              clip_percentile=99.,max_texture_pixels=None,_uniform_sink=None):
    """Evaluate the full stack using the existing Cut implementation.

    Working and immutable snapshots are backed by temporary files, never the
    acquisition. The space estimate includes both and rejects oversized work
    before allocation. Cancellation is cooperative. The caller owns only the
    returned bounded JSON data; no processed scientific grid is exported.
    """
    check=check or (lambda: None)
    if (type(max_temp_bytes) is not int or max_temp_bytes<4096 or
            type(reserve_bytes) is not int or reserve_bytes<0):
        raise SceneError('Invalid processed curtain storage budget.')
    layers=[layer for layer in entry.processing.layers if layer.visible]
    if not layers:
        raise SceneError('No visible processing layers to display.')
    n=entry.profile.shape[0]*entry.profile.shape[1]
    estimate=n*32
    if estimate>max_temp_bytes:
        raise SceneError('Processed curtain exceeds its temporary-storage budget.')
    check()
    with tempfile.TemporaryDirectory(prefix='echodzpro-3d-processed-') as directory:
        if shutil.disk_usage(directory).free < estimate+reserve_bytes:
            raise SceneError('Insufficient temporary disk space for processed curtain.')
        records=[int(value) for value in entry.profile.record_ids]
        processed=subset(entry.profile,records,entry.processing,cache_directory=directory,check=check)
        check()
        result=prepare_curtain(processed,track,velocity_m_s=velocity_m_s,
            reference_z_m=reference_z_m,vertical_reference=vertical_reference,
            max_vertices=max_vertices,check=check,bottom_ms=bottom_ms,sediment_velocity_m_s=sediment_velocity_m_s,
            bottom_horizon_id=bottom_horizon_id,clip_percentile=clip_percentile,max_texture_pixels=max_texture_pixels,
            _uniform_sink=_uniform_sink)
        result['data_layer']='PROCESSED'
        result['processing_operations']=[f'{layer.id}: {layer.operation}' for layer in layers]
        from .processing_details import describe_layers
        result['processing_details']=describe_layers(layers)
        del processed
        check()
        return result
