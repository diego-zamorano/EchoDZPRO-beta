from echodzpro.scene3d.profile_information import profile_information
import os
import pytest


def test_information_labels_display_counts_and_preserves_unknown_reference():
    text=profile_information('line.rsd',{'modality':'Traditional'}, {'points':[[0,0,0],[1,1,0]]})
    assert 'Profile: line.rsd' in text and 'Mode: Traditional' in text
    assert 'Vertical reference: Unknown' in text
    assert 'Displayed navigation points: 2' in text
    assert 'acquisition points' not in text


def test_information_uses_only_supplied_reference_and_provenance():
    meta={'vertical_reference':'Relative range; not elevation','provenance':'Instrument samples','data_layer':'PROCESSED'}
    text=profile_information('local alias',meta,{'modality':'GPR','name':'original.txt'},local_crs='EPSG:32718')
    assert 'EPSG:32718' in text and 'Relative range; not elevation' in text
    assert 'PROCESSED' in text and 'Instrument samples' in text and 'Mode: GPR' in text
    assert 'Profile: local alias' in text and 'Source name: original.txt' in text


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_live_profile_information_and_fit_scene_actions(qtbot,monkeypatch):
    from PySide6.QtGui import QAction
    from PySide6.QtWidgets import QMessageBox,QInputDialog
    from echodzpro.scene3d.worker import create_window,validate_payload
    from test_scene3d_rsd_mode_visibility import example
    scene=example();original_name=scene['tracks'][0]['name']
    window=create_window(validate_payload(scene));qtbot.addWidget(window)
    window.show();window._vtk_widget.Initialize()
    row=next(row for row,_,_ in window._scene_layers
             if window._scene_layer_metadata.get(id(row),{}).get('kind')=='curtain')
    messages=[];monkeypatch.setattr(QMessageBox,'information',lambda parent,title,text:messages.append((title,text)))
    menu=window._make_layer_menu(row)
    info=menu.findChild(QAction,'profileInformation3D');fit=menu.findChild(QAction,'fitScene3D')
    assert info is not None and fit is not None
    info.trigger()
    assert messages and 'Traditional' in messages[0][1] and 'Relative acoustic range' in messages[0][1]
    rename=menu.findChild(QAction,'changeLocalName3D');assert rename is not None
    monkeypatch.setattr(QInputDialog,'getText',lambda *args,**kwargs:('Local profile',True))
    rename.trigger();assert row.text(0)=='Traditional — Local profile' and scene['tracks'][0]['name']==original_name
    linked=[target for target,_,_ in window._scene_layers
            if window._scene_layer_metadata.get(id(target),{}).get('entry_id')=='0-Traditional']
    assert linked and all('Local profile' in target.text(0) for target in linked)
    camera=window._vtk_renderer.GetActiveCamera();camera.SetFocalPoint(1000.,1000.,1000.)
    fit.trigger();assert camera.GetFocalPoint()!=(1000.,1000.,1000.)
    window.close()
