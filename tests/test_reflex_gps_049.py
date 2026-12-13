"""GPS order is independent of the original ReflexW trace sequence."""
from pathlib import Path
import os
import numpy as np
import pytest
from echodzpro.projects import save_project
from echodzpro.readers import InvalidRecording
from echodzpro.readers.rsd_project import reopen_rsd
from echodzpro.readers.seismic_extended import read_extended
from test_seismic_extended import reflex, csv_file


@pytest.mark.parametrize("choice", [None, 0, 1, 2])
@pytest.mark.parametrize("processed", [False, True])
def test_reflex_gps_order(qtbot, tmp_path, monkeypatch, choice, processed):
    from echodzpro.ui.main import MainWindow
    from echodzpro.ui import utm_compare
    from PySide6.QtWidgets import QFileDialog, QInputDialog, QMessageBox
    p, header = reflex(tmp_path, True, processed)
    monkeypatch.setattr(utm_compare,"choose",lambda *args,**kwargs:(None,False))
    csv = tmp_path / "nav_LatLon.csv"
    csv.write_text("-50,-73,180,1\n-51,-74,181,2\n-52,-75,182,3\n")
    original = read_extended(p, csv_path="")
    window = MainWindow()
    window.actions["advanced_import"].setChecked(True)
    qtbot.addWidget(window)
    window.track_plot.set_provider("none")
    monkeypatch.setattr(QFileDialog,"getOpenFileNames",lambda *a: ([str(p)],""))
    monkeypatch.setattr(QFileDialog,"getOpenFileName",lambda *a: (str(csv),""))
    monkeypatch.setattr(QMessageBox,"question",lambda *a: QMessageBox.StandardButton.Yes)
    def choose(parent,title,label,items,current,editable):
        assert current == 0 and not editable and "reverse GPS only" in items[2]
        return items[choice or 0], choice is not None
    monkeypatch.setattr(QInputDialog,"getItem",choose)
    window.open_rsd()
    if choice is None:
        assert not window.session.entries
        return
    profile = window.session.active.profile
    if choice == 0:
        assert profile.coordinates is None or profile.coordinates.crs is None
        return
    out = save_project(window.session.project,tmp_path/"gps.echo")
    csv.rename(tmp_path/"detached.csv")
    restored = reopen_rsd(out,mixed=True).project.entries[0].profile
    for current in (profile,restored):
        assert current.source == original.source
        np.testing.assert_array_equal(current.amplitudes,original.amplitudes)
        np.testing.assert_array_equal(current.record_ids,original.record_ids)
        direction = -1 if choice == 2 else 1
        np.testing.assert_array_equal(current.coordinates.x,[-73,-74,-75][::direction])
        np.testing.assert_array_equal(current.coordinates.y,[-50,-51,-52][::direction])
        np.testing.assert_array_equal(current.coordinates.z,[180,181,182][::direction])
        assert current.sample_axes[0].reference.startswith("Reversed GPS rows") == (choice == 2)


def test_reflex_order_rejects_clock_and_missing_csv(tmp_path):
    p,_ = reflex(tmp_path,True)
    csv = tmp_path/"track_LatLon.csv"
    csv_file(csv)
    for candidate in (None, "", csv):
        with pytest.raises(InvalidRecording):
            read_extended(p,csv_path=candidate,reverse_csv=True)


def test_dickson_gps_order():
    if not os.getenv("ECHODZPRO_REFLEX_DIRECTORY"):
        pytest.skip("Requires Dickson ReflexW files")
    root = Path(os.environ["ECHODZPRO_REFLEX_DIRECTORY"])
    p, = root.glob("*14-25-39.DAT")
    csv, = root.glob("*14-25-39_LatLon.csv")
    long_csv, = root.glob("*14-31-04_LatLon.csv")
    original = read_extended(p,csv_path="")
    profile = read_extended(p,csv_path=csv,reverse_csv=True)
    long_track = np.loadtxt(long_csv,delimiter=",")
    np.testing.assert_array_equal(profile.amplitudes,original.amplitudes)
    np.testing.assert_array_equal(profile.record_ids,original.record_ids)
    coords = profile.coordinates
    np.testing.assert_array_equal(np.column_stack((coords.y,coords.x,coords.z)),
                                  long_track[11166:11835,:3][::-1])
