import numpy as np
from test_qt_main import window


def _settled(qtbot, plot):
    qtbot.waitUntil(lambda: not plot._timer.isActive() and not plot._window_contrast_timer.isActive(), timeout=5000)


def test_sidevu_window_contrast_is_debounced_and_restores_fixed(window, qtbot):
    window.open_demo(); window.profiles.setCurrentRow(3)
    plot=window.plot; palette=window.palette_control
    assert palette.auto.isChecked() and palette.window_auto.isChecked()
    assert palette.shadow_clip.value()==5
    _settled(qtbot,plot)
    old=plot._levels; fixed=plot._window_fixed_base
    original=plot.profile.amplitudes.copy()
    plot.move(zoom=(2,2)); plot.move(pan=(0,.1))
    assert plot._levels == old
    qtbot.wait(70)
    assert plot._levels == old
    _settled(qtbot,plot)
    sample=plot.frame.data.ravel()
    sample=sample[::max(1,int(np.ceil(sample.size/65536)))]
    expected=np.percentile(sample[np.isfinite(sample)],[5,99.5])
    np.testing.assert_allclose(plot._base_levels,expected)
    palette.shadow_clip.setValue(15);_settled(qtbot,plot)
    np.testing.assert_allclose(plot._base_levels,np.percentile(sample[np.isfinite(sample)],[15,99.5]))
    palette.window_auto.setChecked(False)
    np.testing.assert_allclose(plot._base_levels,fixed)
    np.testing.assert_array_equal(plot.profile.amplitudes,original)


def test_window_mode_is_per_profile_and_flushes_before_capture(window, qtbot):
    window.open_demo(); window.profiles.setCurrentRow(3)
    plot=window.plot; palette=window.palette_control
    _settled(qtbot,plot)
    palette.shadow_clip.setValue(12)
    plot.move(zoom=(2,2))
    plot.flush_window_contrast()
    assert not plot._window_contrast_timer.isActive()
    values=plot.frame.data[np.isfinite(plot.frame.data)]
    np.testing.assert_allclose(plot._base_levels,np.percentile(values,[12,99.5]))
    window.profiles.setCurrentRow(4)
    assert not palette.window_auto.isChecked()
    palette.window_auto.setChecked(True);_settled(qtbot,plot)
    assert np.isclose(plot._base_levels[0],-plot._base_levels[1])
    window.profiles.setCurrentRow(3)
    assert palette.window_auto.isChecked() and palette.shadow_clip.value()==12
    palette.auto.setChecked(False)
    assert not palette.window_auto.isChecked() and not plot._window_contrast_enabled


def test_window_contrast_waits_until_pan_is_released(window, qtbot):
    window.open_demo();window.profiles.setCurrentRow(3)
    plot=window.plot;_settled(qtbot,plot)
    plot.move(zoom=(2,2));_settled(qtbot,plot)
    previous=plot._levels
    plot._panning=True
    plot.move(pan=(0,.15))
    qtbot.wait(450)
    assert plot._levels==previous
    plot._finish_pan();_settled(qtbot,plot)
    values=plot.frame.data[np.isfinite(plot.frame.data)]
    np.testing.assert_allclose(plot._base_levels,np.percentile(values,[5,99.5]))


def test_window_contrast_tolerates_deleted_image_on_teardown(window, qtbot):
    from shiboken6 import delete
    window.open_demo(); window.profiles.setCurrentRow(3)
    plot = window.plot; _settled(qtbot, plot)
    plot._queue_window_contrast()
    delete(plot.image)
    qtbot.wait(250)
    assert not plot._window_contrast_timer.isActive()


def test_select_intensity_area_freezes_palette_and_escape_cancels(window, qtbot):
    from PySide6.QtCore import QPointF, Qt
    window.open_demo(); window.profiles.setCurrentRow(3)
    plot=window.plot; palette=window.palette_control; _settled(qtbot,plot)
    before=plot.profile.amplitudes.copy()
    palette.select_intensity_area()
    assert plot._intensity_selecting
    qtbot.keyClick(plot,Qt.Key.Key_Escape)
    assert not plot._intensity_selecting
    palette.select_intensity_area()
    box=plot.getViewBox(); (x1,x2),(y1,y2)=box.viewRange()
    def point(x,y):
        return plot.mapFromScene(box.mapViewToScene(QPointF(x,y)))
    a=point(x1+(x2-x1)*.15,y1+(y2-y1)*.2)
    b=point(x1+(x2-x1)*.45,y1+(y2-y1)*.8)
    qtbot.mousePress(plot.viewport(),Qt.MouseButton.LeftButton,pos=a)
    qtbot.mouseMove(plot.viewport(),b)
    qtbot.mouseRelease(plot.viewport(),Qt.MouseButton.LeftButton,pos=b)
    assert not plot._intensity_selecting
    assert not palette.auto.isChecked() and not plot._window_contrast_enabled
    low,high=plot._base_levels
    assert np.isfinite([low,high]).all() and low < high
    assert tuple(plot.image.levels)==(low,high)
    plot.move(pan=(0,.1)); _settled(qtbot,plot)
    assert plot._base_levels==(low,high)
    np.testing.assert_array_equal(plot.profile.amplitudes,before)


def test_block_palette_freezes_controls_levels_and_automatic_updates(window, qtbot):
    window.open_demo();window.profiles.setCurrentRow(3)
    plot=window.plot; palette=window.palette_control; _settled(qtbot,plot)
    levels=tuple(plot._levels); colors=plot.image.lut.copy(); name=plot._palette
    palette.lock_button.click()
    assert plot._palette_locked and palette.lock_button.accessibleName()=="Unblock Palette"
    assert all(not w.isEnabled() for w in (palette.combo,palette.inverse,palette.auto,palette.window_auto,palette.shadow_clip,palette.select_range,palette.brightness,palette.contrast))
    plot.move(zoom=(2,2));qtbot.wait(400)
    plot.auto_contrast();plot.set_display_adjustment(.5,2.)
    plot.set_palette("Gray",False);plot._update_window_contrast()
    assert tuple(plot._levels)==levels and plot._palette==name
    np.testing.assert_array_equal(plot.image.lut,colors)
    window.processing_panel.command(lambda stack: stack.add("Gain", 2))
    assert tuple(plot._levels)==levels and plot._palette==name
    window.profiles.setCurrentRow(4)
    assert tuple(plot._levels)==levels and plot._palette==name
    np.testing.assert_array_equal(plot.image.lut,colors)
    assert not palette.combo.isEnabled()
    palette.lock_button.click()
    assert not plot._palette_locked and palette.lock_button.accessibleName()=="Block Palette"
    assert palette.combo.isEnabled() and palette.brightness.isEnabled()
    palette.brightness.setValue(20)
    assert tuple(plot._levels)!=levels


def test_palette_icon_reset_restores_defaults(window,qtbot):
    from echodzpro.ui.palettes import RSD_DEFAULT
    window.open_demo();window.profiles.setCurrentRow(3)
    c=window.palette_control;plot=window.plot;_settled(qtbot,plot)
    assert not c.lock_button.icon().isNull() and not c.select_range.icon().isNull() and not c.reset_button.icon().isNull()
    c.combo.setCurrentText('Blue');c.brightness.setValue(35);c.contrast.setValue(40)
    c.reset_button.click();_settled(qtbot,plot)
    assert plot._palette==RSD_DEFAULT and c.brightness.value()==0 and c.contrast.value()==0
    assert c.auto.isChecked() and c.window_auto.isChecked() and c.shadow_clip.value()==5
    c.lock_button.click();assert not c.reset_button.isEnabled()
