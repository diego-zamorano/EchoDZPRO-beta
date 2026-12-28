"""VTK integration contract for session-only per-curtain display offsets.

The operation is deliberately exercised in the live viewer: a numeric offset
is a visual translation, not a datum, and may never mutate source geometry.
The menu action and ``_set_layer_vertical_offset(row, value)`` are the intended
host interfaces. Other modalities, jobs, clipping and archive round trips need
their own integration cases before the feature can be considered complete.
"""
import copy
import os

import numpy as np
import pytest

pytestmark = pytest.mark.skipif(
    not (os.getenv('ECHODZPRO_TEST_3D') and os.getenv('ECHODZPRO_TEST_OFFSET_INTEGRATION')),
    reason='Pending offset integration; opt in explicitly to run the failing contract tests'
)


def _payload():
    from echodzpro.domain import Axis, NativeCoordinates, Profile, SourceIdentity
    from echodzpro.projects import Entry
    from echodzpro.scene3d.launch import _payload as build

    entries = []
    for index, digest in enumerate(('a' * 64, 'b' * 64)):
        n = 12
        profile = Profile(
            source=SourceIdentity(digest, 'test'), modality='Seismics',
            amplitudes=np.arange(8 * n, dtype=float).reshape(8, n),
            record_ids=np.arange(n), amplitude_unit='raw',
            sample_axes=[Axis('two_way_time', np.arange(8.), 'ms')],
            coordinates=NativeCoordinates(
                630000. + np.arange(n, dtype=float), np.full(n, 4360000. + 20. * index),
                x_unit='m', y_unit='m'
            ),
        )
        entries.append(Entry.create(f'line-{index}', f'line-{index}.txt', profile))
    options = {entry.id: (1500., None, 99., False) for entry in entries}
    refs = {entry.profile.source: 'EPSG:32718' for entry in entries}
    return build(entries, refs, entries[0].id, curtain_options=options)


def _window(qtbot):
    from echodzpro.scene3d.worker import create_window, validate_payload

    payload = _payload()
    before = copy.deepcopy(payload)
    window = create_window(validate_payload(payload))
    qtbot.addWidget(window)
    window.show()
    window._vtk_widget.Initialize()
    curtains = [(row, actor) for row, actor, _ in window._scene_layers
                if row.parent() and row.parent().text(0) == 'Seismic curtains']
    assert len(curtains) == 2
    return window, curtains, payload, before


def test_cancelled_dialog_does_not_change_layer(qtbot, monkeypatch):
    from PySide6.QtGui import QAction
    from PySide6.QtWidgets import QDialog
    import echodzpro.scene3d.vertical_offset_ui as offset_ui

    window, curtains, payload, before = _window(qtbot)
    row, actor = curtains[0]
    original_position = actor.GetPosition()
    original_frame = window._measurement_frame_for(actor)

    class CancelDialog:
        def __init__(self, layer_key, current_offset_m, parent):
            assert layer_key and current_offset_m == 0
            self.offset = None

        def exec(self):
            return QDialog.DialogCode.Rejected

    monkeypatch.setattr(offset_ui, 'VerticalOffsetDialog', CancelDialog)
    action = window._make_layer_menu(row).findChild(QAction, 'changeVerticalPosition3D')
    assert action is not None and action.isEnabled()
    action.trigger()
    assert actor.GetPosition() == original_position
    assert window._measurement_frame_for(actor) == original_frame
    assert payload == before
    window._force_close = True
    window.close()


def test_accepted_dialog_updates_only_selected_layer_and_is_reversible(qtbot, monkeypatch):
    from PySide6.QtGui import QAction
    from PySide6.QtWidgets import QDialog, QDoubleSpinBox
    from vtkmodules.util.numpy_support import vtk_to_numpy
    from echodzpro.scene3d.vertical_offset import VerticalDisplayOffset
    import echodzpro.scene3d.vertical_offset_ui as offset_ui

    window, curtains, payload, before = _window(qtbot)
    (row, actor), (_, other_actor) = curtains
    points = vtk_to_numpy(actor.GetMapper().GetInput().GetPoints().GetData()).copy()
    base = actor.GetPosition()[2]
    other_position = other_actor.GetPosition()
    original_frame = window._measurement_frame_for(actor)
    other_frame = window._measurement_frame_for(other_actor)

    class AcceptDialog:
        def __init__(self, layer_key, current_offset_m, parent):
            assert layer_key and current_offset_m == 0
            self.offset = VerticalDisplayOffset(layer_key, 3.25)

        def exec(self):
            return QDialog.DialogCode.Accepted

    monkeypatch.setattr(offset_ui, 'VerticalOffsetDialog', AcceptDialog)
    action = window._make_layer_menu(row).findChild(QAction, 'changeVerticalPosition3D')
    assert action is not None and action.isEnabled()
    action.trigger()
    assert actor.GetPosition()[2] == pytest.approx(base + 3.25)
    assert other_actor.GetPosition() == other_position
    shifted = window._measurement_frame_for(actor)
    assert shifted['frame_id'] != original_frame['frame_id']
    assert shifted['frame_id'] != other_frame['frame_id']
    assert 'visual only' in shifted['vertical_reference']
    assert '3.25 m' in shifted['provenance']

    # A shifted actor may be measured internally, but a second endpoint on a
    # different frame must not produce a spurious cross-profile distance.
    tool = window._measurement_tool
    class Picker:
        target = actor
        point = (0., 0., 3.25)
        def Pick(self, *args): return True
        def GetActor(self): return self.target
        def GetPickPosition(self): return self.point
    picker = Picker();tool.picker = picker;tool.set_enabled(True)
    tool._click(None, None)
    picker.target = other_actor;picker.point = (3., 0., 0.)
    tool._click(None, None)
    assert tool.last_measurement is None and tool.first is not None
    picker.target = actor;picker.point = (3., 0., 3.25)
    tool._click(None, None)
    assert tool.last_measurement.distance_m == pytest.approx(3.)
    assert 'visual only' in tool.last_measurement.vertical_reference

    ve = window.findChild(QDoubleSpinBox, 'verticalExaggeration3D')
    ve.setValue(2.)
    assert actor.GetPosition()[2] == pytest.approx((base + 3.25) * 2.)
    assert actor.GetScale()[2] == pytest.approx(2.)
    assert other_actor.GetPosition()[2] == pytest.approx(other_position[2] * 2.)
    assert window._measurement_frame_for(actor)['vertical_exaggeration'] == pytest.approx(2.)
    ve.setValue(1.)
    assert actor.GetPosition()[2] == pytest.approx(base + 3.25)

    window._set_layer_vertical_offset(row, 0.)
    assert actor.GetPosition()[2] == pytest.approx(base)
    assert window._measurement_frame_for(actor)['frame_id'] == original_frame['frame_id']
    np.testing.assert_array_equal(vtk_to_numpy(actor.GetMapper().GetInput().GetPoints().GetData()), points)
    assert payload == before
    window._force_close = True
    window.close()


def test_offset_change_clears_complete_and_incomplete_measurements(qtbot):
    window, curtains, _, _ = _window(qtbot)
    row, actor = curtains[0]
    tool = window._measurement_tool

    class Picker:
        point = (0., 0., -2.)
        def Pick(self, *args): return True
        def GetActor(self): return actor
        def GetPickPosition(self): return self.point

    picker = Picker()
    tool.picker = picker
    tool.set_enabled(True)
    tool._click(None, None)
    picker.point = (3., 0., -2.)
    tool._click(None, None)
    assert tool.last_measurement is not None
    tool._click(None, None)
    assert tool.first is not None
    window._set_layer_vertical_offset(row, -2.)
    assert tool.first is None and tool.last_measurement is None
    assert not tool.measurements() and not tool.actor.GetVisibility()
    window._force_close = True
    window.close()
