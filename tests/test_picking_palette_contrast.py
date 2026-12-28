from echodzpro.ui.palettes import contrasting_horizon_color


def test_new_horizon_color_avoids_palette_and_existing_horizons(qtbot):
    from echodzpro.ui.main import MainWindow

    window = MainWindow()
    qtbot.addWidget(window, before_close_func=lambda w: setattr(w, "_dirty", False))
    window.show()
    window.open_demo()
    window.plot.set_palette("Thermal")
    first = window.session.selected_horizon
    expected = contrasting_horizon_color("Thermal", (first,))
    assert expected != first.color
    window._command("add")
    assert window.session.selected_horizon.color == expected
    assert window.plot.picking_tool.preview.opts["pen"].color().name().upper() == expected.upper()


def test_preview_follows_user_color_without_changing_saved_horizon(qtbot):
    from echodzpro.ui.main import MainWindow

    window = MainWindow()
    qtbot.addWidget(window, before_close_func=lambda w: setattr(w, "_dirty", False))
    window.show()
    window.open_demo()
    window._command("properties", color="#DE38C9")
    tool = window.plot.picking_tool
    assert window.session.selected_horizon.color == "#DE38C9"
    assert tool.preview.opts["pen"].color().name().upper() == "#DE38C9"
    window.plot.set_palette("Thermal")
    window.refresh()
    assert window.session.selected_horizon.color == "#DE38C9"
