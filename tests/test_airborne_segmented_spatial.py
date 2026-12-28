import os
from pathlib import Path
import numpy as np
import pytest
from echodzpro import spatial
from echodzpro.processing import Stack
from echodzpro.readers.radar_reflex import read_radar

def test_segmented_halo_rejected_before_allocation():
    from echodzpro.domain import Axis,Profile,SourceIdentity
    p=Profile(source=SourceIdentity('a'*64,'air:reflex:00'),modality='Airborne radar',
        amplitudes=np.ones((1000,2)),record_ids=np.arange(2),amplitude_unit='counts',
        sample_axes=[Axis('two_way_time',np.arange(1000)*2.5,'ns')],
        trace_headers=bytes(154*2),companion_sha256='b'*64)
    with pytest.raises(ValueError,match='memory budget'):
        Stack().add(spatial.SEG_MEAN,(4096,50,32718)).validate_profile(p)

def test_airborne_gap_blocks_and_cancellation():
    from echodzpro.domain import Axis,Profile,SourceIdentity,NativeCoordinates
    from echodzpro.readers.io import Cancelled
    count=600; x=np.arange(count,dtype=float);x[300:]+=1000
    raw=np.tile(np.arange(count,dtype=np.float32),(6,1));valid=np.ones_like(raw,dtype=bool);valid[2,100]=False
    p=Profile(source=SourceIdentity('a'*64,'air:reflex:00'),modality='Airborne radar',
        amplitudes=raw,valid_mask=valid,record_ids=np.arange(count),amplitude_unit='native Float32',
        sample_axes=[Axis('two_way_time',np.arange(6)*2.5,'ns')],
        coordinates=NativeCoordinates(x,np.zeros(count),x_unit='m',y_unit='m',crs='EPSG:32718'),
        trace_headers=bytes(154*count),companion_sha256='b'*64)
    stack=Stack().add(spatial.SEG_MEAN,(5,50,32718));stack.validate_profile(p)
    actual=spatial.grid(stack,p,np.arange(6),np.arange(count))
    for j in (99,100,101,254,255,256,257,298,299,300,301,302):
        segment=range(0,300) if j<300 else range(300,count)
        neighbors=[k for k in range(max(0,j-2),min(count,j+3)) if k in segment]
        a=np.where(valid[:,neighbors],raw[:,neighbors],np.nan)
        means=np.nansum(a,axis=1)/np.maximum(np.isfinite(a).sum(axis=1),1)
        means[~valid[:,j]]=np.nan
        np.testing.assert_allclose(actual[:,j],means.astype(np.float32),equal_nan=True)
    for op,parameters in ((spatial.SEG_SUB,(5,50,32718)),(spatial.SEG_DIFF,(50,32718))):
        recipe=Stack().add(op,parameters);recipe.validate_profile(p)
        result=spatial.grid(recipe,p,np.arange(6),np.arange(count))
        for j in (254,255,256,257,299,300,301):
            if op==spatial.SEG_SUB:
                reference=raw[:,j]-actual[:,j]
            elif j==300:
                reference=np.zeros(6)
            else:
                reference=raw[:,j]-raw[:,j-1]
            np.testing.assert_allclose(result[:,j],reference,equal_nan=True)
    calls=[]
    def check():
        calls.append(1)
        if len(calls)>3:raise Cancelled('cancelled')
    with pytest.raises(Cancelled):spatial.grid(stack,p,np.arange(6),np.arange(count),check=check)

def test_real_airborne_segmented_mean_and_delays(tmp_path):
    import hashlib
    folder=os.getenv('ECHODZPRO_AIR_REFLEX_DIR')
    if not folder: pytest.skip('Real Reflex radar directory not configured')
    original=Path(folder)/'Cipre_T08_162732.00T'; delayed_path=Path(folder)/'CIPRE_T08_162732.99T'
    def digest(path):
        with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
    before=[digest(original),digest(delayed_path)]
    p=read_radar(original,cache_directory=tmp_path).profile
    stack=Stack().add(spatial.SEG_MEAN,(5,50,32718));stack.validate_profile(p)
    cols=np.arange(20,40);rows=np.arange(20,40)
    labels=spatial.navigation_segments(p,50,'EPSG:32718')
    actual=spatial.grid(stack,p,rows,cols)
    expected=np.full_like(actual,np.nan)
    for k,j in enumerate(cols):
        if labels[j]==0:continue
        neighbors=np.arange(max(0,j-2),min(p.shape[1],j+3))
        neighbors=neighbors[labels[neighbors]==labels[j]]
        a=np.where(p.valid_mask[np.ix_(rows,neighbors)],p.amplitudes[np.ix_(rows,neighbors)],np.nan)
        count=np.isfinite(a).sum(axis=1);mean=np.nansum(a,axis=1)/np.maximum(count,1)
        mean[~p.valid_mask[rows,j]]=np.nan
        expected[:,k]=mean.astype(np.float32)
    np.testing.assert_allclose(actual,expected,rtol=1e-6,atol=1e-6,equal_nan=True)
    from echodzpro.radar_products import export_radar
    from echodzpro.radar_segy import read_radar_segy
    q=p.take_traces(range(400)); output=tmp_path/'filtered.sgy'
    expected_full=spatial.grid(stack,q,np.arange(q.shape[0]),np.arange(q.shape[1]))
    # The spatial worker splits this profile at column 256. Independently
    # verify samples on both sides of that block boundary.
    qlabels=spatial.navigation_segments(q,50,'EPSG:32718')
    for j in (254,255,256,257):
        if qlabels[j]==0:continue
        neighbors=np.arange(max(0,j-2),min(q.shape[1],j+3));neighbors=neighbors[qlabels[neighbors]==qlabels[j]]
        a=np.where(q.valid_mask[np.ix_(rows,neighbors)],q.amplitudes[np.ix_(rows,neighbors)],np.nan)
        means=np.nansum(a,axis=1)/np.maximum(np.isfinite(a).sum(axis=1),1)
        means[~q.valid_mask[rows,j]]=np.nan
        np.testing.assert_allclose(expected_full[rows,j],means.astype(np.float32),equal_nan=True)
    export_radar(q,output,stack=stack,source_crs='EPSG:32718')
    restored=read_radar_segy(output)
    np.testing.assert_allclose(np.where(restored.valid_mask,restored.amplitudes,np.nan),expected_full,equal_nan=True)
    np.testing.assert_array_equal(restored.valid_mask,np.isfinite(expected_full))
    assert restored.coordinates.crs=='EPSG:32718'
    np.testing.assert_array_equal(restored.coordinates.x,q.coordinates.x)
    np.testing.assert_array_equal(restored.coordinates.y,q.coordinates.y)
    delayed=read_radar(delayed_path,cache_directory=tmp_path).profile
    with pytest.raises(ValueError,match='per-trace delays'):stack.validate_profile(delayed)
    assert [digest(original),digest(delayed_path)]==before

def test_airborne_segmented_ui_requires_user_gap(tmp_path,qtbot,monkeypatch):
    from echodzpro.projects import Project
    from echodzpro.projects.model import Entry
    from echodzpro.ui.main import MainWindow
    from echodzpro.ui.qt_tiles import TileLayer
    import echodzpro.ui.qt_processing as module
    folder=os.getenv('ECHODZPRO_AIR_REFLEX_DIR')
    if not folder:pytest.skip('Real Reflex radar directory not configured')
    path=Path(folder)/'Cipre_T08_162732.00T'
    p=read_radar(path,cache_directory=tmp_path).profile
    monkeypatch.setattr(TileLayer,'schedule',lambda *args:None)
    w=MainWindow();qtbot.addWidget(w);w.attach_project(Project([Entry.create('air',path,p)]))
    monkeypatch.setattr(w.track_plot,'source_reference',lambda *_:'EPSG:32718')
    w.processing_panel.enable()
    assert w.processing_panel.segmented_actions[spatial.SEG_MEAN].isVisible()
    seen={}
    def form(parent,title,fields,note,validate,**kwargs):
        seen['fields']=fields
        with pytest.raises(ValueError):validate((5,0))
        validate((5,50))
    monkeypatch.setattr(module,'parameters',form)
    w.processing_panel.filter_values(spatial.SEG_MEAN)
    assert seen['fields'][-1][1]==0


def test_segmented_scope_does_not_offer_other_modalities(tmp_path,qtbot,monkeypatch):
    from echodzpro.projects import Project
    from echodzpro.projects.model import Entry
    from echodzpro.ui.main import MainWindow
    from echodzpro.ui.qt_tiles import TileLayer
    from test_airborne_processing_058 import airborne
    from test_segy_delay_model import profile
    air=airborne(np.ones((10,3)))
    seismic=profile(segy_delays_ms=[-7,-5,-3],segy_native_samples=5)
    project=Project([Entry.create('air',tmp_path/'air.dat',air),Entry.create('seismic',tmp_path/'x.seg',seismic)])
    monkeypatch.setattr(TileLayer,'schedule',lambda *args:None)
    w=MainWindow();qtbot.addWidget(w);w.attach_project(project)
    scope=w.processing_panel.scope_options(spatial.SEG_MEAN)
    assert [entry_id for entry_id,_ in scope[1]]==['air']
    assert scope[2]['enabled']
