import numpy as np
import pytest
from echodzpro.domain import Axis,Modality,Profile,SourceIdentity
from echodzpro.processing import Stack,Operation
from echodzpro.trace_range import TraceRange
from echodzpro.filters1d import sample_rate


def profile(radar=False):
    n=256; nt=6; fs=80e6 if radar else 8000.
    t=np.arange(n)/fs
    data=np.stack([np.sin(2*np.pi*(5e6 if radar else 500)*t+i*.2)+.4*np.sin(2*np.pi*(25e6 if radar else 2000)*t) for i in range(nt)],axis=1).astype('f4')
    mask=np.ones_like(data,dtype=bool);mask[3:7,2]=False
    return Profile(source=SourceIdentity('a'*64,'gpr:txt' if radar else 'bubbles:txt'),
        modality=Modality.GPR if radar else Modality.SEISMICS,amplitudes=data,valid_mask=mask,
        record_ids=np.array([11,12,31,8,9,101]),amplitude_unit='counts',
        sample_axes=[Axis('two_way_time',t*(1e9 if radar else 1e3),'ns' if radar else 'ms')])


@pytest.mark.parametrize('radar',[False,True])
def test_local_filter_affects_only_selected_original_records_and_preserves_nodata(radar):
    p=profile(radar);r=TraceRange.capture(p,2,4)
    op=Operation.RADAR_SHARED_FFT_BP if radar else Operation.FFT_BP
    value=(2.,12.,10.) if radar else (100.,700.,10.)
    limited=Stack().add(op,value,trace_range=r);full=Stack().add(op,value)
    limited.validate_profile(p)
    args={'fs':sample_rate(p),'records':p.record_ids,'profile':p}
    actual=limited.evaluate(p.amplitudes,p.valid_mask,**args)
    filtered=full.evaluate(p.amplitudes,p.valid_mask,**args)
    original=np.where(p.valid_mask,p.amplitudes,np.nan)
    np.testing.assert_array_equal(actual[:,[0,4,5]],original[:,[0,4,5]])
    np.testing.assert_allclose(actual[:,1:4],filtered[:,1:4],equal_nan=True)
    assert np.isnan(actual[3:7,2]).all()
    assert limited.full_trace
    restored=Stack.load(limited.dump());restored.validate_profile(p)
    np.testing.assert_allclose(restored.evaluate(p.amplitudes,p.valid_mask,**args),actual,equal_nan=True)


def test_source_order_binding_and_unsupported_operations_rejected():
    p=profile();r=TraceRange.capture(p,2,4)
    stack=Stack().add(Operation.GAIN,2.,trace_range=r)
    swapped=Profile(source=p.source,modality=p.modality,amplitudes=p.amplitudes[:,::-1],valid_mask=p.valid_mask[:,::-1],record_ids=p.record_ids[::-1],amplitude_unit=p.amplitude_unit,sample_axes=p.sample_axes)
    with pytest.raises(ValueError,match='order changed'):stack.validate_profile(swapped)
    assert Stack().add(Operation.RMS_MUTE,(1.,2.,10.,1.),trace_range=r).layers[0].trace_range==r
    with pytest.raises(ValueError,match='source-specific'):Stack().paste(stack)
    with pytest.raises(ValueError,match='source profile'):stack.evaluate(p.amplitudes,p.valid_mask,records=p.record_ids)


def test_local_filter_plus_spatial_grid_preserves_context():
    from echodzpro.spatial import grid
    p=profile();r=TraceRange.capture(p,2,4)
    stack=Stack().add(Operation.FFT_BP,(100.,700.,10.),trace_range=r).add(Operation.RUNNING,(3.,))
    stack.validate_profile(p)
    expected=stack.evaluate(p.amplitudes,p.valid_mask,fs=sample_rate(p),records=p.record_ids,profile=p,offset=0,total=p.shape[1])
    actual=grid(stack,p,np.arange(p.shape[0]),np.arange(p.shape[1]))
    np.testing.assert_allclose(actual,expected,equal_nan=True)

def test_range_layer_real_view_export_and_undo_redo(qtbot,tmp_path,monkeypatch):
    from echodzpro.projects import Project,save_project
    from echodzpro.readers.rsd_project import import_recording,reopen_rsd
    from echodzpro.segy_export import export_segy
    from echodzpro.ui.main import MainWindow
    from echodzpro.ui.qt_tiles import TileLayer
    from echodzpro.ui.qt_filter_trace_range import TraceRangeSelection
    from echodzpro.ui.viewer import geometry,sample_grid
    from test_merge_026 import file
    entry=file(tmp_path,'source.txt',1,30);before=entry.path.read_bytes()
    monkeypatch.setattr(TileLayer,'schedule',lambda *args:None)
    w=MainWindow();qtbot.addWidget(w,before_close_func=lambda x:setattr(x,'_dirty',False))
    w.attach_project(Project([entry]));w.show()
    selection=TraceRangeSelection.capture(w.session.active,2,3)
    publish=w.processing_panel._publisher(Operation.FFT_BP,None)
    publish((100.,700.,10.),selection)
    stack=w.session.active.processing
    assert stack.layers[0].trace_range.first==2 and stack.layers[0].trace_range.last==3
    assert 'traces 2–3' in w.processing_panel.layer_label(stack.layers[0])
    p=entry.profile;si=np.arange(p.shape[0]);ti=np.arange(p.shape[1])
    shown=sample_grid(p,geometry(p),si,ti,processing=stack)
    np.testing.assert_allclose(shown[:,[0,3]],p.amplitudes[:,[0,3]],equal_nan=True)
    assert not np.allclose(shown[:,1:3],p.amplitudes[:,1:3])
    project_file=save_project(w.session.project,tmp_path/'p.echo')
    reopened=reopen_rsd(project_file,mixed=True).project.entries[0]
    assert reopened.processing.layers[0].trace_range==stack.layers[0].trace_range
    output=tmp_path/'out.sgy';export_segy(p,output,stack=stack,source_crs='EPSG:4326')
    reread=import_recording(output).project.entries[0].profile
    np.testing.assert_allclose(reread.amplitudes,shown,atol=1e-6,equal_nan=True)
    w._history_step('undo');assert not w.session.active.processing.layers
    w._history_step('redo');assert w.session.active.processing.layers[0].trace_range is not None
    assert entry.path.read_bytes()==before


def test_range_dialog_repeated_apply_reuses_layer_and_scope_change(qtbot,tmp_path,monkeypatch):
    from echodzpro.projects import Project
    from echodzpro.ui.main import MainWindow
    from echodzpro.ui.qt_tiles import TileLayer
    from echodzpro.ui.qt_filter_trace_range import TraceRangeSelection
    from test_merge_026 import file
    entry=file(tmp_path,'source.txt',1,30);monkeypatch.setattr(TileLayer,'schedule',lambda *args:None)
    w=MainWindow();qtbot.addWidget(w,before_close_func=lambda x:setattr(x,'_dirty',False));w.attach_project(Project([entry]));w.show()
    publish=w.processing_panel._publisher(Operation.FFT_BP,None)
    publish((100.,700.,10.),TraceRangeSelection.capture(w.session.active,1,2))
    publish((150.,700.,10.),TraceRangeSelection.capture(w.session.active,2,3))
    stack=w.session.active.processing
    assert len(stack.layers)==1 and stack.layers[0].trace_range.first==2
    publish((150.,700.,10.),(entry.id,))
    stack=w.session.active.processing
    assert len(stack.layers)==1 and stack.layers[0].trace_range is None

@pytest.mark.skipif(not __import__('os').getenv('ECHODZPRO_BALANCE_SGY'),reason='Real Todos los Santos SEG-Y not configured')
def test_real_seismic_trace_range_and_3d_detail(tmp_path):
    import os,hashlib,base64,zlib
    from pathlib import Path
    from dataclasses import replace
    from echodzpro.readers.rsd_project import import_recording
    from echodzpro.spatial import grid
    from echodzpro.scene3d.detail_tiles import prepare_detail_tile
    path=Path(os.environ['ECHODZPRO_BALANCE_SGY'])
    def digest():
        with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
    before=digest();entry=import_recording(path,cache_directory=tmp_path).project.entries[0];p=entry.profile
    selected=TraceRange.capture(p,5001,5050);stack=Stack().add(Operation.FFT_BP,(100.,700.,10.),trace_range=selected)
    stack.validate_profile(p); cols=np.array([4999,5000,5049,5050]);rows=np.arange(100,200)
    result=grid(stack,p,rows,cols)
    np.testing.assert_allclose(result[:,[0,3]],p.amplitudes[np.ix_(rows,cols[[0,3]])],equal_nan=True)
    assert not np.allclose(result[:,1],p.amplitudes[rows,5000])
    # Build a real 3D detail tile spanning both the untouched and filtered region.
    pos=np.flatnonzero(p.coordinates.horizontal_valid);cuts=np.flatnonzero(np.diff(pos)>1)+1;starts=np.r_[0,cuts];ends=np.r_[cuts,len(pos)]
    track={'entry_id':entry.id,'positions':pos.tolist(),'segments':[[int(a),int(b)] for a,b in zip(starts,ends) if b-a>=2]}
    request={'id':'range_test','entry_id':entry.id,'layer':'PROCESSED','rows':[100,199],'traces':[4999,5050],'width':52,'height':100}
    tile=prepare_detail_tile(replace(entry,processing=stack),track,request,scale=1000.)
    pixels=np.frombuffer(zlib.decompress(base64.b64decode(tile['data'])),dtype='<f2').reshape(tile['height'],tile['width']).astype(float)*tile['scale']
    expected=grid(stack,p,np.arange(tile['rows'][0],tile['rows'][1]+1,tile['rows'][2]),np.arange(tile['traces'][0],tile['traces'][1]+1,tile['traces'][2]))
    good=np.isfinite(pixels)&np.isfinite(expected);assert good.any()
    np.testing.assert_allclose(pixels[good],expected[good],rtol=.001,atol=.5)
    assert digest()==before

@pytest.mark.parametrize('op,params',[
    (Operation.RUNNING,(3.,)),(Operation.STACK,(3.,)),(Operation.SUBTRACT,(3.,)),
    (Operation.DIFFERENCE,()),(Operation.AVG,(1.,3.)),(Operation.MED,(1.,3.)),
    (Operation.STRIPE,(3.,5.)),(Operation.BACKGROUND,()),(Operation.TAPER,(1.,2.))])
def test_spatial_range_matches_full_context_then_mix(op,params):
    from echodzpro.spatial import grid
    p=profile();r=TraceRange.capture(p,2,4)
    full=Stack().add(op,params);limited=Stack().add(op,params,trace_range=r)
    full.validate_profile(p);limited.validate_profile(p)
    rows=np.arange(p.shape[0]);cols=np.arange(p.shape[1])
    expected=grid(full,p,rows,cols);actual=grid(limited,p,rows,cols)
    np.testing.assert_allclose(actual[:,1:4],expected[:,1:4],equal_nan=True)
    np.testing.assert_array_equal(actual[:,[0,4,5]],np.where(p.valid_mask[:,[0,4,5]],p.amplitudes[:,[0,4,5]],np.nan))


def test_radar_spatial_range_uses_full_grid_before_mix():
    p=profile(True);r=TraceRange.capture(p,2,4);op=Operation.RADAR_SHARED_RUNNING
    full=Stack().add(op,(3.,));limited=Stack().add(op,(3.,),trace_range=r)
    full.validate_profile(p);limited.validate_profile(p)
    args={'fs':sample_rate(p),'records':p.record_ids,'profile':p}
    expected=full.evaluate(p.amplitudes,p.valid_mask,**args);actual=limited.evaluate(p.amplitudes,p.valid_mask,**args)
    np.testing.assert_allclose(actual[:,1:4],expected[:,1:4],equal_nan=True)
    np.testing.assert_array_equal(actual[:,[0,4,5]],np.where(p.valid_mask[:,[0,4,5]],p.amplitudes[:,[0,4,5]],np.nan))


@pytest.mark.parametrize('mode',['Traditional','ClearVu'])
def test_rsd_trace_range_filters_full_native_ping_and_keeps_other_pings(mode):
    from echodzpro.ui.viewer import geometry,render_frame
    from test_rsd_picking import synthetic
    p=synthetic(mode);assert p.shape[1]>=2
    chosen=TraceRange.capture(p,1,1)
    stack=Stack().add(Operation.SONAR_MEAN,(3,),trace_range=chosen);stack.validate_profile(p)
    full=Stack().add(Operation.SONAR_MEAN,(3,))
    before=render_frame(p,geometry(p)); after=render_frame(p,geometry(p),processing=stack)
    reference=render_frame(p,geometry(p),processing=full)
    np.testing.assert_allclose(after.data[:,0],reference.data[:,0],equal_nan=True)
    np.testing.assert_allclose(after.data[:,1:],before.data[:,1:],equal_nan=True)

def test_fixed_mute_range_matches_full_mute_and_preserves_other_columns():
    from echodzpro.horizon_layers import Frozen
    p=profile();selected=TraceRange.capture(p,2,4);value=Frozen.capture_fixed(p,10.,shape='direct')
    partial=Stack().add(Operation.BELOW,value,trace_range=selected);full=Stack().add(Operation.BELOW,value)
    partial.validate_profile(p);args={'fs':sample_rate(p),'records':p.record_ids,'profile':p}
    actual=partial.evaluate(p.amplitudes,p.valid_mask,**args);expected=full.evaluate(p.amplitudes,p.valid_mask,**args)
    np.testing.assert_equal(actual[:,1:4],expected[:,1:4])
    np.testing.assert_equal(actual[:,[0,4,5]],np.where(p.valid_mask[:,[0,4,5]],p.amplitudes[:,[0,4,5]],np.nan))


def test_range_dialog_on_mute_below_creates_source_bound_layer(qtbot,tmp_path,monkeypatch):
    from PySide6.QtWidgets import QDialog,QDialogButtonBox,QComboBox,QSpinBox
    from echodzpro.projects import Project
    from echodzpro.ui.main import MainWindow
    from echodzpro.ui.qt_tiles import TileLayer
    from test_merge_026 import file
    entry=file(tmp_path,'source.txt',1,30);monkeypatch.setattr(TileLayer,'schedule',lambda *args:None)
    w=MainWindow();qtbot.addWidget(w,before_close_func=lambda x:setattr(x,'_dirty',False));w.attach_project(Project([entry]));w.show()
    def run(dialog):
        scope=dialog.findChild(QComboBox,'filterApplyScope');assert scope is not None
        scope.setCurrentIndex(3)
        dialog.findChild(QSpinBox,'filterTraceFirst').setValue(2)
        dialog.findChild(QSpinBox,'filterTraceLast').setValue(3)
        dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Apply).click()
        return 0
    monkeypatch.setattr(QDialog,'exec',run)
    w.processing_panel.configure_mute_below()
    stack=w.session.active.processing
    assert len(stack.layers)==1 and stack.layers[0].trace_range.first==2 and stack.layers[0].trace_range.last==3

def test_sidevu_paired_range_preserves_other_pings_and_opposite_channel(tmp_path):
    from echodzpro.ui.paired import PairView
    from test_paired_hotfix import build
    a,b=build(tmp_path);pair=PairView.create(a,b)
    selected=TraceRange.capture(a,1,1)
    partial=Stack().add(Operation.SONAR_MEAN,(3,),trace_range=selected);partial.validate_profile(a)
    full=Stack().add(Operation.SONAR_MEAN,(3,))
    base=pair.frame();after=pair.frame(processing=(partial,None));ref=pair.frame(processing=(full,None))
    x=pair.geometry.x.coordinate(after.sample_indices);left=x<0;right=~left
    np.testing.assert_equal(after.data[:,right],base.data[:,right])
    for i,row in enumerate(after.trace_indices):
        j=pair.rows[row,0]
        np.testing.assert_allclose(after.data[i,left],ref.data[i,left] if j==0 else base.data[i,left],equal_nan=True)

@pytest.mark.parametrize('operation',[Operation.DIFFRACTION,Operation.KIRCHHOFF])
def test_seismic_migration_range_computes_full_aperture_then_preserves_outside(operation):
    from echodzpro.spatial import grid
    from test_viewer import profile as seismic_profile
    p=seismic_profile(shape=(96,40));selected=TraceRange.capture(p,12,25)
    params=(1500.,3.,2.,0.,0.,45.,1.,.5)
    full=Stack().add(Operation.GAIN,2.).add(operation,params)
    partial=Stack().add(Operation.GAIN,2.).add(operation,params,trace_range=selected)
    for s in (full,partial):s.validate_profile(p)
    rows=np.arange(96);cols=np.arange(40)
    expected=grid(full,p,rows,cols);actual=grid(partial,p,rows,cols)
    upstream=2*np.where(p.valid_mask,p.amplitudes,np.nan)
    np.testing.assert_allclose(actual[:,11:25],expected[:,11:25],equal_nan=True)
    np.testing.assert_allclose(actual[:,:11],upstream[:,:11],equal_nan=True)
    np.testing.assert_allclose(actual[:,25:],upstream[:,25:],equal_nan=True)
    # Sparse zoom and post-migration filters use the same protected scope.
    sparse=np.array([0,11,17,24,25,39])
    np.testing.assert_allclose(grid(partial,p,rows[::5],sparse),actual[::5,sparse],equal_nan=True)

def test_gpr_migration_range_uses_full_aperture_and_preserves_outside():
    from test_gpr_migration import acquisition
    from echodzpro.ui.viewer import geometry,sample_grid
    p,params,*_=acquisition();selected=TraceRange.capture(p,20,35)
    full=Stack().add(Operation.GPR_MIGRATION,params)
    partial=Stack().add(Operation.GPR_MIGRATION,params,trace_range=selected)
    full.validate_profile(p);partial.validate_profile(p)
    args={'records':p.record_ids,'profile':p}
    expected=full.evaluate(p.amplitudes,p.valid_mask,**args)
    actual=partial.evaluate(p.amplitudes,p.valid_mask,**args)
    np.testing.assert_allclose(actual[:,19:35],expected[:,19:35],equal_nan=True)
    original=np.where(p.valid_mask,p.amplitudes,np.nan)
    np.testing.assert_equal(actual[:,:19],original[:,:19]);np.testing.assert_equal(actual[:,35:],original[:,35:])
    rows=np.arange(0,450,20);cols=np.array([0,19,34,35,64])
    np.testing.assert_allclose(sample_grid(p,geometry(p),rows,cols,partial),actual[np.ix_(rows,cols)],equal_nan=True)

def test_airborne_migration_range_uses_full_aperture_and_preserves_outside():
    from echodzpro.picking import Pick,PickingCatalog
    from echodzpro.airborne_recipe import AirborneMigration
    from test_airborne_migration import profile as airborne_profile
    p,surface,_=airborne_profile()
    catalog=PickingCatalog(p).edit(1,[(p.key_at(j),Pick.for_profile(p,float(surface[j]))) for j in range(p.shape[1])])
    recipe=AirborneMigration.capture(catalog,1,.168,15.,8.,2.,0.,0)
    selected=TraceRange.capture(p,5,12)
    full=Stack().add(Operation.AIRBORNE_MIGRATION,recipe);partial=Stack().add(Operation.AIRBORNE_MIGRATION,recipe,trace_range=selected)
    for s in (full,partial):s.validate_profile(p)
    args={'records':p.record_ids,'profile':p}
    expected=full.evaluate(p.amplitudes,p.valid_mask,**args);actual=partial.evaluate(p.amplitudes,p.valid_mask,**args)
    np.testing.assert_allclose(actual[:,4:12],expected[:,4:12],equal_nan=True)
    original=np.where(p.valid_mask,p.amplitudes,np.nan)
    np.testing.assert_equal(actual[:,:4],original[:,:4]);np.testing.assert_equal(actual[:,12:],original[:,12:])

def test_sidevu_plan_range_matches_independent_preprocessed_source():
    from echodzpro.exports import project_sidevu
    from echodzpro.ui.sidevu import display_counts
    from test_exports import profile as side_profile
    p=side_profile();selected=TraceRange.capture(p,2,4)
    partial=Stack().add(Operation.SONAR_MEAN,(3,),trace_range=selected)
    plan=project_sidevu(p,target_crs='EPSG:32618',resolution=1,processing=partial)
    raw=display_counts(p,np.arange(p.shape[0])[:,None],np.arange(p.shape[1]))
    expected=Stack().add(Operation.SONAR_MEAN,(3,)).evaluate(raw,p.valid_mask)
    combined=np.asarray(raw,dtype=float);combined[:,1:4]=expected[:,1:4]
    derived=Profile(source=p.source,modality=p.modality,amplitudes=combined,valid_mask=p.valid_mask,
        record_ids=p.record_ids,amplitude_unit=p.amplitude_unit,sample_axes=p.sample_axes,
        trace_axes=p.trace_axes,coordinates=p.coordinates,ping_depth=p.ping_depth)
    reference=project_sidevu(derived,target_crs='EPSG:32618',resolution=1)
    np.testing.assert_allclose(plan.data,reference.data,equal_nan=True)
    assert plan.transform==reference.transform
