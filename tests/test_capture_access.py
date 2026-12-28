def test_normal_capture_remains_available_for_sidevu(qtbot, monkeypatch):
    from echodzpro.ui.main import MainWindow

    window = MainWindow()
    qtbot.addWidget(window, before_close_func=lambda w: setattr(w, "_dirty", False))
    window.show()
    window.open_demo()
    window.profiles.setCurrentRow(3)
    assert "sidevu_enhance" not in window.actions
    assert window.actions["capture"].isEnabled()
    captured = []
    monkeypatch.setattr(window.plot, "when_viewport_ready",
                        lambda ready, error: captured.append(ready))
    window.actions["capture"].trigger()
    assert captured == [window._capture_profile_ready]
