import numpy as np
import pytest
from echodzpro import filter_presets
from echodzpro.processing import Stack, Operation


def test_portable_recipe(tmp_path):
    path = tmp_path/"sample.efilters.json"
    recipe = Stack().add(Operation.GAIN,2).properties(1,locked=True,visible=False)
    path.write_bytes(filter_presets.encode(recipe))
    assert filter_presets.read(path) == recipe
    for data in (b'{"schema":1,"schema":1}',b'{}',b" "* (filter_presets.LIMIT+1)):
        path.write_bytes(data)
        with pytest.raises(ValueError):
            filter_presets.read(path)


def test_compare_and_preset(qtbot,monkeypatch,tmp_path):
    from PySide6.QtWidgets import QFileDialog,QDialog
    import pyqtgraph as pg
    from echodzpro.ui.main import MainWindow
    w=MainWindow()
    qtbot.addWidget(w,before_close_func=lambda window:setattr(window,"_dirty",False))
    w.open_demo()
    panel=w.processing_panel
    assert not panel.load_preset.isEnabled()
    w.profiles.setCurrentRow(4)
    assert panel.command(lambda s:s.add(Operation.GAIN,2))
    path=tmp_path/"gain.efilters.json"
    monkeypatch.setattr(QFileDialog,"getSaveFileName",lambda *args:(str(path),""))
    monkeypatch.setattr(QFileDialog,"getOpenFileName",lambda *args:(str(path),""))
    panel.save_preset.trigger()
    assert path.is_file()
    panel.load_preset.trigger()
    assert [l.id for l in panel.history().current.layers]==[1,2]
    w.actions["undo"].trigger()
    assert len(panel.history().current.layers)==1
    w.actions["redo"].trigger()
    stack=panel.history().current
    invalid=Stack().add(Operation.FFT_BP,(100,1e7,10))
    path.write_bytes(filter_presets.encode(invalid))
    cursor=w.history.cursor
    panel.preset(False)
    assert panel.history().current is stack and w.history.cursor==cursor
    from echodzpro.horizon_layers import Frozen
    from echodzpro.processing import Layer
    frozen=Frozen.capture(w.session.active.catalog,[1],1,allow_empty=True)
    with pytest.raises(ValueError,match="source profile"):
        filter_presets.encode(Stack((Layer(1,Operation.TOP,frozen,visible=False),),2))
    seen=[]
    def compare(dialog):
        views=dialog.findChildren(pg.PlotWidget)
        images=[next(i for i in view.items() if isinstance(i,pg.ImageItem)) for view in views]
        assert len(images)==2
        np.testing.assert_allclose(images[0].image*2,images[1].image)
        np.testing.assert_equal(images[0].levels,images[1].levels)
        np.testing.assert_equal(images[0].lut,images[1].lut)
        seen.append(True)
        return 0
    monkeypatch.setattr(QDialog,"exec",compare)
    panel.compare()
    assert seen and panel.history().current is stack
