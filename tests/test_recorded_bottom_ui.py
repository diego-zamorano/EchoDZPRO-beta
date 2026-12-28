from echodzpro.picking.catalog import Pick, Provenance
from echodzpro.projects import Entry, Project
from test_rsd_picking import synthetic


def test_recorded_bottom_menu_load_edit_undo_and_visibility(qtbot):
    from echodzpro.ui.main import MainWindow
    p = synthetic()
    w = MainWindow()
    qtbot.addWidget(w, before_close_func=lambda window: setattr(window, '_dirty', False))
    w.attach_project(Project([Entry.create('rsd', 'recording.rsd', p)]))
    action = w.actions['load_automatic_picking']
    assert action.isVisible() and action.isEnabled()
    action.trigger()
    h = w.session.active.catalog.get(1)
    assert len(h.picks) == 7
    assert w.horizon_selector.currentText() == 'Automatic picking'
    assert all(v.provenance is Provenance.IMPORTED for v in h.picks.values())
    key = p.key_at(0)
    w._commit_picks(((key, Pick(2.5)),), 'Manual edit', w._picking_context())
    action.trigger()
    assert w.session.active.catalog.get(1).picks[key].value == 2.5
    w.actions['undo'].trigger()
    assert w.session.active.catalog.get(1).picks[key].value == 3.
    w.actions['undo'].trigger()
    assert not w.session.active.catalog.get(1).picks
    w._dirty = False
    w.open_demo()
    assert not action.isEnabled()  # synthetic demo has no recorded depths
    w.profiles.setCurrentRow(4)
    assert not action.isVisible()  # seismic


def test_recorded_bottom_eraser_and_clear_are_undoable(qtbot):
    from echodzpro.ui.main import MainWindow
    from PySide6.QtCore import QPointF,Qt
    p=synthetic();w=MainWindow()
    qtbot.addWidget(w,before_close_func=lambda window:setattr(window,'_dirty',False))
    w.resize(1200,740);w.show()
    w.attach_project(Project([Entry.create('rsd','recording.rsd',p)]))
    w.actions['load_automatic_picking'].trigger()
    w.plot._set_range(((0.,6.),(0.,5.)))
    w.actions['pick_gap'].trigger()
    xy=w.plot.mapFromScene(w.plot.getViewBox().mapViewToScene(QPointF(3.,3.)))
    qtbot.mouseClick(w.plot.viewport(),Qt.MouseButton.LeftButton,pos=xy)
    assert p.key_at(3) not in w.session.selected_horizon.picks
    w.actions['undo'].trigger()
    assert p.key_at(3) in w.session.selected_horizon.picks
    w.actions['clear_picking'].trigger()
    assert not w.session.selected_horizon.picks
    w.actions['undo'].trigger()
    assert len(w.session.selected_horizon.picks)==7


def test_automatic_save_default_and_loaded_filename(qtbot,tmp_path,monkeypatch):
    from echodzpro.ui.main import MainWindow
    from PySide6.QtWidgets import QFileDialog
    p=synthetic();w=MainWindow()
    qtbot.addWidget(w,before_close_func=lambda window:setattr(window,'_dirty',False))
    w.attach_project(Project([Entry.create('rsd','recording.rsd',p)]))
    w.actions['load_automatic_picking'].trigger()
    saved=tmp_path/'chosen.epick';suggestions=[]
    def save_dialog(parent,title,suggested,filters):
        suggestions.append(suggested);return str(saved),'Active horizon (*.epick)'
    monkeypatch.setattr(QFileDialog,'getSaveFileName',save_dialog)
    w.save_picking();assert suggestions==['recording_P1.epick'] and saved.exists()
    w.clear_active_picking();assert not w.session.selected_horizon.picks
    monkeypatch.setattr(QFileDialog,'getOpenFileName',lambda *args:(str(saved),''))
    w.load_picking()
    assert w.horizon_selector.currentText()=='chosen.epick'
    assert len(w.session.selected_horizon.picks)==7


def test_real_recorded_bottom_can_be_erased_and_undone(qtbot,tmp_path):
    import os,hashlib,pytest,ctypes
    from pathlib import Path
    from PySide6.QtCore import QPointF,Qt
    from echodzpro.ui.main import MainWindow
    from echodzpro.readers.traditional import import_rsd
    name=os.environ.get('ECHODZPRO_TEST_RSD')
    if not name:pytest.skip('Real RSD not configured')
    path=Path(name)
    def digest():
        with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
    original=digest()
    project=import_rsd(path,cache_directory=tmp_path).project
    entry=next(e for e in project.entries if str(e.profile.modality)=='Traditional')
    w=MainWindow();qtbot.addWidget(w,before_close_func=lambda x:setattr(x,'_dirty',False))
    w.resize(1200,740);w.show();w.attach_project(Project([entry]))
    def rss():
        from ctypes import wintypes
        class Counters(ctypes.Structure):
            _fields_=[('cb',wintypes.DWORD),('faults',wintypes.DWORD)]+[(key,ctypes.c_size_t) for key in (
                'peak','working','paged_peak','paged','nonpaged_peak','nonpaged','pagefile','pagefile_peak')]
        counters=Counters();counters.cb=ctypes.sizeof(counters)
        kernel=ctypes.windll.kernel32;kernel.GetCurrentProcess.restype=wintypes.HANDLE
        get_info=ctypes.windll.psapi.GetProcessMemoryInfo
        get_info.argtypes=(wintypes.HANDLE,ctypes.POINTER(Counters),wintypes.DWORD)
        if not get_info(kernel.GetCurrentProcess(),ctypes.byref(counters),counters.cb):
            raise OSError('Unable to read process working set')
        return counters.working
    mem_before=rss()
    w.actions['load_automatic_picking'].trigger()
    mem_loaded=rss()
    h=w.session.selected_horizon
    assert h.name=='Automatic picking' and h.picks
    key=list(h.picks)[len(h.picks)//2];pick=h.picks[key];j=entry.profile.position_of(key)
    x=float(w.plot.display_geometry.x.coordinate(j));y=pick.value
    w.plot._set_range(((x-10,x+10),(max(0.,y-2),y+2)))
    assert w.actions['pick_gap'].isEnabled(), (repr(w.plot.display_geometry),repr(w._picking_context()),w.statusBar().currentMessage())
    w.actions['pick_gap'].trigger()
    assert w.plot.picking_tool.mode=='gap', (w.statusBar().currentMessage(),repr(w._picking_context()))
    xy=w.plot.mapFromScene(w.plot.getViewBox().mapViewToScene(QPointF(x,y)))
    qtbot.mouseClick(w.plot.viewport(),Qt.MouseButton.LeftButton,pos=xy)
    assert key not in w.session.selected_horizon.picks, w.statusBar().currentMessage()
    w.actions['undo'].trigger();assert key in w.session.selected_horizon.picks
    from echodzpro.picking.rsd import native_pick
    sample=round(entry.profile.ping_depth.sample_position(j,pick.value))
    replacement=None
    for i in (sample+3,sample-3,sample+1,sample-1):
        try:
            if i>=0:
                _,candidate=native_pick(entry.profile,j,i)
                if abs(candidate.value-pick.value)>1e-5:replacement=candidate;break
        except ValueError:pass
    assert replacement is not None
    history=w.session.project.history();old_limit=history._max_bytes
    history._max_bytes=64*1024**2
    before=history.current
    with pytest.raises(ValueError,match='history budget'):
        history.apply('Confirm previous limit',lambda c:c.edit_bottom(((key,replacement),)))
    assert history.current is before
    history._max_bytes=old_limit
    w.plot._set_range(((x-10,x+10),(max(0.,y-2),max(y,replacement.value)+2)))
    w.actions['pick_manual'].trigger();w.plot.picking_tool.select(x,replacement.value)
    assert w.plot.picking_tool.accept()
    assert w.session.selected_horizon.picks[key].value==pytest.approx(replacement.value)
    other=next(k for k in h.picks if entry.profile.position_of(k)==j+1)
    old_other=h.picks[other]
    for i in (sample+5,sample-5,sample+2,sample-2):
        try:
            if i>=0:
                _,second=native_pick(entry.profile,j+1,i)
                if abs(second.value-old_other.value)>1e-5:break
        except ValueError:pass
    else:pytest.fail('No supported second manual point')
    x2=float(w.plot.display_geometry.x.coordinate(j+1))
    w.plot.picking_tool.select(x2,second.value)
    assert w.plot.picking_tool.accept()
    assert w.session.selected_horizon.picks[other].value==pytest.approx(second.value)
    w.actions['undo'].trigger()
    assert w.session.selected_horizon.picks[other].value==pytest.approx(old_other.value)
    w.actions['undo'].trigger()
    assert w.session.selected_horizon.picks[key].value==pytest.approx(pick.value)
    w.actions['redo'].trigger();w.actions['redo'].trigger()
    assert w.session.selected_horizon.picks[key].value==pytest.approx(replacement.value)
    assert w.session.selected_horizon.picks[other].value==pytest.approx(second.value)
    history=w.session.project.history()
    assert history.retained_bytes<=history._max_bytes<=256*1024**2
    mem_edited=rss()
    print('DI working set MiB: before=',round(mem_before/1024**2,1),
          'loaded=',round(mem_loaded/1024**2,1),'after edits=',round(mem_edited/1024**2,1),
          'logical history=',round(history.retained_bytes/1024**2,1))
    assert digest()==original
