"""Shared camera presets and one session-only bookmark for 3D views."""


def install_sonar_navigation(interactor, *, viewport=None):
    """Use SonarDZPRO gestures without changing scene or global Qt settings.

    Left/right drag pan, middle-button drag orbits, and the wheel zooms. The
    Orbit about the picked surface point when available; on empty space retain
    the camera target. Camera movement never changes the underlying geometry.
    """
    from vtkmodules.vtkInteractionStyle import vtkInteractorStyleTrackballCamera
    from vtkmodules.vtkRenderingCore import vtkCellPicker
    style=vtkInteractorStyleTrackballCamera()
    picker=vtkCellPicker();picker.SetTolerance(.002)
    orbit={'pivot':None,'renderer':None,'active':False}
    def cursor(panning):
        if viewport is None:return
        from PySide6.QtCore import Qt
        viewport.setCursor(Qt.CursorShape.ClosedHandCursor if panning else Qt.CursorShape.ArrowCursor)
    def pan_start(*_):cursor(True);style.OnMiddleButtonDown()
    def pan_stop(*_):style.OnMiddleButtonUp();cursor(False)
    def orbit_start(*_):
        x,y=interactor.GetEventPosition()
        renderer=interactor.FindPokedRenderer(x,y)
        orbit.update(active=True,renderer=renderer,pivot=None)
        if renderer is not None and picker.Pick(x,y,0,renderer) and picker.GetCellId()>=0:
            orbit['pivot']=tuple(picker.GetPickPosition())
        style.OnLeftButtonDown()
    def orbit_stop(*_):
        style.OnLeftButtonUp();orbit.update(active=False,pivot=None,renderer=None);cursor(False)
    def mouse_move(*_):
        renderer=orbit['renderer']
        camera=renderer.GetActiveCamera() if orbit['active'] and renderer is not None else None
        before=_camera_frame(camera) if camera is not None and orbit['pivot'] is not None else None
        style.OnMouseMove()
        if before is not None:
            _preserve_orbit_pivot(camera,before,orbit['pivot'])
            renderer.ResetCameraClippingRange()
            interactor.GetRenderWindow().Render()
    left_mode={'orbit':False}
    def left_start(*_):
        # MATLAB also treats Shift+left as the middle-button orbit gesture.
        left_mode['orbit']=bool(interactor.GetShiftKey())
        if left_mode['orbit']:
            interactor.SetShiftKey(0)
            try:orbit_start()
            finally:interactor.SetShiftKey(1)
        else:pan_start()
    def left_stop(*_):
        if left_mode['orbit']:orbit_stop()
        else:pan_stop()
        left_mode['orbit']=False
    handlers=(('LeftButtonPressEvent',left_start),('LeftButtonReleaseEvent',left_stop),
              ('RightButtonPressEvent',pan_start),('RightButtonReleaseEvent',pan_stop),
              ('MiddleButtonPressEvent',orbit_start),('MiddleButtonReleaseEvent',orbit_stop),
              ('MouseMoveEvent',mouse_move))
    style._sonar_observers=tuple(style.AddObserver(event,callback) for event,callback in handlers)
    style._sonar_orbit=orbit
    interactor.SetInteractorStyle(style)
    return style


def _camera_frame(camera):
    import numpy as np
    position=np.asarray(camera.GetPosition(),dtype=float)
    target=np.asarray(camera.GetFocalPoint(),dtype=float)
    view=np.asarray(camera.GetViewUp(),dtype=float)
    forward=target-position
    norm=np.linalg.norm(forward)
    if not np.isfinite(norm) or norm<1e-12:return None
    forward/=norm
    right=np.cross(forward,view);norm=np.linalg.norm(right)
    if not np.isfinite(norm) or norm<1e-12:return None
    right/=norm
    return position,target,np.column_stack((right,np.cross(right,forward),-forward))


def _preserve_orbit_pivot(camera,before,pivot):
    """Translate the trackball rotation so it rotates about a clicked point."""
    import numpy as np
    after=_camera_frame(camera)
    p=np.asarray(pivot,dtype=float)
    if before is None or after is None or p.shape!=(3,) or not np.isfinite(p).all():return False
    rotation=after[2]@before[2].T
    # Rotation alters the camera position and target together, so the view
    # direction/up remain those calculated by VTK and there is no click jump.
    target=p+rotation@(before[1]-p)
    position=target+(after[0]-after[1])
    if not np.isfinite(target).all() or not np.isfinite(position).all():return False
    camera.SetFocalPoint(*target);camera.SetPosition(*position)
    return True


def initial_oblique_camera(camera, *, azimuth_deg=-38., elevation_deg=26.):
    """Set a repeatable above-scene oblique direction while preserving framing."""
    import math
    import numpy as np
    if not np.isfinite((azimuth_deg,elevation_deg)).all() or not 0.<elevation_deg<89.:
        raise ValueError('Invalid oblique camera direction.')
    focal=np.asarray(camera.GetFocalPoint(),dtype=float);distance=float(camera.GetDistance())
    if not np.isfinite(focal).all() or not math.isfinite(distance) or distance<=0:
        raise ValueError('Camera position and focal point must be finite and distinct.')
    az=math.radians(float(azimuth_deg));el=math.radians(float(elevation_deg))
    direction=np.array((math.cos(el)*math.cos(az),math.cos(el)*math.sin(az),math.sin(el)))
    camera.SetPosition(*(focal+distance*direction));camera.SetViewUp(0.,0.,1.);camera.OrthogonalizeViewUp()


def navigation_overlay(viewport,navigation,reset):
    """Place step controls above the viewport, without changing VTK props."""
    from PySide6.QtCore import QEvent,QObject,Qt
    from PySide6.QtWidgets import QFrame,QGridLayout,QToolButton
    menu=navigation.menu()
    if menu is None:raise ValueError('Camera navigation actions are required.')
    actions={action.objectName():action for action in menu.actions()}
    names=('orbit_up','orbit_down','orbit_left','orbit_right','pan_up','pan_down',
           'pan_left','pan_right','zoom_in','zoom_out')
    if any('cameraStep_'+name not in actions for name in names):
        raise ValueError('Camera navigation actions are incomplete.')
    overlay=QFrame(viewport);overlay.setObjectName('navigationOverlay3D')
    overlay.setStyleSheet('QFrame#navigationOverlay3D { background: rgba(246,249,250,220); border: 1px solid #a6bfc2; border-radius: 7px; } QToolButton { border: 0px; background: transparent; color: #087c80; font-size: 17px; font-weight: bold; } QToolButton:hover { background: #d5eff0; border-radius: 4px; }')
    layout=QGridLayout(overlay);layout.setContentsMargins(3,3,3,3);layout.setHorizontalSpacing(0);layout.setVerticalSpacing(0)
    positions=(('orbit_up','▲',0,2),('pan_up','↑',1,2),('orbit_left','↶',2,0),
               ('pan_left','←',2,1),('pan_right','→',2,3),('orbit_right','↷',2,4),
               ('pan_down','↓',3,2),('orbit_down','▼',4,2),('zoom_in','+',5,1),('zoom_out','−',5,3))
    for key,glyph,row,column in positions:
        action=actions['cameraStep_'+key];button=QToolButton(overlay)
        button.setObjectName('overlay_'+key+'3D');button.setText(glyph);button.setFixedSize(26,23)
        button.setToolTip(action.text());button.setAccessibleName(action.text())
        button.clicked.connect(action.trigger);layout.addWidget(button,row,column)
    home=QToolButton(overlay);home.setObjectName('overlay_home3D');home.setText('⌂');home.setFixedSize(26,23)
    home.setToolTip('Reset camera');home.setAccessibleName('Reset camera');home.clicked.connect(reset.click)
    layout.addWidget(home,2,2)
    renderer=getattr(navigation,'_renderer',None)
    render_window=getattr(navigation,'_render_window',None)
    if renderer is not None and render_window is not None:
        for column,(axis,color) in enumerate((('X','#d73737'),('Y','#269448'),('Z','#285bd4')),1):
            button=QToolButton(overlay);button.setText(axis);button.setFixedSize(26,23)
            button.setObjectName('axis_'+axis+'3D')
            button.setStyleSheet(f'color: {color}; font-weight: bold;')
            button.setToolTip(f'Align view with {axis} axis')
            button.setAccessibleName(f'Align view with {axis} axis')
            button.clicked.connect(lambda _checked=False,a=axis:align_axis(renderer,render_window,a))
            layout.addWidget(button,6,column)
    overlay.adjustSize()
    class Anchor(QObject):
        def eventFilter(self, watched,event):
            if watched is viewport and event.type() in (QEvent.Type.Resize,QEvent.Type.Show):
                overlay.move(max(0,viewport.width()-overlay.width()-10),10);overlay.raise_()
            return False
    overlay._anchor=Anchor(overlay);viewport.installEventFilter(overlay._anchor)
    overlay.move(max(0,viewport.width()-overlay.width()-10),10);overlay.show();overlay.raise_()
    return overlay


def align_axis(renderer,render_window,axis):
    """Look along a global axis without changing scale or the scene data."""
    import math
    camera=renderer.GetActiveCamera();center=camera.GetFocalPoint()
    distance=camera.GetDistance()
    if axis not in ('X','Y','Z') or not math.isfinite(distance) or distance<=0:
        raise ValueError('Invalid camera axis or distance.')
    direction,up={'X':((1,0,0),(0,0,1)),'Y':((0,-1,0),(0,0,1)),
                  'Z':((0,0,1),(0,1,0))}[axis]
    camera.SetPosition(*(center[i]+distance*direction[i] for i in range(3)))
    camera.SetViewUp(*up);camera.OrthogonalizeViewUp()
    renderer.ResetCameraClippingRange();render_window.Render()

def focus_distant_initial_profile(renderer, rows, metadata, active_id, *, ratio=20.):
    """Frame the active profile when other visible data are very far away.

    All actors remain visible; this only selects useful initial camera bounds.
    """
    import math
    if active_id is None:return False
    bounds=None
    for item,visual,*_ in rows:
        if metadata.get(id(item),{}).get('entry_id')!=active_id or not visual.GetVisibility():continue
        actor=getattr(visual,'assembly',visual);b=actor.GetBounds()
        if (b is None or len(b)!=6 or not all(math.isfinite(v) for v in b)
                or any(b[i]>b[i+1] for i in (0,2,4))):continue
        if bounds is None:bounds=list(b)
        else:
            for i in (0,2,4):bounds[i]=min(bounds[i],b[i]);bounds[i+1]=max(bounds[i+1],b[i+1])
    if bounds is None:return False
    overall=renderer.ComputeVisiblePropBounds()
    if overall is None or not all(math.isfinite(v) for v in overall):return False
    active_span=math.sqrt(sum((bounds[i+1]-bounds[i])**2 for i in (0,2,4)))
    total_span=math.sqrt(sum((overall[i+1]-overall[i])**2 for i in (0,2,4)))
    if active_span<=0 or total_span<=ratio*active_span:return False
    renderer.ResetCamera(bounds)
    return True


def focus_new_distant_layer(renderer, rows, selection, *, force=False):
    """Fit the selection when distant or replacing an incompatible frame."""
    import math
    bounds=None
    for item,visual,*_ in rows:
        if item is not selection and item.parent() is not selection:continue
        if not visual.GetVisibility():continue
        actor=getattr(visual,'assembly',visual);b=actor.GetBounds()
        if (b is None or len(b)!=6 or not all(math.isfinite(v) for v in b)
                or any(b[i]>b[i+1] for i in (0,2,4))):continue
        if bounds is None:bounds=list(b)
        else:
            for i in (0,2,4):bounds[i]=min(bounds[i],b[i]);bounds[i+1]=max(bounds[i+1],b[i+1])
    if bounds is None:return False
    center=[(bounds[i]+bounds[i+1])/2 for i in (0,2,4)]
    span=math.sqrt(sum((bounds[i+1]-bounds[i])**2 for i in (0,2,4)))
    camera=renderer.GetActiveCamera()
    separation=math.dist(center,camera.GetFocalPoint())
    if not force and separation<=max(2*camera.GetDistance(),3*span):return False
    renderer.ResetCamera(bounds);renderer.ResetCameraClippingRange()
    return True

def view_curtain_face_on(renderer, render_window, actor):
    """Look horizontally across a curtain's dominant track direction.

    The fit uses a bounded sample of vertices referenced by faces; placeholders
    for missing data do not influence the direction. Only the camera changes.
    """
    import numpy as np
    from vtkmodules.util.numpy_support import vtk_to_numpy
    mapper=actor.GetMapper()
    mesh=mapper.GetInput() if mapper is not None else None
    if mesh is None or mesh.GetPoints() is None or mesh.GetNumberOfPolys()==0:return False
    cells=mesh.GetPolys().GetConnectivityArray()
    if cells is None:return False
    indices=vtk_to_numpy(cells)
    if not len(indices):return False
    indices=indices[::max(1,(len(indices)+4095)//4096)][:4096]
    points=vtk_to_numpy(mesh.GetPoints().GetData())
    if np.any(indices<0) or np.any(indices>=len(points)):return False
    xyz=np.asarray(points[indices,:3],dtype=np.float64)
    matrix=actor.GetMatrix()
    transform=np.array([[matrix.GetElement(i,j) for j in range(3)] for i in range(2)])
    xy=xyz@transform.T
    xy=xy[np.isfinite(xy).all(axis=1)]
    if len(xy)<2:return False
    xy-=xy.mean(axis=0)
    eigenvalues,eigenvectors=np.linalg.eigh(xy.T@xy)
    if eigenvalues[-1]<=1e-12 or eigenvalues[-1]<=eigenvalues[0]*1.05:return False
    direction=eigenvectors[:,-1];normal=np.array([-direction[1],direction[0],0.])
    bounds=actor.GetBounds()
    if bounds is None or not np.isfinite(bounds).all() or any(bounds[i]>bounds[i+1] for i in (0,2,4)):return False
    center=np.array([(bounds[i]+bounds[i+1])/2 for i in (0,2,4)])
    camera=renderer.GetActiveCamera()
    if np.dot(normal,np.asarray(camera.GetPosition())-center)<0:normal=-normal
    camera.SetFocalPoint(*center);camera.SetPosition(*(center+normal*max(camera.GetDistance(),1.)))
    camera.SetViewUp(0.,0.,1.);renderer.ResetCamera(bounds);renderer.ResetCameraClippingRange()
    render_window.Render()
    return True

def orientation_marker(interactor, render_window, parent=None):
    """Create a noninteractive direction aid; it does not add scene geometry."""
    from PySide6.QtWidgets import QPushButton
    from vtkmodules.vtkRenderingAnnotation import vtkAxesActor
    from vtkmodules.vtkInteractionWidgets import vtkOrientationMarkerWidget
    axes=vtkAxesActor()
    axes.SetXAxisLabelText('X');axes.SetYAxisLabelText('Y');axes.SetZAxisLabelText('Z')
    marker=vtkOrientationMarkerWidget()
    marker.SetOrientationMarker(axes);marker.SetInteractor(interactor)
    marker.SetViewport(.01,.01,.15,.17);marker.SetEnabled(1);marker.InteractiveOff()
    button=QPushButton('Orientation',parent)
    button.setObjectName('showOrientation3D');button.setCheckable(True);button.setChecked(True)
    button.setToolTip('Show local X/Y/Z directions. Z follows the current display reference; it is not necessarily elevation or depth.')
    def toggle(enabled):
        marker.SetEnabled(int(enabled))
        if enabled:marker.InteractiveOff()
        render_window.Render()
    button.toggled.connect(toggle)
    return marker,axes,button


def focus_selected_layers(tree,rows,renderer,render_window):
    """Fit visible selected layer bounds in displayed coordinates.

    Rows contain a tree item and a VTK actor or an assembly wrapper. Selecting
    a group includes its visible descendants. Invalid/empty bounds are ignored;
    data and actor transforms are never changed.
    """
    import math
    selected={id(item) for item in tree.selectedItems()}
    if not selected:return 0
    bounds=None;count=0
    for row in rows:
        item,visual=row[:2];ancestor=item
        while ancestor is not None and id(ancestor) not in selected:ancestor=ancestor.parent()
        if ancestor is None or not visual.GetVisibility():continue
        if visual.GetProperty().GetOpacity()<=0:continue
        actor=getattr(visual,'assembly',visual)
        b=actor.GetBounds()
        if (b is None or len(b)!=6 or not all(math.isfinite(value) for value in b)
                or any(b[i]>b[i+1] for i in (0,2,4))):continue
        if bounds is None:bounds=list(b)
        else:
            for i in (0,2,4):bounds[i]=min(bounds[i],b[i]);bounds[i+1]=max(bounds[i+1],b[i+1])
        count+=1
    if bounds is None:return 0
    renderer.ResetCamera(bounds);renderer.ResetCameraClippingRange();render_window.Render()
    return count


def navigation_button(renderer,render_window,parent=None,*,constrain=None):
    """Offer camera steps without changing data, geometry or vertical reference."""
    import math
    import numpy as np
    from PySide6.QtWidgets import QMenu,QToolButton

    button=QToolButton(parent);button.setText('Navigate…');button.setObjectName('cameraNavigate3D')
    button._renderer=renderer;button._render_window=render_window
    button.setToolTip('Orbit, pan and zoom the camera in steps.')
    menu=QMenu(button)
    def move(kind):
        camera=renderer.GetActiveCamera()
        if kind.startswith('orbit_'):
            if kind=='orbit_left':camera.Azimuth(15.)
            elif kind=='orbit_right':camera.Azimuth(-15.)
            elif kind=='orbit_up':camera.Elevation(10.)
            elif kind=='orbit_down':camera.Elevation(-10.)
            camera.OrthogonalizeViewUp()
        elif kind.startswith('pan_'):
            position=np.asarray(camera.GetPosition(),dtype=float)
            focal=np.asarray(camera.GetFocalPoint(),dtype=float)
            up=np.asarray(camera.GetViewUp(),dtype=float)
            direction=focal-position;distance=float(np.linalg.norm(direction))
            if distance<=0 or not np.isfinite(distance):return
            direction/=distance;right=np.cross(direction,up);right_length=float(np.linalg.norm(right))
            if right_length<=1e-12 or not np.isfinite(right_length):return
            right/=right_length;vertical=np.cross(right,direction)
            height=(2*camera.GetParallelScale() if camera.GetParallelProjection() else
                    2*distance*math.tan(math.radians(camera.GetViewAngle())/2))
            if not math.isfinite(height) or height<=0:return
            sign=-1 if kind in ('pan_left','pan_down') else 1
            shift=(right if kind in ('pan_left','pan_right') else vertical)*(sign*.1*height)
            camera.SetPosition(*(position+shift));camera.SetFocalPoint(*(focal+shift))
        elif kind in ('zoom_in','zoom_out'):
            factor=1.2 if kind=='zoom_in' else 1/1.2
            if camera.GetParallelProjection():camera.SetParallelScale(camera.GetParallelScale()/factor)
            else:camera.Dolly(factor)
        else:raise ValueError('Unknown camera navigation action.')
        if constrain is not None:constrain()
        renderer.ResetCameraClippingRange();render_window.Render()
    for key,label in (('orbit_left','Orbit left'),('orbit_right','Orbit right'),
                      ('orbit_up','Orbit up'),('orbit_down','Orbit down'),
                      ('pan_left','Pan left'),('pan_right','Pan right'),
                      ('pan_up','Pan up'),('pan_down','Pan down'),
                      ('zoom_in','Zoom in'),('zoom_out','Zoom out')):
        if key in ('pan_left','zoom_in'):menu.addSeparator()
        action=menu.addAction(label);action.setObjectName('cameraStep_'+key)
        action.triggered.connect(lambda checked=False,action_key=key:move(action_key))
    button.setMenu(menu);button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
    return button

def camera_menu(renderer, render_window, parent=None, *, get_exaggeration=lambda:1.,
                set_exaggeration=lambda value:None, reference_key=lambda:('scene',)):
    from PySide6.QtCore import QSignalBlocker
    from PySide6.QtWidgets import QComboBox,QMessageBox
    from .camera_bookmarks import CameraBookmarks
    combo=QComboBox(parent);combo.setObjectName('cameraView3D')
    for text in ('Camera…','Top (Y up)','Look along +Y','Look along −X','Save viewpoint','Recall viewpoint'):
        combo.addItem(text)
    combo.model().item(5).setEnabled(False)
    def render():renderer.ResetCameraClippingRange();render_window.Render()
    saved=CameraBookmarks(renderer.GetActiveCamera(),get_exaggeration,set_exaggeration,reference_key,render)
    def action(index):
        camera=renderer.GetActiveCamera()
        if index in (1,2,3):
            center=camera.GetFocalPoint();distance=max(camera.GetDistance(),1.)
            direction,up={1:((0,0,1),(0,1,0)),2:((0,-1,0),(0,0,1)),3:((1,0,0),(0,0,1))}[index]
            camera.SetPosition(*(center[i]+distance*direction[i] for i in range(3)))
            camera.SetViewUp(*up);renderer.ResetCamera();renderer.ResetCameraClippingRange()
            render_window.Render()
        elif index==4:
            if saved.names():saved.remove('Viewpoint')
            saved.save('Viewpoint')
            combo.model().item(5).setEnabled(True)
        elif index==5 and saved.names():
            try:saved.recall('Viewpoint')
            except ValueError as exc:QMessageBox.information(parent,'Camera viewpoint',str(exc))
        with QSignalBlocker(combo):combo.setCurrentIndex(0)
    combo.activated.connect(action)
    combo._camera_action=action
    return combo
