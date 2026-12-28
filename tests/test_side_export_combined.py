import io,json,zipfile
import numpy as np
import pytest
from PIL import Image
from echodzpro.exports import project_sidevu,combine_sidevu_plans,export_pair_png,export_plan,automatic_plan_crs
from echodzpro.ui.paired import PairView
from test_exports import profile


def test_combined_sidevu_plan_and_kmz(tmp_path):
    port,starboard=profile(2),profile(3)
    original=[p.amplitudes.tobytes() for p in (port,starboard)]
    target=automatic_plan_crs(port)
    plans=[project_sidevu(p,target_crs=target,resolution=1) for p in (port,starboard)]
    combined=combine_sidevu_plans(plans)
    assert combined.info['streams']==[port.source.stream,starboard.source.stream]
    assert np.isfinite(combined.data).sum() >= max(np.isfinite(x.data).sum() for x in plans)
    with zipfile.ZipFile(export_plan(combined,tmp_path/'pair.kmz')) as z:
        assert z.testzip() is None
        assert len(json.loads(z.read('metadata.json'))['streams'])==2
        assert np.asarray(Image.open(io.BytesIO(z.read('plan.png'))))[:,:,3].max()==255
    assert original==[p.amplitudes.tobytes() for p in (port,starboard)]


def test_combined_sidevu_image_preserves_both_sides(tmp_path):
    pair=PairView.create(profile(2),profile(3))
    with Image.open(export_pair_png(pair,tmp_path/'pair.png')) as im:
        info=json.loads(im.info['EchoDZPRO'])
        assert len(info['streams'])==2
        assert im.width>0 and im.height>0 and im.mode=='RGBA'


def test_automatic_projection_requires_evidence():
    assert automatic_plan_crs(profile(2)).to_epsg()==32618
    with pytest.raises(ValueError,match='Source CRS unknown'):
        automatic_plan_crs(profile(2,crs=None))


def test_missing_source_reference_cancellation(monkeypatch):
    from types import SimpleNamespace
    from echodzpro.readers.io import Cancelled
    from echodzpro.ui import qt_export,coordinate_settings
    monkeypatch.setattr(qt_export,'_export_source_reference',lambda window,p:None)
    monkeypatch.setattr(coordinate_settings,'choose_named_crs',lambda *a,**k:(None,False))
    with pytest.raises(Cancelled):qt_export._crs(SimpleNamespace(),profile(2,crs=None))


@pytest.mark.parametrize('individual',[False,True])
def test_gui_combined_kmz_uses_automatic_projection(qtbot,monkeypatch,tmp_path,individual):
    from PySide6.QtWidgets import QInputDialog,QFileDialog,QDialog,QComboBox,QDoubleSpinBox
    from echodzpro.projects import Entry,Project
    from echodzpro.ui.main import MainWindow
    from echodzpro.ui.qt_export import export_active
    p,q=profile(2),profile(3)
    window=MainWindow(); qtbot.addWidget(window,before_close_func=lambda w:setattr(w,'_dirty',False))
    window.attach_project(Project([Entry.create('p','line.rsd',p),Entry.create('s','line.rsd',q)]))
    if individual:window.actions['individual_sidevu'].trigger()
    assert (window.plot.pair is None)==individual
    seen=[]; original=QDialog.exec
    def execute(dialog):
        if dialog.windowTitle()!='Export SideVu':return original(dialog)
        seen.append('one options dialog')
        assert dialog.findChild(QComboBox,'sideExportSides').currentData()=='both'
        dialog.findChild(QComboBox,'sideExportProduct').setCurrentText('SideVu plan KMZ')
        dialog.findChild(QDoubleSpinBox).setValue(1.)
        dialog.accept();return dialog.result()
    monkeypatch.setattr(QDialog,'exec',execute)
    monkeypatch.setattr(QInputDialog,'getItem',lambda *a,**k: (_ for _ in ()).throw(AssertionError('Unexpected selection')))
    monkeypatch.setattr(QInputDialog,'getText',lambda *a,**k: (_ for _ in ()).throw(AssertionError('Unexpected CRS input')))
    out=tmp_path/'both.kmz'
    monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *a,**k:(str(out),'KMZ (*.kmz)'))
    export_active(window)
    assert out.exists(),window.statusBar().currentMessage()
    assert seen==['one options dialog']
    with zipfile.ZipFile(out) as z:
        assert len(json.loads(z.read('metadata.json'))['streams'])==2


@pytest.mark.parametrize('source_kind',['current','file'])
def test_gui_sidevu_export_uses_chosen_horizon(qtbot,monkeypatch,tmp_path,source_kind):
    from dataclasses import replace
    from PySide6.QtWidgets import QDialog,QComboBox,QDoubleSpinBox,QFileDialog
    from echodzpro.projects import Entry,Project
    from echodzpro.picking import PickingCatalog,Pick
    from echodzpro.picking.files import save_picking
    from echodzpro.ui.main import MainWindow
    from echodzpro.ui.qt_export import export_active
    p,q,down=profile(2),profile(3),profile(1)
    catalog=PickingCatalog(down).add('Lake bottom').edit(2,[(down.key_at(i),Pick(2)) for i in range(5)])
    entry=replace(Entry.create('down','line.rsd',down),catalog=catalog)
    pick=tmp_path/'bottom.epick';save_picking(catalog,pick,horizon_id=2)
    window=MainWindow();qtbot.addWidget(window,before_close_func=lambda w:setattr(w,'_dirty',False))
    window.attach_project(Project([Entry.create('p','line.rsd',p),Entry.create('s','line.rsd',q),entry]))
    original=QDialog.exec
    def execute(dialog):
        if dialog.windowTitle()!='Export SideVu':return original(dialog)
        dialog.findChild(QComboBox,'sideExportProduct').setCurrentText('SideVu plan KMZ')
        choice=dialog.findChild(QComboBox,'sideExportBottom')
        index=next(i for i in range(choice.count()) if ('Choose picking file' if source_kind=='file' else 'Current — P2') in choice.itemText(i))
        choice.setCurrentIndex(index);dialog.findChild(QDoubleSpinBox).setValue(1.)
        dialog.accept();return dialog.result()
    monkeypatch.setattr(QDialog,'exec',execute)
    monkeypatch.setattr(QFileDialog,'getOpenFileName',lambda *args:(str(pick),''))
    out=tmp_path/f'{source_kind}.kmz'
    monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *args:(str(out),''))
    export_active(window)
    assert out.exists(),window.statusBar().currentMessage()
    with zipfile.ZipFile(out) as z:
        info=json.loads(z.read('metadata.json'))
        assert info['depth_horizon_id']==2 and info['depth_horizon_name']=='Lake bottom'
