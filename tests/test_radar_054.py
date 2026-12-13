import csv
import hashlib
import json
import os
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import numpy as np
import pytest
import shapefile
from PIL import Image
from scipy.io import loadmat

from echodzpro.picking.unified import manual_segment
from echodzpro.processing import Stack, Operation
from echodzpro.products import export_interpretation
from echodzpro.radar_products import export_radar
from echodzpro.readers.io import CancellationToken, Cancelled
from echodzpro.readers.rsd_project import import_recording
from test_radar_053 import radar


def test_unreferenced(tmp_path):
    e = radar(tmp_path).entries[0]
    p = e.profile
    catalog = e.catalog.edit(1,manual_segment(p,[(0,20),(30,20)]))
    table = export_interpretation(p,tmp_path/"table.csv",catalog=catalog)
    with table.open(encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    assert len(rows)==31 and rows[15]["value"]==""
    assert rows[2]["unit"]=="ns" and float(rows[2]["value"])==250
    assert rows[2]["source"]==p.source.sha256 and rows[2]["dt_ns"]=="12.5"
    with pytest.raises(ValueError,match="CRS"):
        export_interpretation(p,tmp_path/"gps.kmz",catalog=catalog)
    arrays = export_radar(p,tmp_path/"raw.npz")
    with np.load(arrays,allow_pickle=False) as data:
        assert "processed" not in data and json.loads(str(data["metadata_json"]))["source_crs"] is None
        np.testing.assert_array_equal(data["valid"],p.valid_mask)
    with pytest.raises(FileExistsError):
        export_radar(p,arrays)
    token = CancellationToken()
    with pytest.raises(Cancelled):
        export_radar(p,tmp_path/"cancel.npz",token=token,progress=lambda *_:token.cancel())
    assert not (tmp_path/"cancel.npz").exists() and not list(tmp_path.glob(".echo-export-*"))


def test_real_gpr_readback(tmp_path):
    if not os.getenv("ECHODZPRO_GPR_TXT"):
        pytest.skip("Requires Cipreses A1")
    src = Path(os.environ["ECHODZPRO_GPR_TXT"])
    before = hashlib.sha256(src.read_bytes()).hexdigest()
    e = import_recording(src,dat_options=dict(samples=1024,dt_ns=12.5,gps_crs="EPSG:4326")).project.entries[0]
    p = e.profile
    stack = Stack().add(Operation.RADAR_DEWOW,(200,)).add(Operation.RADAR_BACKGROUND,())
    expected = stack.evaluate(p.amplitudes,p.valid_mask,fs=80e6,records=p.record_ids)
    arrays = export_radar(p,tmp_path/"A1.npz",stack=stack)
    with np.load(arrays,allow_pickle=False) as data:
        for key,value in dict(original=p.amplitudes,valid=p.valid_mask,time_ns=np.arange(1024)*12.5,
                              processed=expected,processed_valid=np.isfinite(expected),record_id=p.record_ids,
                              x=p.coordinates.x,y=p.coordinates.y,trace_axis_0=p.trace_axes[0].values).items():
            np.testing.assert_array_equal(data[key],value)
        info = json.loads(str(data["metadata_json"]))
        assert info["processing"]==stack.dump() and info["source_sha256"]==before
    lim = float(np.nanmax(abs(expected)))
    png = export_radar(p,tmp_path/"A1.png",stack=stack,levels=(-lim,lim))
    with Image.open(png) as im:
        assert im.size==(1002,1024)
        info = json.loads(im.info["EchoDZPRO"])
        assert info["dt_ns"]==12.5 and info["records"]==p.record_ids.tolist()
        pixels = np.asarray(im)
        np.testing.assert_array_equal(pixels[:,:,3]>0,np.isfinite(expected))
        valid = np.isfinite(expected)
        np.testing.assert_array_equal(pixels[:,:,0][valid],255-np.rint((expected[valid]+lim)/(2*lim)*255))
    cat = e.catalog.edit(1,manual_segment(p,[(0,20),(1001,20)]))
    mat = loadmat(export_interpretation(p,tmp_path/"a.mat",catalog=cat),simplify_cells=True)
    np.testing.assert_array_equal(mat["interpretation"]["value"],cat.project(1)[0])
    assert json.loads(mat["metadata_json"])["dt_ns"]==12.5
    for ext in (".txt",".kmz",".zip"):
        path = export_interpretation(p,tmp_path/("h"+ext),catalog=cat,horizon_id=1,percent=.1)
        if ext == ".txt":
            assert "Instrument_TWT_ns" in path.read_text() and before in path.read_text()
            xyz = np.loadtxt(path)
            assert xyz.shape==(3,) and xyz[2]==250
            continue
        with ZipFile(path) as z:
            meta = json.loads(z.read("metadata.json"))
            assert meta["exported"]==1 and meta["unit"]=="ns" and meta["source_sha256"]==before
            if ext == ".kmz":
                doc = ET.fromstring(z.read("doc.kml"))
                assert doc.find(".//{*}Data[@name='unit']/{*}value").text=="ns"
                np.testing.assert_allclose(np.fromstring(doc.find(".//{*}coordinates").text,sep=","),xyz[:2])
            else:
                with shapefile.Reader(str(path)) as reader:
                    assert reader.record(0)["unit"]=="ns" and reader.record(0)["value"]==250
                    np.testing.assert_allclose(reader.shape(0).points[0],xyz[:2])
    assert hashlib.sha256(src.read_bytes()).hexdigest()==before


def test_gpr_export_menu(tmp_path,qtbot,monkeypatch):
    from PySide6.QtWidgets import QInputDialog,QFileDialog,QMessageBox
    from echodzpro.ui.main import MainWindow
    from echodzpro.ui import qt_filter_form
    from echodzpro.ui.radar_display import RadarDisplay
    w = MainWindow()
    qtbot.addWidget(w,before_close_func=lambda widget:setattr(widget,"_dirty",False))
    w.track_plot.set_provider("none")
    w.show()
    project = radar(tmp_path)
    w.attach_project(project)
    w.plot.set_radar_display(RadarDisplay(30,.2,6))
    tool = w.plot.picking_tool
    tool.start("manual")
    g = w.plot.display_geometry
    for j in [0,30]:
        tool.select(g.x.origin+j*g.x.step,250.)
    tool.accept()
    assert w.actions["export_picking"].isEnabled()
    def fail(*args):
        raise AssertionError(str(args[1:]))
    monkeypatch.setattr(QMessageBox,"warning",fail)
    for product,ext in [("GPR arrays (NPZ)",".npz"),("GPR PNG (native grid)",".png"),("Interpretation CSV",".csv")]:
        def choose(parent,title,label,items,*args):
            assert title=="Export GPR" and product in items
            assert "Original SEG-Y" not in items
            return product,True
        path = tmp_path/("ui"+ext)
        monkeypatch.setattr(QInputDialog,"getItem",choose)
        monkeypatch.setattr(QFileDialog,"getSaveFileName",lambda *args:(str(path),""))
        w.actions["export"].trigger()
        assert path.is_file()
    with (tmp_path/"ui.csv").open(encoding="utf-8-sig") as f:
        assert float(next(csv.DictReader(f))["value"])==250
    def choose_format(window,title,fields,note):
        assert "instrument two-way time (ns)" in note
        return ".txt",100.
    monkeypatch.setattr(qt_filter_form,"parameters",choose_format)
    monkeypatch.setattr(QInputDialog,"getText",lambda *args:("EPSG:4326",True))
    path=tmp_path/"ui.txt"
    w.actions["export_picking"].trigger()
    assert np.loadtxt(path).shape==(30,3)
