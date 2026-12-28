"""Bounded, JSON-safe ORIGINAL seismic curtain snapshots."""
import json
import numpy as np

from .geometry import SceneError
from .seismic_curtain import seismic_curtain


def prepare_curtain(profile, track, *, velocity_m_s, reference_z_m,
                    vertical_reference, max_vertices=10000,
                    max_bytes=4*1024*1024, check=None,bottom_ms=None,sediment_velocity_m_s=None,bottom_horizon_id=None,
                    clip_percentile=99.,max_texture_pixels=None,_uniform_sink=None):
    """Build a snapshot with explicit physical assumptions and no masked faces.

    Unused vertices are discarded, including NaN placeholders. Amplitudes are
    the ORIGINAL acquisition, not any processed layer. Limits apply to encoded
    UTF-8 JSON; no input arrays are modified.
    """
    if type(max_bytes) is not int or not 1024 <= max_bytes <= 16*1024*1024:
        raise SceneError('Invalid curtain transfer budget.')
    check = check or (lambda: None)
    if not np.isfinite(clip_percentile) or not 50 <= clip_percentile <= 100:
        raise SceneError('Invalid curtain contrast percentile.')
    # Contrast is determined independently for each source/layer, before
    # geometry decimation; the sampled values never modify the input.
    ns, nt = profile.shape
    rows=np.linspace(0,ns-1,min(ns,1000),dtype=np.int64)
    cols=np.linspace(0,nt-1,min(nt,1000),dtype=np.int64)
    sample=np.asarray(profile.amplitudes[np.ix_(rows,cols)],dtype=float)
    valid=np.asarray(profile.valid_mask[np.ix_(rows,cols)],dtype=bool)
    finite=np.abs(sample[valid & np.isfinite(sample)])
    clip=float(np.percentile(finite,clip_percentile)) if finite.size else 1.
    if not np.isfinite(clip) or clip<=0:
        nonzero=finite[finite>0]
        clip=float(np.percentile(nonzero,clip_percentile)) if nonzero.size else 1.
        if not np.isfinite(clip) or clip<=0:
            clip=float(np.max(nonzero)) if nonzero.size else 1.
    check()
    uniform=[]
    curtain = seismic_curtain(profile, track, velocity_m_s=velocity_m_s,
                              reference_z_m=reference_z_m, vertical_reference=vertical_reference,
                              max_vertices=max_vertices, check=check,bottom_ms=bottom_ms,sediment_velocity_m_s=sediment_velocity_m_s,
                              adaptive_navigation=max_texture_pixels is not None,
                              _capture_uniform=uniform.append if max_texture_pixels is not None else None)
    check()
    def pack_geometry(mesh):
        if not len(mesh.faces):
            raise SceneError('No valid connected curtain cells are available.')
        ids, inverse = np.unique(mesh.faces.ravel(), return_inverse=True)
        vertices = mesh.vertices[ids]
        amplitudes = mesh.amplitudes[ids]
        if not np.isfinite(vertices).all() or not np.isfinite(amplitudes).all():
            raise SceneError('Curtain faces reference invalid data.')
        return ({'name':str(track.name), 'data_layer':'ORIGINAL',
                 'source_clip':clip, 'vertical_reference':mesh.vertical_reference,
                 'velocity_m_s':float(velocity_m_s), 'reference_z_m':float(reference_z_m),
                 'vertices':vertices.tolist(), 'faces':inverse.reshape(-1,3).tolist(),
                 'amplitudes':amplitudes.tolist(),'trace_indices':mesh.trace_indices[ids].tolist()}, ids)
    payload,ids=pack_geometry(curtain)
    if max_texture_pixels is not None:
        from .texture_payload import prepare_texture
        callback_failed=[False]
        def texture_check():
            try:check()
            except BaseException:
                callback_failed[0]=True
                raise
        try:
            # UV interpolation is affine inside each triangle. A two-layer
            # depth conversion or a nonuniform time axis is not affine in the
            # original sample index, so applying the texture would move events.
            from echodzpro.domain.coordinates import AxisKind
            axes=[axis for axis in profile.sample_axes if axis.kind==AxisKind.TWO_WAY_TIME]
            times=np.asarray(axes[0].values,dtype=float) if len(axes)==1 else np.array([])
            steps=np.diff(times)
            if bottom_ms is not None:
                raise SceneError('Two-velocity texture coordinates are not yet validated.')
            if len(steps)==0 or not np.isfinite(times).all() or steps[0]<=0:
                raise SceneError('Texture requires a finite increasing time axis.')
            magnitude=float(np.max(np.abs(times)))
            ulp=magnitude-float(np.nextafter(magnitude,0.))
            tolerance=max(abs(float(steps[0]))*1e-9,ulp*8)
            if not np.all(np.abs(steps-steps[0])<=tolerance):
                raise SceneError('Texture requires a uniform time axis.')
            payload['texture']=prepare_texture(profile,curtain,ids,track=track,scale=clip,max_pixels=max_texture_pixels,check=texture_check)
            # UV x is defined by the *whole* curtain trace range, before
            # compacting unused vertices; UV y spans the native sample axis.
            # Do not infer either limit from surviving mesh vertices.
            payload['detail_source']={'n_samples':int(profile.shape[0]),
                'n_traces':int(profile.shape[1]),
                'first_trace':int(np.min(curtain.trace_indices)),
                'last_trace':int(np.max(curtain.trace_indices))}
            notes=[]
            if payload['texture']['saturated']:
                notes.append('Extreme texture samples saturated in display only.')
            if payload['texture']['conservative_masked']:
                notes.append('Texture footprints near missing data or track breaks are hidden conservatively.')
            if notes:payload['texture_note']=' '.join(notes)
        except SceneError as exc:
            if callback_failed[0]:raise
            # A non-textured preview must retain the historical uniform
            # amplitude sampling. The baseline is already built and retained;
            # repacking it does not rescan acquisition samples.
            if uniform and curtain is not uniform[0]:
                curtain=uniform[0]
                payload,ids=pack_geometry(curtain)
            payload['texture_note']='Texture unavailable: '+str(exc)
    if bottom_ms is not None:
        if type(bottom_horizon_id) is not int or bottom_horizon_id<1:raise SceneError('A bottom horizon identifier is required.')
        payload.update(sediment_velocity_m_s=float(sediment_velocity_m_s),bottom_horizon_id=bottom_horizon_id)
    if _uniform_sink is not None and 'texture' in payload and uniform and curtain is not uniform[0]:
        # Retain the already-built baseline out of the serialized payload.
        # A scene-level packet limit can remove the texture later; its caller
        # then restores this exact mesh without rescanning the acquisition.
        _uniform_sink(uniform[0])
    check()
    if len(json.dumps(payload,allow_nan=False,separators=(',',':')).encode('utf-8')) > max_bytes:
        raise SceneError('Curtain exceeds the transfer budget.')
    check()
    return payload
