import os
import pytest


def test_selection_message_is_parsed_and_invalid_messages_are_ignored(qtbot,monkeypatch):
    from echodzpro.scene3d.launch import SceneProcess
    from echodzpro.ui.main import MainWindow
    window=MainWindow();qtbot.addWidget(window,before_close_func=lambda obj:setattr(obj,'_dirty',False))
    controller=SceneProcess(window);received=[]
    monkeypatch.setattr(controller,'_select_from_scene',lambda entry,hit:received.append((entry,hit)))
    class Socket:
        def readAll(self):return (b'SELECT:{"entry_id":"one"}\nSELECT:bad\n'
            b'SELECT:{"entry_id":"two","other":1}\n'
            b'SELECT:{"entry_id":"two","hit":{"cell":1,"sub":2,"xy":[3,4]}}\n')
        def deleteLater(self):pass
    controller.socket=Socket();controller._receive()
    assert received==[('one',None),('two',{'cell':1,'sub':2,'xy':[3,4]})]
    controller._cleanup()


def test_selection_requires_confirmation_and_revalidates(qtbot,monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from echodzpro.scene3d.launch import SceneProcess
    from echodzpro.ui.main import MainWindow
    window=MainWindow();qtbot.addWidget(window,before_close_func=lambda obj:setattr(obj,'_dirty',False))
    window.open_demo();first=window.session.active;second=window.session.entries[-1]
    controller=SceneProcess(window);ref=window.track_plot.source_reference(second.profile)
    controller._scene_entries[second.id]=(second.profile,ref,window.session.project)
    monkeypatch.setattr(QMessageBox,'question',lambda *args:QMessageBox.StandardButton.No)
    controller._select_from_scene(second.id);assert window.session.active.id==first.id
    def stale(*args):
        controller._scene_entries.clear()
        return QMessageBox.StandardButton.Yes
    monkeypatch.setattr(QMessageBox,'question',stale)
    controller._select_from_scene(second.id);assert window.session.active.id==first.id
    controller._scene_entries[second.id]=(second.profile,ref,window.session.project)
    monkeypatch.setattr(QMessageBox,'question',lambda *args:QMessageBox.StandardButton.Yes)
    controller._select_from_scene(second.id);assert window.session.active.id==second.id
    controller._cleanup()


def test_active_navigation_hit_centers_2d_view(qtbot):
    from echodzpro.scene3d.launch import SceneProcess,_payload
    from echodzpro.ui.main import MainWindow
    window=MainWindow();qtbot.addWidget(window,before_close_func=lambda obj:setattr(obj,'_dirty',False));window.open_demo()
    entry=window.session.active;ref=window.track_plot.source_reference(entry.profile)
    controller=SceneProcess(window);controller._cursor_scene=_payload([entry],{entry.profile.source:ref},entry.id)
    controller._scene_entries[entry.id]=(entry.profile,ref,window.session.project)
    track=controller._cursor_scene['tracks'][0];i=60;xy=track['points'][i][:2]
    ranges=window.plot.getViewBox().viewRange();window.plot._set_range(((0,20),tuple(ranges[1])))
    controller._select_from_scene(entry.id,{'cell':0,'sub':i,'xy':xy})
    axis=window.plot.display_geometry.x
    assert abs(sum(window.plot.getViewBox().viewRange()[0])/2-axis.coordinate(i))<.01
    window.plot._set_range(((0,20),tuple(ranges[1])))
    a,b=track['points'][i][:2],track['points'][i+1][:2]
    controller._select_from_scene(entry.id,{'kind':'curtain','xy':a,'ends':[a,b]})
    assert abs(sum(window.plot.getViewBox().viewRange()[0])/2-axis.coordinate(i))<.01
    window.plot._set_range(((0,20),tuple(ranges[1])))
    controller._select_from_scene(entry.id,{'kind':'line','xy':a,'ends':[a,b],
                                             'traces':[track['positions'][i],track['positions'][i+1]]})
    assert abs(sum(window.plot.getViewBox().viewRange()[0])/2-axis.coordinate(track['positions'][i]))<.01
    window.plot._set_range(((0,20),tuple(ranges[1])))
    controller._select_from_scene(entry.id,{'kind':'line','xy':a,'ends':[a,b],
                                             'traces':[track['positions'][i+1],track['positions'][i]]})
    assert 'could not be matched reliably' in window.statusBar().currentMessage()
    assert abs(sum(window.plot.getViewBox().viewRange()[0])/2-axis.coordinate(track['positions'][i]))>.1
    controller._cleanup()


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK not requested')
def test_click_selection_ignores_drags_and_hidden_actors():
    from echodzpro.scene3d.profile_selection import ProfileSelectionTool
    class Interactor:
        position=(0,0)
        def __init__(self):self.removed=[];self.n=0
        def AddObserver(self,*args):self.n+=1;return self.n
        def RemoveObserver(self,value):self.removed.append(value)
        def GetEventPosition(self):return self.position
    class Actor:
        def __init__(self,visible):self.visible=visible
        def GetVisibility(self):return self.visible
    class Picker:
        def SetTolerance(self,value):pass
        def InitializePickList(self):self.items=[]
        def PickFromListOn(self):pass
        def AddPickList(self,actor):self.items.append(actor)
        def Pick(self,*args):return bool(self.items)
        def GetActor(self):return self.items[0]
        def GetCellId(self):return 0
        def GetSubId(self):return 0
        def GetPickPosition(self):return (1.,2.,0.)
    visible=Actor(True);hidden=Actor(False);interactor=Interactor();picker=Picker();selected=[]
    tool=ProfileSelectionTool(interactor,None,lambda:[(visible,'a',True),(hidden,'b',True)],lambda *value:selected.append(value),lambda value:None,picker=picker)
    tool.set_enabled(True);tool._press(None,None);interactor.position=(3,4);tool._release(None,None)
    assert selected==[('a',{'cell':0,'sub':0,'xy':[1.,2.]})] and picker.items==[visible]
    tool._press(None,None);interactor.position=(20,20);tool._release(None,None)
    assert len(selected)==1
    tool.set_enabled(False);tool._press(None,None);tool._release(None,None);assert len(selected)==1
    tool.close();assert interactor.removed==[1,2]


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK not requested')
def test_profile_selection_and_measurement_are_exclusive(qtbot):
    from echodzpro.scene3d.launch import _payload
    from echodzpro.scene3d.worker import create_window
    from test_scene3d_waypoints import example
    entry=example();payload=_payload([entry],{entry.profile.source:'EPSG:4326'},entry.id)
    window=create_window(payload);qtbot.addWidget(window)
    window._profile_selection_button.setChecked(True)
    assert window._profile_selection_tool.enabled
    window._measurement_button.setChecked(True)
    assert not window._profile_selection_button.isChecked() and window._measurement_tool.enabled
    window._profile_selection_button.setChecked(True)
    assert not window._measurement_button.isChecked() and window._profile_selection_tool.enabled
    window.close()


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK not requested')
def test_vtk_navigation_pick_contains_rendered_cell(qtbot):
    from echodzpro.scene3d.launch import _payload
    from echodzpro.scene3d.worker import create_window
    from test_scene3d_waypoints import example
    entry=example();payload=_payload([entry],{entry.profile.source:'EPSG:4326'},entry.id)
    window=create_window(payload);qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    renderer=window._vtk_widget.GetRenderWindow().GetRenderers().GetFirstRenderer()
    renderer.ResetCamera();window._vtk_widget.GetRenderWindow().Render()
    point=payload['tracks'][0]['points'][0];renderer.SetWorldPoint(*point,1.);renderer.WorldToDisplay()
    x,y,_=renderer.GetDisplayPoint();interactor=window._vtk_widget.GetRenderWindow().GetInteractor()
    interactor.SetEventPosition(round(x),round(y));seen=[];window._profile_selection_callback=lambda *args:seen.append(args)
    tool=window._profile_selection_tool;tool.set_enabled(True);tool._press(None,None);tool._release(None,None)
    assert seen and seen[0][0]==entry.id and seen[0][1]['cell']>=0 and seen[0][1]['sub']>=0
    window.close()


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK not requested')
def test_vtk_polyline_subcell_identifies_segment(qtbot):
    from echodzpro.scene3d.launch import _payload
    from echodzpro.scene3d.worker import create_window
    from echodzpro.ui.demo import demo_project
    project,_=demo_project();entry=project.entries[0];payload=_payload([entry],{entry.profile.source:None},entry.id)
    window=create_window(payload);qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    renderer=window._vtk_widget.GetRenderWindow().GetRenderers().GetFirstRenderer()
    renderer.ResetCamera();camera=renderer.GetActiveCamera()
    # Resolve traces only when the viewport has sufficient pixel resolution.
    # At a full-track zoom, a single pixel may span several traces and the
    # resolver intentionally rejects an ambiguous position.
    points=payload['tracks'][0]['points'];i=60;point=[.8*a+.2*b for a,b in zip(points[i],points[i+1])]
    camera.SetParallelProjection(True);camera.SetParallelScale(10.)
    camera.SetPosition(point[0],point[1],400);camera.SetFocalPoint(point[0],point[1],0);camera.SetViewUp(0,1,0)
    renderer.ResetCameraClippingRange();window._vtk_widget.GetRenderWindow().Render()
    renderer.SetWorldPoint(*point,1.);renderer.WorldToDisplay();x,y,_=renderer.GetDisplayPoint()
    interactor=window._vtk_widget.GetRenderWindow().GetInteractor();interactor.SetEventPosition(round(x),round(y))
    seen=[];window._profile_selection_callback=lambda *args:seen.append(args)
    tool=window._profile_selection_tool;tool.set_enabled(True);tool._press(None,None);tool._release(None,None)
    assert seen and seen[0][1]['cell']==0 and abs(seen[0][1]['sub']-i)<=3
    from echodzpro.scene3d.navigation_selection import trace_for_hit
    selected=trace_for_hit(entry.profile,None,payload,entry.id,seen[0][1])
    assert selected is not None and abs(selected-i)<=4
    window.close()


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK not requested')
def test_vtk_curtain_click_identifies_source_interval(qtbot):
    from echodzpro.scene3d.worker import create_window
    from echodzpro.scene3d.navigation_selection import trace_for_hit
    from test_scene3d_curtain_integration import scene_payload
    from test_scene3d_navigation_selection import profile
    payload=scene_payload();entry_id=payload['tracks'][0]['entry_id']
    window=create_window(payload);qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    renderer=window._vtk_renderer;camera=renderer.GetActiveCamera()
    camera.SetPosition(5.,-25.,-2.);camera.SetFocalPoint(5.,0.,-2.);camera.SetViewUp(0,0,1)
    renderer.ResetCameraClippingRange();window._vtk_widget.GetRenderWindow().Render()
    renderer.SetWorldPoint(5.3,0.,-2.2,1.);renderer.WorldToDisplay();x,y,_=renderer.GetDisplayPoint()
    interactor=window._vtk_interactor;interactor.SetEventPosition(round(x),round(y))
    seen=[];window._profile_selection_callback=lambda *args:seen.append(args)
    tool=window._profile_selection_tool;tool.set_enabled(True);tool._press(None,None);tool._release(None,None)
    assert seen and seen[0][0]==entry_id and seen[0][1]['kind']=='curtain'
    # Adaptive curtain geometry may span several original traces. The picked
    # source interval must contain the hit, which is resolved below against
    # the full, un-decimated navigation rather than the mesh vertices.
    first,last=sorted(seen[0][1]['traces'])
    assert first <= 5 < last
    index=trace_for_hit(profile(range(12),[0]*12),None,payload,entry_id,seen[0][1])
    assert index==5
    window.close()
