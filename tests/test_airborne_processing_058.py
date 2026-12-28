import numpy as np
import pytest

from echodzpro import radar_filters as radar
from echodzpro.domain import Axis, Modality, Profile, SourceIdentity
from echodzpro.filters1d import sample_rate
from echodzpro.processing import Operation, Stack


def airborne(data, valid=None, time=None):
    axis = 17.5 + np.arange(len(data)) * 2.5 if time is None else time
    return Profile(source=SourceIdentity("a" * 64, "air:ad1"), modality=Modality.AIRBORNE,
                   amplitudes=np.asarray(data, dtype=np.float32), valid_mask=valid,
                   record_ids=np.arange(1, data.shape[1] + 1), amplitude_unit="native Float32",
                   sample_axes=[Axis("two_way_time", axis, "ns", "instrument start")])


def evaluate(profile, operation, parameters):
    stack = Stack().add(operation, parameters)
    stack.validate_profile(profile)
    result = stack.evaluate(profile.amplitudes, profile.valid_mask,
                            fs=sample_rate(profile), records=profile.record_ids)
    return stack, result


@pytest.mark.parametrize("op,params", [(radar.BAND, (35, 70, 5)), (radar.BUTTER, (35, 70, 4))])
def test_bandpass_uses_native_mhz(op, params):
    seconds = np.arange(1600) * 2.5e-9
    frequencies = 10e6, 50e6, 120e6
    tones = np.array([np.sin(2 * np.pi * f * seconds) for f in frequencies])
    profile = airborne((3 + tones.sum(axis=0))[:, None])
    assert sample_rate(profile) == pytest.approx(400e6)
    _, filtered = evaluate(profile, op, params)
    interior = slice(400, 1200)
    measured = 2 * (tones[:, interior] @ filtered[interior, 0]) / 800
    assert abs(measured[0]) < 0.02 and abs(measured[2]) < 0.13
    assert measured[1] == pytest.approx(1, abs=0.06)
    with pytest.raises(ValueError, match="MHz"):
        Stack().add(op, (35, 201, params[-1])).validate_profile(profile)


@pytest.mark.parametrize("op,params,expected", [
    (radar.DC, (), [-2, 0, 2, np.nan, 0, 0, 0]),
    (radar.DEWOW, (7.5,), [-1, 0, 1, np.nan, 0, 0, 0]),
    (radar.MANUAL, (2,), [20, 24, 28, np.nan, 16, 16, 16]),
    (radar.LINEAR, (4,), [10, 18, 28, np.nan, 24, 28, 32]),
    (radar.EXP, (64,), [10, 24, 56, np.nan, 128, 256, 512]),
    (radar.AGC, (2.5, 10), [np.sqrt(440 / 3)] * 3 + [np.nan, 8, 8, 8]),
])
def test_airborne_trace_filters_preserve_original_and_mask(op, params, expected):
    raw = np.array([[10], [12], [14], [10000], [8], [8], [8]])
    valid = np.array([[True], [True], [True], [False], [True], [True], [True]])
    profile = airborne(raw, valid)
    stack, filtered = evaluate(profile, op, params)
    np.testing.assert_allclose(filtered[:, 0], expected)
    assert Stack.load(stack.dump()) == stack
    np.testing.assert_array_equal(profile.amplitudes, raw)
    np.testing.assert_array_equal(profile.valid_mask, valid)
    np.testing.assert_array_equal(profile.record_ids, [1])
    np.testing.assert_array_equal(profile.sample_axes[0].values, 17.5 + np.arange(7) * 2.5)
    hidden = stack.properties(stack.layers[0].id, visible=False)
    original = hidden.evaluate(profile.amplitudes, profile.valid_mask)
    np.testing.assert_array_equal(original, np.where(valid, raw, np.nan))


@pytest.mark.parametrize("operation,params", [(radar.BACKGROUND, ()), (radar.MIX, (3,)),
    (radar.SPIKE, (10, 1)), (radar.PARTIAL, ()), (Operation.GAIN, 2)])
def test_airborne_rejects_unsupported_layers_even_when_hidden(operation, params):
    stack = Stack().add(operation, params)
    hidden = stack.properties(stack.layers[0].id, visible=False)
    with pytest.raises(ValueError, match="unavailable for airborne radar"):
        hidden.validate_profile(airborne(np.ones((8, 2))))


def test_airborne_rejects_nonuniform_native_time():
    profile = airborne(np.ones((4, 2)), time=[0, 2.5, 5, 8])
    with pytest.raises(ValueError, match="uniformly increasing TWT"):
        Stack().add(radar.DC, ()).validate_profile(profile)


def test_airborne_processing_menu_and_undo(qtbot, tmp_path, monkeypatch):
    from echodzpro.projects.model import Entry, Project
    from echodzpro.readers.io import Cancelled
    from echodzpro.ui import qt_processing
    from echodzpro.ui.main import MainWindow

    profile = airborne(np.arange(24).reshape(8, 3))
    project = Project([Entry.create("air", tmp_path / "test.ad1.bin", profile)])
    window = MainWindow()
    qtbot.addWidget(window, before_close_func=lambda widget: setattr(widget, "_dirty", False))
    window.attach_project(project)
    panel = window.processing_panel
    assert panel.menu.isEnabled()
    actions = {action.data(): action for action in panel.radar_actions if action.isVisible()}
    assert set(actions) == radar.AIRBORNE_OPERATIONS - radar.SUPERSEDED
    assert all(action.isVisible() == (action in panel.segmented_actions.values()) for action in panel.seismic_actions)
    assert panel.spatial_menu.menuAction().isVisible()
    assert panel.radar_spatial_note.isVisible() and not panel.radar_spatial_note.isEnabled()

    def check_fields(parent, op, fields, note, validate, **kwargs):
        assert op == Operation.RADAR_SHARED_FFT_BP and [field[1] for field in fields[:2]] == [0, 0]
        assert "200 MHz" in note
        with pytest.raises(ValueError, match="FFT band"):
            validate((0, 0, 0))

    with monkeypatch.context() as patch:
        patch.setattr(qt_processing, "parameters", check_fields)
        actions[Operation.RADAR_SHARED_FFT_BP].trigger()

    actions[Operation.RADAR_SHARED_DC].trigger()
    history = project.processing_history()
    assert [layer.operation for layer in history.current.layers] == [Operation.RADAR_SHARED_DC]
    original = panel.widget.item(panel.widget.count() - 1)
    assert panel.widget.itemWidget(original).findChild(qt_processing.QLabel).text() == "ORIGINAL"
    panel.command("undo")
    assert not history.current.layers
    panel.command("redo")
    assert [layer.operation for layer in history.current.layers] == [Operation.RADAR_SHARED_DC]

    before = history.current
    def cancel(*args):
        raise Cancelled("User cancelled")

    monkeypatch.setattr(qt_processing, "check_airborne_processing", cancel)
    assert not panel.command(lambda stack: stack.add(radar.DC, ()))
    assert history.current is before
    assert "cancelled" in window.statusBar().currentMessage()


@pytest.mark.parametrize('op', [radar.ENERGY_DECAY, radar.SHARED_GAIN])
def test_airborne_gain_dialog_discloses_stored_time_origin(qtbot, tmp_path, monkeypatch, op):
    from echodzpro.projects.model import Entry, Project
    from echodzpro.ui import qt_processing
    from echodzpro.ui.main import MainWindow
    from echodzpro.filter_examples import Op
    from echodzpro.filter_guide import GUIDE
    profile=airborne(np.arange(24).reshape(8,3))
    window=MainWindow(); qtbot.addWidget(window, before_close_func=lambda w:setattr(w,'_dirty',False))
    window.attach_project(Project([Entry.create('air',tmp_path/'test.ad1.bin',profile)]))
    seen=[]
    def capture(parent, title, fields, note, validate, **kwargs): seen.append(note)
    monkeypatch.setattr(qt_processing,'parameters',capture)
    window.processing_panel.filter_values(op)
    assert seen and 'first stored sample' in seen[0] and 'delays are not applied' in seen[0]
    assert 'first stored sample' in GUIDE[Op(op)] and 'delays' in GUIDE[Op(op)]
