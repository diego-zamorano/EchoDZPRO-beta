import json
import numpy as np
from PIL import Image
from echodzpro.exports import export_profile_png,export_pair_png,rgba
from echodzpro.processing import Stack,Operation
from echodzpro.ui.viewer import render_frame,geometry
from echodzpro.ui.paired import PairView
from test_rsd_picking import synthetic
from test_paired_hotfix import build


def test_filtered_sonar_export_matches_layer(tmp_path):
    p=synthetic('Traditional'); stack=Stack().add(Operation.SONAR_MEAN,(3,))
    output=tmp_path/'filtered.png'; before=p.amplitudes.copy()
    export_profile_png(p,output,palette_name='Grayscale',display_levels=(0,2000),processing=stack)
    image=Image.open(output); actual=np.asarray(image.convert('RGBA'))
    frame=render_frame(p,geometry(p),max_samples=2048,max_traces=2048,processing=stack)
    np.testing.assert_array_equal(actual,rgba(frame.data,'Grayscale',(0,2000)))
    assert json.loads(image.info['EchoDZPRO'])['processing']==stack.dump()
    np.testing.assert_array_equal(p.amplitudes,before)


def test_filtered_pair_export_retains_independent_sides(tmp_path):
    a,b=build(tmp_path); pair=PairView.create(a,b); stack=Stack().add(Operation.SONAR_MEAN,(3,))
    output=tmp_path/'pair.png'
    export_pair_png(pair,output,palette_name='Grayscale',display_levels=(0,2000),processing=(stack,None))
    image=Image.open(output)
    expected=pair.frame(max_samples=2048,max_traces=2048,processing=(stack,None))
    np.testing.assert_array_equal(np.asarray(image.convert('RGBA')),rgba(expected.data[::-1],'Grayscale',(0,2000)))
    assert json.loads(image.info['EchoDZPRO'])['processing']==[stack.dump(),None]


def test_filtered_pair_cancellation_during_render(tmp_path,monkeypatch):
    import pytest
    import echodzpro.ui.paired as paired
    from echodzpro.readers.io import CancellationToken,Cancelled
    a,b=build(tmp_path);pair=PairView.create(a,b);stack=Stack().add(Operation.SONAR_MEAN,(3,))
    token=CancellationToken(); output=tmp_path/'cancelled.png'
    original=paired.sonar_filtered_samples
    def cancel_during(*args,**kwargs):
        token.cancel()
        return original(*args,**kwargs)
    monkeypatch.setattr(paired,'sonar_filtered_samples',cancel_during)
    with pytest.raises(Cancelled):
        export_pair_png(pair,output,processing=(stack,None),token=token)
    assert not output.exists()


def test_rsd_layer_export_from_processing_panel(tmp_path,qtbot,monkeypatch):
    from PySide6.QtWidgets import QFileDialog,QMessageBox,QProgressBar
    from echodzpro.projects import Entry,Project
    from echodzpro.readers.io import CancellationToken
    from echodzpro.ui.main import MainWindow
    from echodzpro.ui.qt_tiles import TileLayer
    import echodzpro.ui.qt_export as export_ui
    p=synthetic('Traditional');source=tmp_path/'recording.RSD';source.write_bytes(b'fixture')
    project=Project([Entry.create('a',source,p)])
    history=project.processing_history('a')
    history.apply(lambda _:Stack().add(Operation.SONAR_MEAN,(3,)))
    entry=project.entries[0]; layer=entry.processing.layers[0]
    monkeypatch.setattr(TileLayer,'schedule',lambda *args:None)
    w=MainWindow();qtbot.addWidget(w);w.attach_project(project)
    output=tmp_path/'layer.png'
    monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *a,**k:(str(output),'PNG (*.png)'))
    monkeypatch.setattr(QMessageBox,'warning',lambda *a,**k: (_ for _ in ()).throw(AssertionError(str(a))))
    class Immediate:
        def __init__(self,job,parent):self.job=job;self.bar=QProgressBar(parent)
        def execute(self):return self.job(CancellationToken(),lambda *_:None)
        def deleteLater(self):self.bar.deleteLater()
    monkeypatch.setattr(export_ui,'ExportDialog',Immediate)
    w.processing_panel.export_layer(entry,layer.id)
    with Image.open(output) as image:
        assert json.loads(image.info['EchoDZPRO'])['processing']==entry.processing.dump()
    assert source.read_bytes()==b'fixture'


def test_real_sidevu_png_original_and_processed(tmp_path):
    import hashlib,os,pytest
    from pathlib import Path
    from echodzpro.readers.traditional import import_rsd
    name=os.environ.get('ECHODZPRO_TEST_RSD')
    if not name:pytest.skip('Real RSD not configured')
    source=Path(name)
    def digest():
        with source.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
    before=digest();project=import_rsd(source,cache_directory=tmp_path).project
    profiles=[next(e.profile for e in project.entries if e.profile.source.stream==stream).take_traces(range(32))
              for stream in ('rsd:11:2','rsd:13:3')]
    pair=PairView.create(*profiles);stack=Stack().add(Operation.SONAR_MEAN,(3,))
    original=tmp_path/'original.png';filtered=tmp_path/'filtered.png'
    levels=(17200,36325)
    export_pair_png(pair,original,palette_name='Inferno',display_levels=levels)
    export_pair_png(pair,filtered,palette_name='Inferno',display_levels=levels,processing=(stack,stack))
    with Image.open(original) as a,Image.open(filtered) as b:
        x,y=np.asarray(a.convert('RGBA')),np.asarray(b.convert('RGBA'))
        assert x.shape==y.shape and np.array_equal(x[:,:,3],y[:,:,3])
        assert np.any(x[:,:,:3]!=y[:,:,:3])
        assert json.loads(b.info['EchoDZPRO'])['processing']==[stack.dump(),stack.dump()]
    assert digest()==before


def test_processed_side_export_requires_3byte_confirmation(qtbot,monkeypatch):
    from types import SimpleNamespace
    from PySide6.QtWidgets import QDialog,QComboBox,QCheckBox,QDialogButtonBox,QWidget
    from echodzpro.ui.qt_export import _side_export_options
    from test_exports import profile
    p=profile(2); q=profile(3)
    raw=SimpleNamespace(amplitude_unit='raw 3-byte groups (unvalidated sample layout)')
    pair=SimpleNamespace(profiles=(raw,raw))
    window=QWidget();qtbot.addWidget(window);window.session=SimpleNamespace(entries=[])
    def check(dialog):
        dialog.show();qtbot.waitExposed(dialog)
        product=dialog.findChild(QComboBox,'sideExportProduct')
        product.setCurrentText('Acoustic display PNG — processed')
        sides=dialog.findChild(QComboBox,'sideExportSides')
        confirm=next(box for box in dialog.findChildren(QCheckBox) if '3-byte' in box.text())
        ok=dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.Ok)
        assert sides.isEnabled() and sides.currentData()=='both'
        assert confirm.isVisible() and not ok.isEnabled()
        confirm.setChecked(True);assert ok.isEnabled()
        product.setCurrentText('SideVu plan PNG')
        plan=dialog.findChild(QCheckBox,'sidePlanProcessing')
        assert plan.isEnabled() and not plan.isChecked()
        plan.setChecked(True)
        dialog.reject();return dialog.result()
    monkeypatch.setattr(QDialog,'exec',check)
    assert _side_export_options(window,p,pair) is None


def test_processed_plan_keeps_mask_and_records_recipe():
    from echodzpro.exports import project_sidevu,automatic_plan_crs,combine_sidevu_plans
    from test_exports import profile
    p=profile(2); before=p.amplitudes.copy()
    stack=Stack().add(Operation.GAIN,2)
    crs=automatic_plan_crs(p)
    original=project_sidevu(p,target_crs=crs,resolution=1)
    result=project_sidevu(p,target_crs=crs,resolution=1,processing=stack)
    np.testing.assert_array_equal(np.isnan(result.data),np.isnan(original.data))
    np.testing.assert_allclose(result.data,original.data*2,equal_nan=True)
    assert result.info['processing']==stack.dump()
    other=profile(3)
    second=project_sidevu(other,target_crs=crs,resolution=1)
    pair=combine_sidevu_plans((result,second))
    assert pair.info['side_metadata'][0]['processing']==stack.dump()
    assert pair.info['side_metadata'][1]['processing'] is None
    np.testing.assert_array_equal(p.amplitudes,before)


def test_real_processed_plan_gain(tmp_path):
    import os,hashlib,pytest
    from pathlib import Path
    from echodzpro.exports import project_sidevu
    from echodzpro.readers.traditional import import_rsd
    name=os.environ.get('ECHODZPRO_TEST_RSD')
    if not name: pytest.skip('Real RSD not configured')
    path=Path(name)
    def digest():
        with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
    before=digest()
    project=import_rsd(path,cache_directory=tmp_path).project
    p=next(e.profile for e in project.entries if e.profile.source.stream=='rsd:13:3').take_traces(range(2100,2250))
    kwargs=dict(source_crs='EPSG:4326',target_crs='EPSG:32718',resolution=2)
    original=project_sidevu(p,**kwargs)
    stack=Stack().add(Operation.GAIN,2)
    filtered=project_sidevu(p,processing=stack,**kwargs)
    np.testing.assert_array_equal(np.isnan(filtered.data),np.isnan(original.data))
    np.testing.assert_allclose(filtered.data,original.data*2,equal_nan=True)
    assert filtered.info['processing']==stack.dump() and digest()==before


def test_side_export_default_names_identify_processing(qtbot,monkeypatch):
    from PySide6.QtWidgets import QDialog,QComboBox,QCheckBox,QFileDialog
    from echodzpro.ui.main import MainWindow
    from echodzpro.ui.qt_export import export_active
    from echodzpro.projects import Entry,Project
    from test_exports import profile
    p,q=profile(2),profile(3)
    window=MainWindow();qtbot.addWidget(window,before_close_func=lambda w:setattr(w,'_dirty',False))
    window.attach_project(Project([Entry.create('p','line.rsd',p),Entry.create('s','line.rsd',q)]))
    choices=[('Acoustic display PNG — original',False,'_original.png'),
             ('Acoustic display PNG — processed',False,'_filtered.png'),
             ('SideVu plan PNG',True,'_plan_filtered.png')]
    seen=[]
    def execute(dialog):
        product,processed,_=choices[len(seen)]
        dialog.findChild(QComboBox,'sideExportProduct').setCurrentText(product)
        dialog.findChild(QCheckBox,'sidePlanProcessing').setChecked(processed)
        dialog.accept();return dialog.result()
    def save(_parent,_title,suggested,_filter):
        seen.append(suggested);return ('','')
    monkeypatch.setattr(QDialog,'exec',execute)
    monkeypatch.setattr(QFileDialog,'getSaveFileName',save)
    for _,_,suffix in choices:
        export_active(window)
        assert seen[-1].endswith(suffix)
