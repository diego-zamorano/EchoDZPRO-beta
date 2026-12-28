from PySide6.QtWidgets import QFileDialog, QMessageBox, QProgressBar
from echodzpro.readers.io import CancellationToken
from echodzpro.readers.radar_reflex import read_radar
from echodzpro.radar_segy import read_radar_segy
from echodzpro.projects import Project
from echodzpro.projects.model import Entry
from echodzpro.ui.main import MainWindow
from echodzpro.ui.qt_tiles import TileLayer
from echodzpro.ui.qt_cut import RadarCutDialog
import echodzpro.ui.qt_cut as cut_ui
import os
import hashlib
import numpy as np
import pytest


def test_cut_airborne_preserves_reflex_delays(tmp_path, qtbot, monkeypatch):
    import struct
    raw=bytearray(2196)
    for i,v in ((13,b'METER'),(14,b'ns')):
        pos=(i-1)*21; raw[pos]=len(v); raw[pos+1:pos+1+len(v)]=v
    integers=[0]*16; integers[0]=4; integers[8]=3
    floats=[0.]*20; floats[1]=2.5; floats[2]=10.
    struct.pack_into('<16h2i20f',raw,420,*integers,3,0,*floats)
    (tmp_path/'line.PAR').write_bytes(raw)
    records=bytearray()
    for i in range(3):
        h=bytearray(154); struct.pack_into('<ii',h,0,i+1,4)
        struct.pack_into('<f',h,34,i*2.5); struct.pack_into('<dd',h,70,930000+i,6160000+i)
        records.extend(h); records.extend(struct.pack('<5f',*(i*10+j for j in range(5))))
    (tmp_path/'line.DAT').write_bytes(records)
    path = tmp_path/'line.DAT'
    p = read_radar(path).profile
    original = path.read_bytes()
    monkeypatch.setattr(TileLayer, 'schedule', lambda *args: None)
    w = MainWindow(); qtbot.addWidget(w)
    w.attach_project(Project([Entry.create('test', path, p)]))
    dialog = RadarCutDialog(w, w.session.project.entries[0]); qtbot.addWidget(dialog)
    out = tmp_path/'cut.sgy'
    monkeypatch.setattr(QFileDialog, 'getSaveFileName', lambda *a, **kw: (str(out), ''))
    monkeypatch.setattr(QMessageBox, 'information', lambda *a, **kw: None)
    monkeypatch.setattr(QMessageBox, 'question', lambda *a, **kw: QMessageBox.StandardButton.No)
    monkeypatch.setattr(QMessageBox, 'warning', lambda *a, **kw: (_ for _ in ()).throw(AssertionError(str(a))))
    class Immediate:
        def __init__(self, job, parent): self.job=job; self.bar=QProgressBar(parent)
        def execute(self): return self.job(CancellationToken(), lambda *a: None)
        def deleteLater(self): self.bar.deleteLater()
    monkeypatch.setattr(cut_ui, 'ExportDialog', Immediate)
    dialog.first.setValue(2); dialog.last.setValue(3); dialog._keep()
    q=read_radar_segy(out)
    assert q.trace_headers == p.trace_headers[154:]
    assert path.read_bytes()==original
    out.write_bytes(b'previous output')
    answers=iter([QMessageBox.StandardButton.Yes,QMessageBox.StandardButton.Yes])
    monkeypatch.setattr(QMessageBox,'question',lambda *a,**kw:next(answers))
    imported=[]
    monkeypatch.setattr(w,'_import_transaction',lambda paths,operation,**kw:imported.append((paths,operation,kw)))
    dialog._keep()
    assert read_radar_segy(out).trace_headers == p.trace_headers[154:]
    assert imported==[([str(out)],'append',{'focus_imported':True})]


@pytest.mark.parametrize('env,kind', [('ECHODZPRO_GPR_TXT','gpr'), ('ECHODZPRO_AIR_REFLEX','air')])
def test_real_radar_cut_dialog(tmp_path, qtbot, monkeypatch, env, kind):
    name=os.environ.get(env)
    if not name: pytest.skip(f'{env} not configured')
    from pathlib import Path
    from echodzpro.readers.gpr_txt import read_gpr_txt
    from echodzpro.readers.radar_reflex import read_radar
    path=Path(name)
    def digest():
        with path.open('rb') as f: return hashlib.file_digest(f, 'sha256').hexdigest()
    before=digest()
    p=(read_gpr_txt(path,samples=1024,dt_ns=12.5,gps_crs='EPSG:4326').profile if kind=='gpr'
       else read_radar(path,cache_directory=tmp_path).profile)
    monkeypatch.setattr(TileLayer,'schedule',lambda *args: None)
    w=MainWindow(); qtbot.addWidget(w); w.attach_project(Project([Entry.create('real',path,p)]))
    d=RadarCutDialog(w,w.session.project.entries[0]); qtbot.addWidget(d)
    out=tmp_path/'segment.sgy'
    monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *a,**kw:(str(out),''))
    monkeypatch.setattr(QMessageBox,'information',lambda *a,**kw:None)
    monkeypatch.setattr(QMessageBox,'question',lambda *a,**kw:QMessageBox.StandardButton.No)
    monkeypatch.setattr(QMessageBox,'warning',lambda *a,**kw:pytest.fail(str(a)))
    class Immediate:
        def __init__(self,job,parent): self.job=job; self.bar=QProgressBar(parent)
        def execute(self): return self.job(CancellationToken(),lambda *a:None)
        def deleteLater(self): self.bar.deleteLater()
    monkeypatch.setattr(cut_ui,'ExportDialog',Immediate)
    d.first.setValue(321 if kind=='gpr' else 51)
    d.last.setValue(332 if kind=='gpr' else 60)
    start,stop=d.first.value()-1,d.last.value()
    d._keep()
    q=read_radar_segy(out); expected=p.take_traces(range(start,stop))
    np.testing.assert_array_equal(q.valid_mask,expected.valid_mask)
    np.testing.assert_array_equal(q.amplitudes[q.valid_mask],expected.amplitudes[expected.valid_mask])
    assert q.trace_headers==expected.trace_headers and digest()==before
