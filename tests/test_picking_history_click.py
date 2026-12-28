import numpy as np
from PySide6.QtCore import Qt
from echodzpro.picking.catalog import Pick
from echodzpro.ui.main import MainWindow


def test_clicking_history_restores_visible_picks_and_redoes(qtbot):
    window = MainWindow()
    qtbot.addWidget(window, before_close_func=lambda w: setattr(w, "_dirty", False))
    window.show()
    window.open_demo()
    profile = window.session.active.profile
    keys = [profile.key_at(0), profile.key_at(1)]
    for key in keys:
        window._commit_picks(((key, Pick.for_profile(profile, 2.0)),),
                             "Manual picking segment", window._picking_context())
    assert len(window.session.selected_horizon.picks) == 2
    assert np.isfinite(window.plot.picking_tool.curves[1].getData()[1]).sum() == 2

    def click_row(row):
        rect = window.history_list.visualItemRect(window.history_list.item(row))
        qtbot.mouseClick(window.history_list.viewport(), Qt.MouseButton.LeftButton, pos=rect.center())

    click_row(0)
    assert window.history.cursor == 1
    assert set(window.session.selected_horizon.picks) == {keys[0]}
    assert np.isfinite(window.plot.picking_tool.curves[1].getData()[1]).sum() == 1
    click_row(1)
    assert window.history.cursor == 2
    assert set(window.session.selected_horizon.picks) == set(keys)
    assert np.isfinite(window.plot.picking_tool.curves[1].getData()[1]).sum() == 2
