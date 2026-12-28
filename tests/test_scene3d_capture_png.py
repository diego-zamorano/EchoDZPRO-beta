import os
import pytest

from echodzpro.scene3d.capture import save_viewport_png


def test_capture_rejects_oversized_viewport_without_touching_destination(tmp_path):
    class TooLarge:
        def GetSize(self):return (5000,5000)
    path=tmp_path/'existing.png';path.write_bytes(b'unchanged')
    with pytest.raises(ValueError,match='budget'):
        save_viewport_png(TooLarge(),path,'relative plane',max_pixels=10000)
    assert path.read_bytes()==b'unchanged'


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK test not requested')
def test_capture_png_contains_complete_view_and_reference(qtbot,tmp_path):
    from PySide6.QtGui import QImage
    from echodzpro.scene3d.worker import create_window
    payload={'version':1,'tracks':[{'name':'Profile','modality':'Seismics',
        'points':[[0,0,0],[10,3,0]],'segments':[[0,2]],'active':True,'color':'#ffba08'}]}
    window=create_window(payload);qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    render=window._vtk_widget.GetRenderWindow();render.Render()
    camera=render.GetRenderers().GetFirstRenderer().GetActiveCamera()
    camera_before=(camera.GetPosition(),camera.GetFocalPoint(),camera.GetViewUp(),camera.GetClippingRange())
    width,height=render.GetSize();path=tmp_path/'scene.png'
    reference='Relative plane; not a water level. Imagery: Esri and contributors.'
    captured_w,captured_h,scale=save_viewport_png(render,path,reference)
    image=QImage(str(path))
    assert scale==2 and (captured_w,captured_h)==(2*width,2*height)
    assert image.width()==captured_w and image.height()>captured_h
    assert image.text('Description')==reference
    assert (camera.GetPosition(),camera.GetFocalPoint(),camera.GetViewUp(),camera.GetClippingRange())==camera_before
    assert len({image.pixelColor(x,y).rgb() for x in range(0,captured_w,11)
                for y in range(0,captured_h,11)})>1
    assert window._vertical_exaggeration==1.
    window.close()


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK test not requested')
def test_export_menu_saves_png_with_proposed_original_name(qtbot,tmp_path,monkeypatch):
    from PySide6.QtWidgets import QFileDialog, QMessageBox, QPushButton
    from PySide6.QtGui import QImage
    from echodzpro.scene3d.worker import create_window
    payload={'version':1,'tracks':[{'name':'original.rsd','modality':'Seismics',
        'points':[[0,0,0],[10,3,0]],'segments':[[0,2]],'active':True,'color':'#ffba08'}]}
    window=create_window(payload);qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    received=[];messages=[];path=tmp_path/'chosen'
    def choose(parent,title,proposed,filters):
        received.append(proposed);return (str(path),'PNG image (*.png)')
    monkeypatch.setattr(QFileDialog,'getSaveFileName',choose)
    monkeypatch.setattr(QMessageBox,'information',lambda *args:messages.append(args[-1]))
    monkeypatch.setattr(QMessageBox,'warning',lambda *args:pytest.fail(args[-1]))
    menu=window.findChild(QPushButton,'exportScene3D').menu()
    next(action for action in menu.actions() if action.text()=='Image PNG…').trigger()
    assert received==['original.rsd_3D.png'] and (tmp_path/'chosen.png').is_file() and messages
    assert 'Vertical exaggeration: 1×' in QImage(str(tmp_path/'chosen.png')).text('Description')
    window.close()


@pytest.mark.skipif(not (os.getenv('ECHODZPRO_TEST_3D') and os.getenv('ECHODZPRO_TEST_RSD')),
                    reason='Real RSD and native VTK required')
def test_real_sidevu_projection_png_preserves_source(qtbot,tmp_path):
    import hashlib
    from pathlib import Path
    from PySide6.QtGui import QImage
    from echodzpro.readers.traditional import import_rsd
    from echodzpro.scene3d.launch import _payload
    from echodzpro.scene3d.worker import create_window
    path=Path(os.environ['ECHODZPRO_TEST_RSD'])
    def digest():
        with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').digest()
    before=digest();project=import_rsd(path,cache_directory=tmp_path).project
    sides=tuple(e for e in project.entries if str(e.profile.modality)=='SideVu')
    active=sides[0];refs={e.profile.source:'EPSG:4326' for e in sides}
    scene=_payload((active,),{active.profile.source:'EPSG:4326'},active.id,
                   side_inputs=(sides,refs,active.id))
    window=create_window(scene);qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    path_out=tmp_path/'sidevu_3D.png'
    w,h,scale=save_viewport_png(window._vtk_widget.GetRenderWindow(),path_out,
                                'Approximate SideVu plane; not measured bathymetry.')
    image=QImage(str(path_out))
    assert image.width()==w and image.height()>h and scale==2
    assert len({image.pixelColor(x,y).rgb() for x in range(0,w,13) for y in range(0,h,13)})>10
    assert digest()==before
    window.close()
