import numpy as np
import os
import hashlib
from pathlib import Path
import pytest
from PySide6.QtCore import Qt

from echodzpro.annotations import Mark
from echodzpro.projects import Project
from echodzpro.projects.merge import make_ordered_plan, write_merge, read_archive
from echodzpro.readers.rsd_project import import_recording
from echodzpro.ui.main import MainWindow
from echodzpro.ui.qt_merge import MergeDialog
from echodzpro.ui.qt_tiles import TileLayer
from test_merge_026 import file


def test_reverse_merge_preserves_samples_coordinates_picks_and_annotations(tmp_path):
    a = file(tmp_path, 'a.txt', 1, 30)
    b = file(tmp_path, 'b.txt', 5, 30.024)
    before = [e.path.read_bytes() for e in (a,b)]
    plan = make_ordered_plan((a,b), ((0,4),(1,4)), gap_spacing=100000, reverse=(False,True))
    out = tmp_path/'merged.sgy'
    write_merge(plan, out, annotations={b.id:(Mark('waypoint','#ff0000',((1.,.25),),'B'),)})
    result = import_recording(out).project.entries[0]
    p = result.profile
    np.testing.assert_array_equal(p.amplitudes, np.c_[a.profile.amplitudes, b.profile.amplitudes[:,1:4][:,::-1]])
    np.testing.assert_allclose(p.coordinates.y[4:], b.profile.coordinates.y[1:4][::-1])
    assert len(result.catalog.get(1).picks)==7
    archive = read_archive(out, p.source.sha256)
    assert archive['sources'][1]['records'] == list(map(int,b.profile.record_ids[1:4][::-1]))
    assert archive['sources'][1]['direction']=='reverse'
    assert archive['annotations'][0]['points'][0][0] == 6
    assert before == [e.path.read_bytes() for e in (a,b)]


def test_selection_order_direction_undo_and_map_selection(tmp_path,qtbot,monkeypatch):
    entries=[file(tmp_path,f'{i}.txt',1+i*5,30+i*.2) for i in range(4)]
    monkeypatch.setattr(TileLayer,'schedule',lambda *args:None)
    window=MainWindow(); qtbot.addWidget(window); window.attach_project(Project(entries))
    dialog=MergeDialog(window); qtbot.addWidget(dialog)
    dialog.select_all(False)
    for row in (3,1,2,0): dialog.table.item(row,0).setCheckState(Qt.CheckState.Checked)
    assert [dialog.values[i][0].value() for i in (3,1,2,0)] == [1,2,3,4]
    button=dialog.directions[0]
    assert button.text()=='→' and '#1565c0' in button.styleSheet()
    button.click()
    assert button.text()=='←' and '#c62828' in button.styleSheet()
    assert dialog.plan.reverse == (False,False,False,True)
    dialog.undo_selection()
    assert not button.isChecked() and button.text()=='→'
    dialog.redo_selection()
    assert button.isChecked() and button.text()=='←'
    dialog.table.item(1,0).setCheckState(Qt.CheckState.Unchecked)
    assert [dialog.values[i][0].value() for i in (3,2,0,1)] == [1,2,3,0]
    dialog.table.item(1,0).setCheckState(Qt.CheckState.Checked)
    assert dialog.values[1][0].value()==4


def test_radar_reverse_roundtrip_retains_trace_metadata(tmp_path):
    from dataclasses import replace
    from echodzpro.projects.radar_merge import merge_radar
    source=tmp_path/'radar.txt'
    source.write_bytes(b'TRAZA T180025.00 S3435.69895 W07021.55442 Z3199.5 0x000000010000000200000003\n'
                       b'TRAZA T180027.00 S3435.69894 W07021.55441 Z3199.5 0xFFFFFFFE00000004\n')
    entry=import_recording(source,dat_options={'samples':3,'dt_ns':12.5}).project.entries[0]
    path,meta=merge_radar([entry,replace(entry,id='two')],[(0,2),(0,2)],tmp_path/'radar.sgy',reverse=(False,True))
    profile=import_recording(path).project.entries[0].profile
    expected=np.c_[entry.profile.amplitudes,entry.profile.amplitudes[:,::-1]]
    valid=np.c_[entry.profile.valid_mask,entry.profile.valid_mask[:,::-1]]
    np.testing.assert_array_equal(profile.valid_mask,valid)
    np.testing.assert_array_equal(profile.amplitudes[valid],expected[valid])
    np.testing.assert_array_equal(profile.coordinates.y[2:],entry.profile.coordinates.y[::-1])
    assert meta[1]['record_ids']==entry.profile.record_ids[::-1].tolist()


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TODOS_SANTOS'),reason='Real data not configured')
def test_reverse_real_todos_los_santos(tmp_path):
    from echodzpro.readers.bubbles_txt import import_bubbles_txt
    from echodzpro.projects.merge import utc_values
    base=Path(os.environ['ECHODZPRO_TODOS_SANTOS'])
    paths=[base/f'bp_trz_2024-01-19_{time}.txt' for time in ('12-45-06','13-31-09')]
    def digest(path):
        with path.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
    before=[digest(p) for p in paths]
    entries=[import_bubbles_txt(p,cache_directory=tmp_path).project.entries[0] for p in paths]
    plan=make_ordered_plan(entries,[(0,50),(0,50)],reverse=(False,True),gap_spacing=100000)
    output=tmp_path/'reverse.sgy'; write_merge(plan,output)
    result=import_recording(output,cache_directory=tmp_path).project.entries[0].profile
    p=entries[1].profile; valid=p.valid_mask[:,:50][:,::-1]
    np.testing.assert_array_equal(result.valid_mask[:p.shape[0],50:100],valid)
    np.testing.assert_array_equal(result.amplitudes[:p.shape[0],50:100][valid],p.amplitudes[:,:50][:,::-1][valid])
    np.testing.assert_allclose(result.coordinates.y[50:100],p.coordinates.y[:50][::-1])
    np.testing.assert_allclose(result.trace_axes[0].values[50:100],utc_values(entries[1],allow_partial=True)[:50][::-1]%86400,equal_nan=True)
    assert read_archive(output,result.source.sha256)['sources'][1]['records'] == p.record_ids[:50][::-1].tolist()
    assert [digest(p) for p in paths]==before
