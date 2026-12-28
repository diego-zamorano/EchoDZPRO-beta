"""Bounded radar curtains using the existing scientific processing stack."""
import numpy as np

from echodzpro.domain import Modality, Profile
from echodzpro.filters1d import sample_rate
from .geometry import SceneError
from .radar_curtain_payload import prepare_gpr_curtain, prepare_airborne_curtain


def prepare_processed_gpr(entry,track,*,velocity_m_s,zero_ns,offset_m,mode,
                          max_vertices=10000,max_work_bytes=256*1024**2,check=None):
    """Evaluate GPR stack on its native grid, then prepare a bounded preview.

    Uses the same full-grid Stack.evaluate path as the GPR export. The
    conservative working budget includes intermediate grids and the immutable
    snapshot; inputs remain unchanged. Airborne radar has different segmented
    and variable-delay requirements and is deliberately rejected here.
    """
    profile=entry.profile
    if profile.modality is not Modality.GPR:
        raise SceneError('Processed GPR curtain requires a ground-radar profile.')
    if type(max_work_bytes) is not int or max_work_bytes<4096:
        raise SceneError('Invalid processed radar memory budget.')
    layers=[layer for layer in entry.processing.layers if layer.visible]
    if not layers:
        raise SceneError('No visible processing layers to display.')
    if profile.shape[0]*profile.shape[1]*64>max_work_bytes:
        raise SceneError('Processed GPR curtain exceeds its working-memory budget.')
    check=check or (lambda:None)
    check()
    entry.processing.validate_profile(profile)
    values=entry.processing.evaluate(profile.amplitudes,profile.valid_mask,
        fs=sample_rate(profile),records=profile.record_ids,profile=profile,check=check)
    check()
    processed=Profile(source=profile.source,modality=profile.modality,amplitudes=values,
        valid_mask=np.isfinite(values),record_ids=profile.record_ids,amplitude_unit=profile.amplitude_unit,
        sample_axes=profile.sample_axes,trace_axes=profile.trace_axes,coordinates=profile.coordinates)
    result=prepare_gpr_curtain(processed,track,velocity_m_s=velocity_m_s,zero_ns=zero_ns,
        offset_m=offset_m,mode=mode,max_vertices=max_vertices,check=check)
    result['data_layer']='PROCESSED'
    result['processing_operations']=[f'{layer.id}: {layer.operation}' for layer in layers]
    from .processing_details import describe_layers
    result['processing_details']=describe_layers(layers)
    check()
    return result


def prepare_processed_airborne(entry,track,*,velocity_m_s,delay_mode,delay_provenance,
                               max_vertices=10000,max_work_bytes=256*1024**2,check=None,
                               surface_ns=None,surface_provenance=None):
    """Evaluate on the stored native grid; delay remains an explicit display choice.

    Spatial stacks use the same segmented-grid path as radar export; other
    stacks use the same full-grid evaluator. No datum, surface or topographic
    correction is inferred from the per-trace ReflexW headers.
    """
    from types import SimpleNamespace
    profile=entry.profile
    if profile.modality is not Modality.AIRBORNE:
        raise SceneError('Processed airborne curtain requires an airborne profile.')
    if type(max_work_bytes) is not int or max_work_bytes<4096:
        raise SceneError('Invalid processed radar memory budget.')
    layers=[layer for layer in entry.processing.layers if layer.visible]
    if not layers:raise SceneError('No visible processing layers to display.')
    if profile.shape[0]*profile.shape[1]*64>max_work_bytes:
        raise SceneError('Processed airborne curtain exceeds its working-memory budget.')
    check=check or (lambda:None);check()
    entry.processing.validate_profile(profile)
    if entry.processing.spatial_grid:
        from echodzpro.spatial import grid
        values=grid(entry.processing,profile,np.arange(profile.shape[0]),
                    np.arange(profile.shape[1]),check=check)
    else:
        values=entry.processing.evaluate(profile.amplitudes,profile.valid_mask,
            fs=sample_rate(profile),records=profile.record_ids,profile=profile,check=check)
    check()
    processed=SimpleNamespace(source=profile.source,modality=profile.modality,shape=profile.shape,
        amplitudes=values,valid_mask=np.isfinite(values),sample_axes=profile.sample_axes,
        coordinates=profile.coordinates,trace_headers=profile.trace_headers)
    result=prepare_airborne_curtain(processed,track,velocity_m_s=velocity_m_s,
        delay_mode=delay_mode,delay_provenance=delay_provenance,max_vertices=max_vertices,check=check,
        surface_ns=surface_ns,surface_provenance=surface_provenance)
    result['data_layer']='PROCESSED'
    result['processing_operations']=[f'{layer.id}: {layer.operation}' for layer in layers]
    from .processing_details import describe_layers
    result['processing_details']=describe_layers(layers)
    check()
    return result
