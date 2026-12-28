import hashlib
import os
from pathlib import Path

import numpy as np
import pytest


@pytest.mark.skipif(not (os.getenv('ECHODZPRO_TEST_3D') and os.getenv('ECHODZPRO_TEST_TXT')),
                    reason='Native VTK and real Bubbles TXT are required')
def test_real_curtain_payload_and_vtk(qtbot,tmp_path):
    from echodzpro.readers.bubbles_txt import read_bubbles_txt
    from echodzpro.projects import Entry
    from echodzpro.scene3d.launch import _payload
    from echodzpro.scene3d.worker import create_window, validate_payload
    path=Path(os.environ['ECHODZPRO_TEST_TXT'])
    def digest():
        with path.open('rb') as f:return hashlib.file_digest(f,'sha256').digest()
    before=digest()
    original=read_bubbles_txt(path,cache_directory=tmp_path).profile
    # The earliest traces can share GPS coordinates; use a longer real span
    # so the picking test can find a nondegenerate, identifiable segment.
    profile=original.take_traces(np.arange(min(512,original.shape[1])))
    entry=Entry.create('real',path,profile)
    payload=_payload((entry,),{profile.source:'EPSG:4326'},entry.id,
                     curtain_options={entry.id:(1500.,None,99.,False)})
    assert validate_payload(payload) is payload
    assert len(payload['curtains'])==1 and len(payload['curtains'][0]['faces'])>0
    window=create_window(payload); qtbot.addWidget(window); window.show()
    window._vtk_widget.Initialize(); window._vtk_widget.GetRenderWindow().Render()
    groups=[window._scene_layers_tree.topLevelItem(i) for i in range(window._scene_layers_tree.topLevelItemCount())]
    group=next(g for g in groups if g.text(0)=='Seismic curtains')
    assert group.child(0).text(0)==path.name and window._scene_layer_metadata[id(group.child(0))]['data_layer']=='ORIGINAL'
    record=next(record for record in window._scene_layers if record[0] is group.child(0))
    assert record[1].GetMapper().GetInput().GetNumberOfPolys()==len(payload['curtains'][0]['faces'])
    from test_scene3d_real_pick_helper import assert_curtain_click
    hit,trace=assert_curtain_click(window,entry,payload,'EPSG:4326',record[1])
    from echodzpro.projects import Project
    from echodzpro.scene3d.launch import SceneProcess
    from echodzpro.ui.main import MainWindow
    from echodzpro.ui.qt_tiles import TileLayer
    # Offline validation: no requests are needed to synchronize views.
    from unittest.mock import patch
    with patch.object(TileLayer,'schedule',lambda *args:None):
        main=MainWindow();qtbot.addWidget(main,before_close_func=lambda obj:setattr(obj,'_dirty',False))
        project=Project([entry]);main.attach_project(project);main.show()
        reference=main.track_plot.source_reference(profile)
        assert reference=='EPSG:4326'
        controller=SceneProcess(main);controller._cursor_scene=payload
        controller._scene_entries[entry.id]=(profile,reference,project)
        axis=main.plot.display_geometry.x;target=axis.coordinate(trace)
        view=main.plot.getViewBox().viewRange()
        main.plot._set_range(((axis.coordinate(profile.shape[1]-20),axis.coordinate(profile.shape[1]-1)),tuple(view[1])))
        controller._select_from_scene(entry.id,hit)
        left,right=main.plot.getViewBox().viewRange()[0]
        assert left<=target<=right and main.session.active.id==entry.id
        controller._cleanup();main._dirty=False;main.close()
    assert digest()==before
    window._vtk_widget.close()
