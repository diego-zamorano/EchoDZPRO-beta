import numpy as np
import pytest

from echodzpro import migration
from echodzpro.domain import Axis, NativeCoordinates, Profile, SourceIdentity
from echodzpro.processing import Operation, Stack
from echodzpro.readers.io import CancellationToken, Cancelled


def acquisition(*, metric=True, offset=2.):
    x = np.linspace(-16, 16, 65)
    t = np.arange(450) * 2.5
    v, depth, delay = .168, 8.4, 30.
    arrival = delay + (np.hypot(depth, x-offset/2) + np.hypot(depth, x+offset/2)) / v
    q = (t[:, None] - arrival) / 7.5
    data = (1 - 2*q*q) * np.exp(-q*q)
    data[290:, 20] = np.nan
    profile = Profile(source=SourceIdentity("a"*64, "gpr:txt"), modality="GPR",
                      amplitudes=data, record_ids=np.arange(len(x)),
                      amplitude_unit="counts", sample_axes=[Axis("two_way_time", t, "ns")],
                      trace_axes=[Axis("distance", x+16, "m")] if metric else [])
    return profile, (v, delay, offset, 16., 2., 0., 0.), x, t, arrival


@pytest.mark.parametrize("offset", [0., 2.])
def test_gpr_migration_focus_preserves_grid_and_nodata(offset):
    from echodzpro.ui.viewer import geometry, sample_grid
    p, params, x, t, arrival = acquisition(offset=offset)
    original = p.amplitudes.copy()
    stack = Stack().add("Gain", 2.).add(Operation.GPR_MIGRATION, params)
    stack = Stack.load(stack.dump())
    stack.validate_profile(p)
    result = stack.evaluate(p.amplitudes, p.valid_mask, profile=p)
    row, col = np.unravel_index(np.nanargmax(result), result.shape)
    assert abs(x[col]) <= .5
    assert abs(t[row]-arrival[len(x)//2]) <= 2.5
    assert np.isnan(result[t < params[1]]).all()
    assert np.isnan(result[290:, 20]).all()
    assert result[row, col] > 1.8
    selected = sample_grid(p, geometry(p), np.array([row]), np.array([col]), stack)
    np.testing.assert_equal(selected, result[np.ix_([row], [col])])
    np.testing.assert_equal(p.amplitudes, original)


def test_gpr_migration_requires_geometry_and_supports_cancel():
    p, params, _, _, _ = acquisition(metric=False)
    stack = Stack().add(Operation.GPR_MIGRATION, params)
    with pytest.raises(ValueError, match="verified nominal spacing"):
        stack.validate_profile(p)
    params = (*params[:-2], .5, 0.)
    stack = Stack().add(Operation.GPR_MIGRATION, params)
    stack.validate_profile(p)
    token = CancellationToken()
    completed = []
    def progress(done, total):
        completed.append(done)
        if done > .1:
            token.cancel()
    with pytest.raises(Cancelled):
        stack.evaluate(p.amplitudes, profile=p, progress=progress, check=token.check)
    assert completed and completed[-1] < 1


def test_gpr_migration_npz_reopens_with_original_grid_and_recipe(tmp_path):
    import json
    from echodzpro.radar_products import export_radar
    p, params, *_ = acquisition()
    stack = Stack().add(Operation.GPR_MIGRATION, params)
    path = export_radar(p, tmp_path / "migration.npz", stack=stack)
    with np.load(path) as result:
        np.testing.assert_equal(result["original"], p.amplitudes)
        np.testing.assert_equal(result["record_id"], p.record_ids)
        np.testing.assert_equal(result["time_ns"], p.sample_axes[0].values)
        assert np.all(~result["processed_valid"] | p.valid_mask)
        assert Stack.load(json.loads(result["metadata_json"].item())["processing"]).dump() == stack.dump()


def test_gpr_migration_rejects_excessive_aperture_before_evaluation():
    p = Profile(source=SourceIdentity("a"*64, "gpr:txt"), modality="GPR",
                amplitudes=np.zeros((400, 600)), record_ids=np.arange(600), amplitude_unit="counts",
                sample_axes=[Axis("two_way_time", np.arange(400)*2.5, "ns")])
    with pytest.raises(ValueError, match="aperture exceeds the work budget"):
        Stack().add(Operation.GPR_MIGRATION, (.168, 0., 0., 1000., 2., .5, 0)).validate_profile(p)


def test_radar_stack_integrates_station_cells_and_is_invariant_to_replicas():
    # The half-neighbour cells are 1, 2, 3 m for positions 0, 1, 4 m.
    x = np.array([0., 1., 4.])
    data = np.broadcast_to([0., 12., 0.], (40, 3))
    def stack(a, stations, target):
        return migration.migrate(a, 2., stations, np.ones(len(stations), dtype=int),
                                 velocity=.168, aperture=10., method="stack", model="zero",
                                 offset=0., radar=True, rows=np.array([4]), targets=np.array([target]))
    expected = stack(data, x, 1)
    np.testing.assert_allclose(expected, [[4.]])
    replica = np.r_[0, np.repeat(1, 64), 2]
    np.testing.assert_allclose(stack(data[:, replica], x[replica], 1), expected)


def test_gpr_migration_freezes_confirmed_gps_reference(qtbot, monkeypatch):
    from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLineEdit, QCheckBox, QComboBox
    from echodzpro.projects import Entry, Project
    from echodzpro.ui.main import MainWindow
    p, params, x, *_ = acquisition()
    coords = NativeCoordinates(x / 111319.490793, np.zeros(len(x)), x_unit="deg", y_unit="deg")
    p = Profile(source=p.source, modality=p.modality, amplitudes=p.amplitudes,
                record_ids=p.record_ids, coordinates=coords, amplitude_unit=p.amplitude_unit,
                sample_axes=p.sample_axes)
    with pytest.raises(ValueError, match="verified nominal spacing"):
        migration.gpr_geometry(p, params)
    window = MainWindow()
    qtbot.addWidget(window, before_close_func=lambda w: setattr(w, "_dirty", False))
    monkeypatch.setattr(window.track_plot, "source_reference", lambda _: "EPSG:4326")
    window.attach_project(Project([Entry.create("test", "ground.txt", p)]))
    original_exec = QDialog.exec
    def execute(dialog):
        if dialog.windowTitle() != migration.GPR_STACK:
            return original_exec(dialog)
        fields = [f for f in dialog.findChildren(QLineEdit) if f.objectName().startswith('gprMigrationParameter_')]
        assert dialog.findChild(QComboBox).currentData() == 4326
        for field, value in zip(fields, params[:-1], strict=True):
            field.setText(str(value))
        dialog.findChild(QCheckBox).setChecked(True)
        dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.Apply).click()
        return dialog.result()
    monkeypatch.setattr(QDialog, "exec", execute)
    panel = window.processing_panel
    panel.migration_actions[Operation.GPR_MIGRATION].trigger()
    recipe = Stack.load(panel.history().current.dump())
    assert recipe.layers[0].value[-1] == 4326
    assert p.coordinates.crs is None
    monkeypatch.setattr(window.track_plot, "source_reference", lambda _: None)
    stations, *_ = migration.gpr_geometry(p, recipe.layers[0].value)
    np.testing.assert_allclose(stations, x-x[0], atol=1e-8)


def test_gpr_migration_in_processing_menu(qtbot, monkeypatch):
    from PySide6.QtWidgets import QCheckBox, QDialog, QDialogButtonBox, QLineEdit
    from echodzpro.projects import Entry, Project
    from echodzpro.ui.main import MainWindow
    p, params, *_ = acquisition()
    window = MainWindow()
    qtbot.addWidget(window, before_close_func=lambda w: setattr(w, "_dirty", False))
    window.attach_project(Project([Entry.create("test", "ground.txt", p)]))
    panel = window.processing_panel
    assert panel.migration_actions[Operation.GPR_MIGRATION].isVisible()
    assert not panel.migration_actions[Operation.KIRCHHOFF].isVisible()
    original_exec = QDialog.exec
    def execute(dialog):
        if dialog.windowTitle() != migration.GPR_STACK:
            return original_exec(dialog)
        apply = dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.Apply)
        assert not apply.isEnabled()
        fields=[f for f in dialog.findChildren(QLineEdit) if f.objectName().startswith('gprMigrationParameter_')]
        for field, value in zip(fields, params[:-1], strict=True):
            field.setText(str(value))
        dialog.findChild(QCheckBox).setChecked(True)
        apply.click()
        return dialog.result()
    monkeypatch.setattr(QDialog, "exec", execute)
    panel.migration_actions[Operation.GPR_MIGRATION].trigger()
    assert panel.history().current.layers[0].value == params
    assert panel.history().current.layers[0].operation is Operation.GPR_MIGRATION

@pytest.mark.parametrize('offset', [0., 2.])
@pytest.mark.parametrize('antialias', [0., 1.])
def test_gpr_kirchhoff_focus_units_and_mask(offset, antialias):
    p, params, x, t, arrival = acquisition(offset=offset)
    original = p.amplitudes.copy()
    stack = Stack().add(Operation.GPR_KIRCHHOFF, (*params, 0., antialias))
    stack = Stack.load(stack.dump())
    assert stack.radar_grid and not stack.spatial_grid
    stack.validate_profile(p)
    result = stack.evaluate(p.amplitudes, p.valid_mask, profile=p)
    row, col = np.unravel_index(np.nanargmax(np.abs(result)), result.shape)
    assert abs(x[col]) <= 1.
    assert abs(t[row] - arrival[len(x)//2]) <= 10.
    assert np.isnan(result[t < params[1]]).all()
    assert np.isnan(result[290:,20]).all()
    np.testing.assert_equal(original, p.amplitudes)


def test_gpr_kirchhoff_validation_cancellation_and_recipe(tmp_path):
    from echodzpro.radar_products import export_radar
    import json
    p, params, *_ = acquisition()
    for angle, aa in ((90., 0.), (0., 2.)):
        with pytest.raises(ValueError, match='Angle'):
            Stack().add(Operation.GPR_KIRCHHOFF, (*params,angle,aa)).validate_profile(p)
    stack = Stack().add(Operation.GPR_KIRCHHOFF, (*params,45.,1.))
    stack.validate_profile(p)
    token = CancellationToken()
    def progress(done,total):
        if done > .1: token.cancel()
    with pytest.raises(Cancelled):
        stack.evaluate(p.amplitudes, p.valid_mask, profile=p, check=token.check, progress=progress)
    path = export_radar(p, tmp_path / 'kirchhoff.npz', stack=stack)
    with np.load(path) as out:
        np.testing.assert_equal(out['original'], p.amplitudes)
        assert Stack.load(json.loads(out['metadata_json'].item())['processing']).dump() == stack.dump()


def test_gpr_kirchhoff_menu_config_and_apply(qtbot, monkeypatch):
    from PySide6.QtWidgets import QCheckBox, QDialog, QDialogButtonBox, QLineEdit
    from echodzpro.projects import Entry, Project
    from echodzpro.ui.main import MainWindow
    p, params, *_ = acquisition()
    window = MainWindow()
    qtbot.addWidget(window, before_close_func=lambda w: setattr(w, '_dirty', False))
    window.attach_project(Project([Entry.create('test', 'ground.txt', p)]))
    panel = window.processing_panel
    assert panel.migration_actions[Operation.GPR_KIRCHHOFF].isVisible()
    original_exec = QDialog.exec
    def execute(dialog):
        if dialog.windowTitle() != migration.GPR_KIRCHHOFF:
            return original_exec(dialog)
        fields = [f for f in dialog.findChildren(QLineEdit) if f.objectName().startswith('gprMigrationParameter_')]
        assert len(fields) == 7
        for field, value in zip(fields, (*params[:6], 45.), strict=True):
            field.setText(str(value))
        boxes = dialog.findChildren(QCheckBox)
        next(box for box in boxes if not box.text()).setChecked(True)
        next(box for box in boxes if box.text().startswith('Confirm a locally')).setChecked(True)
        dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.Apply).click()
        return dialog.result()
    monkeypatch.setattr(QDialog, 'exec', execute)
    panel.migration_actions[Operation.GPR_KIRCHHOFF].trigger()
    layer = panel.history().current.layers[0]
    assert layer.operation is Operation.GPR_KIRCHHOFF
    assert layer.value == (*params, 45., 1.)
    assert Stack.load(panel.history().current.dump()).layers[0].value == layer.value


def test_gpr_kirchhoff_consistent_time_velocity_units():
    p, params, *_ = acquisition()
    x, segments, dt, origin = migration.gpr_geometry(p, (*params, 0., 0.))
    kw = dict(aperture=params[3], method='kirchhoff', model='absolute', offset=params[2],
              radar=True, rows=np.arange(100,140), targets=np.array([20,32,45]))
    a = migration.migrate(p.amplitudes, dt, x, segments, velocity=params[0], origin=origin, **kw)
    b = migration.migrate(p.amplitudes, 2*dt, x, segments, velocity=params[0]/2, origin=2*origin, **kw)
    np.testing.assert_allclose(a, b, atol=1e-6, equal_nan=True)


def test_gpr_kirchhoff_does_not_cross_record_gap():
    x = np.arange(8, dtype=float)
    t = np.arange(64, dtype=float) * 2.5
    signal = np.sin(np.arange(len(t)) / 6.)
    data = np.zeros((len(t), len(x)))
    data[:, 4:] = signal[:, None]
    ids = np.r_[np.arange(4), np.arange(5, 9)]
    profile = Profile(source=SourceIdentity('a'*64, 'gpr:txt'), modality='GPR',
                      amplitudes=data, record_ids=ids, amplitude_unit='counts',
                      sample_axes=[Axis('two_way_time', t, 'ns')],
                      trace_axes=[Axis('distance', x, 'm')])
    params = (.168, 0., 0., 20., 2., 0., 0., 0., 0.)
    stack = Stack().add(Operation.GPR_KIRCHHOFF, params)
    stack.validate_profile(profile)
    result = stack.evaluate(profile.amplitudes, profile.valid_mask, profile=profile)
    np.testing.assert_allclose(result[:, :4], 0., atol=1e-12, equal_nan=True)
    assert np.nanmax(np.abs(result[:,4:])) > 0


def test_gpr_kirchhoff_retains_instrument_time_after_vertical_crop():
    p, params, x, time, _ = acquisition()
    start = 16  # crop 40 ns, while retaining instrument time in the axis
    cropped = Profile(source=p.source, modality=p.modality,
                      amplitudes=p.amplitudes[start:], valid_mask=p.valid_mask[start:],
                      record_ids=p.record_ids, amplitude_unit=p.amplitude_unit,
                      sample_axes=[Axis('two_way_time', time[start:], 'ns')],
                      trace_axes=p.trace_axes)
    recipe = (*params, 0., 0.)
    assert migration.gpr_geometry(cropped, recipe)[3] == 10.  # 40 ns start - 30 ns system delay
    stack = Stack().add(Operation.GPR_KIRCHHOFF, recipe)
    whole = stack.evaluate(p.amplitudes, p.valid_mask, profile=p)
    cut = stack.evaluate(cropped.amplitudes, cropped.valid_mask, profile=cropped)
    row_full, col_full = np.unravel_index(np.nanargmax(np.abs(whole)), whole.shape)
    row_cut, col_cut = np.unravel_index(np.nanargmax(np.abs(cut)), cut.shape)
    assert col_full == col_cut and abs(x[col_cut]) < 1.
    assert time[row_full] == time[start:][row_cut] == 127.5
