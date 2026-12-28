from PySide6.QtWidgets import QFileDialog
from echodzpro.ui.main import MainWindow
from echodzpro.ui.qt_tiles import TileLayer


def test_append_seismic_selects_new_type_and_filters_file_names(qtbot, tmp_path, monkeypatch):
    from test_bubbles_txt import make
    from test_rsd_project import files

    monkeypatch.setattr(TileLayer, "schedule", lambda *args: None)
    seismic = make(tmp_path)
    rsd, _ = files(tmp_path)
    w = MainWindow()
    qtbot.addWidget(w, before_close_func=lambda obj: setattr(obj, "_dirty", False))
    w.show()
    monkeypatch.setattr(QFileDialog, "getOpenFileNames", lambda *args: ([str(rsd)], ""))
    w.open_rsd()
    assert str(w.session.active.profile.modality) == "Traditional"
    monkeypatch.setattr(QFileDialog, "getOpenFileNames", lambda *args: ([str(seismic)], ""))
    w.open_rsd()
    assert str(w.session.active.profile.modality) == "Seismics"
    assert w.channel_selector.currentText() == "Acoustic Seismics"
    assert w.channel_selector.property('activeModality') == "Seismics"
    assert w.session.active.profile.modality.value == "Seismics"
    assert w.file_selector.itemText(0) == seismic.name
    assert w.file_selector.count() == 2
    assert len(w.session.recordings) == 2
    rsd_entry = next(e for e in w.session.entries if str(e.profile.modality) == "Traditional")
    w.channel_selector.setCurrentIndex(w.channel_selector.findData(rsd_entry.id))
    assert w.file_selector.itemText(0) == rsd.name
    assert w.file_selector.count() == 2
    assert len(w.session.recordings) == 2


def test_all_loaded_types_filter_files_but_keep_all_map_tracks(qtbot, tmp_path, monkeypatch):
    from test_mixed_map_types import mixed_project
    monkeypatch.setattr(TileLayer, "schedule", lambda *args: None)
    project = mixed_project(tmp_path)
    w = MainWindow()
    qtbot.addWidget(w, before_close_func=lambda obj: setattr(obj, "_dirty", False))
    w.show()
    w.attach_project(project)
    for entry in project.entries:
        index = w.channel_selector.findData(entry.id)
        assert index >= 0
        w.channel_selector.setCurrentIndex(index)
        assert w.session.active.id == entry.id
        name=str(entry.profile.modality)
        assert w.channel_selector.property('activeModality')==name
        assert not w.channel_selector.styleSheet()
        assert not w.channel_selector.itemIcon(index).isNull()
        assert 'background-color: #ffffff' in w.file_selector.styleSheet()
        assert w.file_selector.count() == 2
        assert w.file_selector.itemText(0) == entry.path.name
        assert len(w.track_plot._tracks) == 4


def test_all_modality_icons_are_distinct():
    from echodzpro.ui.modality_indicator import MODALITY_ICONS
    assert len(set(MODALITY_ICONS.values()))==6


def test_every_modality_has_a_renderable_icon(qtbot):
    from echodzpro.ui.modality_indicator import MODALITY_ICONS,modality_icon
    for name in MODALITY_ICONS:
        icon=modality_icon(name)
        assert not icon.isNull() and not icon.pixmap(16,16).isNull()


def test_frequency_is_separate_from_type_and_survives_viewport_updates(qtbot):
    from echodzpro.ui.demo import demo_project
    w=MainWindow();qtbot.addWidget(w,before_close_func=lambda obj:setattr(obj,'_dirty',False))
    w.show();project,metadata=demo_project();w.attach_project(project,metadata=metadata,demo=True)
    index=w.channel_selector.findData('1');w.channel_selector.setCurrentIndex(index)
    assert 'kHz' not in w.channel_selector.currentText()
    assert w.frequency_label.text()=='200 kHz' and w.frequency_label.isVisible()
    assert w.channel_selector.currentText().startswith('Traditional')
    assert w.channel_selector.itemText(w.channel_selector.findData('0'))=='Traditional — Ch. 1'
    assert w.channel_selector.currentText()=='Traditional — Ch. 2'
    assert w.channel_selector.itemText(w.channel_selector.findData('0'))!=w.channel_selector.currentText()
    w.plot._display_frame(w.plot.frame)
    assert w.frequency_label.text()=='200 kHz'
    w.channel_selector.setCurrentIndex(w.channel_selector.findData('4'))
    assert w.channel_selector.currentText() == 'Acoustic Seismics'
    assert w.frequency_label.text()=='' and w.frequency_label.isHidden()
    assert 'kHz' not in w.channel_selector.currentText()
