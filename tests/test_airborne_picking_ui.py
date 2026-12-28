import numpy as np


def test_airborne_negative_instrument_picks(tmp_path, qtbot):
    from echodzpro.airborne_surface import SurfaceReference
    from echodzpro.domain import Axis, Modality, Profile, SourceIdentity
    from echodzpro.picking import Provenance
    from echodzpro.projects import Entry, Project
    from echodzpro.ui.main import MainWindow

    source = tmp_path / "line.00r"
    time_ns = np.arange(-40., 40., 2.)
    amplitudes = np.zeros((len(time_ns), 11), dtype=np.float32)
    amplitudes[time_ns == -10., :] = -4.
    amplitudes.T.tofile(source)
    profile = Profile(
        source=SourceIdentity.from_file(source, stream="air:reflex:00r"),
        modality=Modality.AIRBORNE, amplitudes=amplitudes, amplitude_unit="counts",
        record_ids=np.arange(10, 21), sample_axes=[Axis("two_way_time", time_ns, "ns")],
    )
    entry = Entry.create("flight", source, profile)
    project = Project([entry])
    project.set_surface_reference(entry.id, SurfaceReference(
        [profile.key_at(j) for j in range(profile.shape[1])], np.full(profile.shape[1], 4.),
    ))
    window = MainWindow()
    qtbot.addWidget(window, before_close_func=lambda widget: setattr(widget, "_dirty", False))
    window.show()
    window.attach_project(project)
    tool = window.plot.picking_tool
    geometry = window.plot.display_geometry

    tool.start("manual")
    tool.select(geometry.x.origin, -10.)
    assert tool.accept()
    manual_catalog = window.session.active.catalog
    assert manual_catalog.get(1).picks[profile.key_at(0)].value == -10.

    tool.start("smart")
    tool.select(geometry.x.origin + geometry.x.step, -10.)
    tool.select(geometry.x.origin + 9 * geometry.x.step, -10.)
    assert tool.accept()
    qtbot.waitUntil(lambda: not tool.busy)
    assert tool.pending is not None and tool.bands[0].isVisible()
    assert window.session.active.catalog is manual_catalog
    assert tool.accept()
    signed_catalog = window.session.active.catalog
    values, provenance, _ = signed_catalog.project(1)
    np.testing.assert_allclose(values, [-10.] * 10 + [np.nan], rtol=0., atol=1e-12)
    assert provenance[0] is Provenance.MANUAL and provenance[5] is Provenance.SMART

    window.actions["show_surface_relative"].trigger()
    assert window.plot.airborne_surface_active
    assert not window.actions["pick_manual"].isEnabled()
    assert not window.actions["pick_smart"].isEnabled()
    assert window._picking_context() is None and not tool.curves
    assert window.session.active.catalog is signed_catalog
    window.actions["show_surface_relative"].trigger()
    assert window.actions["pick_smart"].isEnabled() and 1 in tool.curves
    assert window.session.active.catalog is signed_catalog


def test_airborne_instrument_picking_and_relative_lock(tmp_path, qtbot):
    from echodzpro.airborne_surface import SurfaceReference
    from echodzpro.readers.rsd_project import import_recording
    from echodzpro.ui.main import MainWindow

    data = tmp_path / 'line.ad1.bin'
    np.arange(24, dtype='<f4').tofile(data)
    project = import_recording(data, dat_options={'samples': 8, 'dt_ns': 2.5}).project
    entry = project.entries[0]
    reference = SurfaceReference([entry.profile.key_at(i) for i in range(3)], [2.5, 5., 7.5])
    project.set_surface_reference(entry.id, reference)
    w = MainWindow()
    qtbot.addWidget(w, before_close_func=lambda window: setattr(window, '_dirty', False))
    w.show()
    w.attach_project(project)
    tool = w.plot.picking_tool
    assert w.actions['pick_manual'].isEnabled() and w.actions['pick_smart'].isEnabled()
    assert not w.actions['pick_auto'].isEnabled()
    tool.start('manual')
    g = w.plot.display_geometry
    tool.select(g.x.origin, 5.)
    tool.accept()
    assert w.session.active.catalog.get(1).picks[entry.profile.key_at(0)].value == 5.
    assert 1 in tool.curves
    tool.start('smart')
    tool.select(g.x.origin, 5.)
    tool.select(g.x.origin + 2 * g.x.step, 5.)
    tool.accept()
    qtbot.waitUntil(lambda: not tool.busy)
    assert tool.pending is not None and tool.bands[0].isVisible()
    w.actions['show_surface_relative'].trigger()
    assert w.plot.airborne_surface_active
    assert tool.mode is None and not tool.curves
    assert all(not w.actions[key].isEnabled() for key in ('pick_manual', 'pick_smart', 'add', 'delete', 'load_picking'))
    assert w._picking_context() is None
    w.actions['show_surface_relative'].trigger()
    assert w.actions['pick_smart'].isEnabled() and 1 in tool.curves
    assert w.session.active.catalog.get(1).picks[entry.profile.key_at(0)].value == 5.


def test_relative_view_blocks_picking_history_but_allows_other_history(tmp_path, qtbot):
    from echodzpro.airborne_surface import SurfaceReference
    from echodzpro.readers.rsd_project import import_recording
    from echodzpro.ui.main import MainWindow

    data = tmp_path / 'line.ad1.bin'
    np.arange(24, dtype='<f4').tofile(data)
    project = import_recording(data, dat_options={'samples': 8, 'dt_ns': 2.5}).project
    entry = project.entries[0]
    project.set_surface_reference(entry.id, SurfaceReference(
        [entry.profile.key_at(i) for i in range(3)], [2.5, 5., 7.5]))
    w = MainWindow()
    qtbot.addWidget(w, before_close_func=lambda window: setattr(window, '_dirty', False))
    w.attach_project(project)
    tool = w.plot.picking_tool
    tool.start('manual')
    tool.select(w.plot.display_geometry.x.origin, 5.)
    tool.accept()
    picked = w.session.active.catalog
    states = []
    w.history.record('Other change', lambda: states.append('undo'), lambda: states.append('redo'))
    w.refresh()
    w.actions['show_surface_relative'].trigger()
    assert w.actions['undo'].isEnabled()
    w._history_step('undo')
    assert states == ['undo'] and not w.actions['undo'].isEnabled()
    cursor = w.history.cursor
    w._history_step('undo')
    assert w.history.cursor == cursor and w.session.active.catalog is picked
    w._history_jump(w.history_list.item(0))
    assert w.history.cursor == cursor and w.session.active.catalog is picked
    w._history_step('redo')
    assert states == ['undo', 'redo']
    w.actions['show_surface_relative'].trigger()
    w._history_step('undo')
    w._history_step('undo')
    assert not w.session.active.catalog.get(1).picks
    w.actions['show_surface_relative'].trigger()
    assert not w.actions['redo'].isEnabled()
    cursor = w.history.cursor
    w._history_step('redo')
    w._history_jump(w.history_list.item(w.history_list.count()-1))
    assert w.history.cursor == cursor and not w.session.active.catalog.get(1).picks
