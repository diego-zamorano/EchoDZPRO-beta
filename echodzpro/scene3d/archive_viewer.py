"""Read-only visual viewer for previously exported 3D scene snapshots."""
import numpy as np

from .geometry import SceneError


def create_archive_window(manifest, parts, parent=None):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QSplitter,
        QTreeWidget,QTreeWidgetItem,QSpinBox,QDoubleSpinBox,QPushButton,QMessageBox)
    from .viewport_widget import ViewportWidget
    from vtkmodules.vtkCommonCore import vtkLookupTable
    from vtkmodules.vtkCommonMath import vtkMatrix4x4
    from vtkmodules.vtkRenderingCore import vtkActor,vtkPolyDataMapper,vtkRenderer
    from vtkmodules.vtkInteractionStyle import vtkInteractorStyleTrackballCamera
    import vtkmodules.vtkRenderingOpenGL2
    import vtkmodules.vtkInteractionStyle

    def vector(value,n,name):
        try:a=np.asarray(value,dtype=float)
        except (ValueError,TypeError) as exc:raise SceneError('Invalid '+name) from exc
        if a.shape!=(n,) or not np.isfinite(a).all():raise SceneError('Invalid '+name)
        return a
    def matrix(value,name):
        try:a=np.asarray(value,dtype=float)
        except (ValueError,TypeError) as exc:raise SceneError('Invalid '+name) from exc
        if a.shape!=(4,4) or not np.isfinite(a).all() or not np.allclose(a[3],[0,0,0,1]):
            raise SceneError('Invalid '+name)
        return a
    camera=manifest['camera']
    position=vector(camera.get('position'),3,'camera position')
    focal=vector(camera.get('focal_point'),3,'camera focal point')
    up=vector(camera.get('view_up'),3,'camera up vector')
    background=vector(camera.get('background'),3,'background')
    if np.any(background<0) or np.any(background>1) or np.linalg.norm(position-focal)==0 or np.linalg.norm(up)==0:
        raise SceneError('Invalid scene camera.')
    try:
        ve=float(camera.get('vertical_exaggeration'));scale=float(camera.get('parallel_scale'));angle=float(camera.get('view_angle'))
    except (TypeError,ValueError) as exc:raise SceneError('Invalid scene camera scale.') from exc
    if not np.isfinite([ve,scale,angle]).all() or not .01<=ve<=100 or scale<=0 or not 0<angle<180:
        raise SceneError('Invalid scene camera scale.')
    if type(camera.get('parallel_projection')) is not bool:raise SceneError('Invalid camera projection.')
    prepared=[]
    for meta,data in parts:
        if not isinstance(meta.get('attribution',''),str) or len(meta.get('attribution',''))>4096:
            raise SceneError('Invalid scene attribution.')
        transform=matrix(meta.get('visual_matrix'),'layer matrix')
        if meta.get('parent_visual_matrix') is not None:
            transform=matrix(meta['parent_visual_matrix'],'parent layer matrix')@transform
        color=vector(meta.get('color'),3,'layer color')
        levels=vector(meta.get('scalar_range'),2,'scalar range')
        try:opacity=float(meta.get('opacity'));point_size=float(meta.get('point_size'));width=float(meta.get('line_width'))
        except (TypeError,ValueError) as exc:raise SceneError('Invalid layer appearance.') from exc
        if (np.any(color<0) or np.any(color>1) or not np.isfinite([opacity,point_size,width]).all()
                or not 0<=opacity<=1 or not 0<point_size<=1000 or not 0<width<=1000
                or type(meta.get('visible')) is not bool or type(meta.get('scalar_visibility')) is not bool):
            raise SceneError('Invalid layer appearance.')
        lut=np.asarray(meta.get('lookup_table',[]),dtype=float)
        if lut.size and (lut.ndim!=2 or lut.shape[1]!=4 or len(lut)>65536 or not np.isfinite(lut).all()
                         or np.any(lut<0) or np.any(lut>1)):
            raise SceneError('Invalid color lookup table.')
        prepared.append((meta,data,transform,color,levels,opacity,point_size,width,lut))

    class ArchiveWindow(QDialog):
        def reject(self):
            if getattr(self,'_retain_on_close',False) and not getattr(self,'_force_close',False):
                self.close();return
            super().reject()
        def closeEvent(self,event):
            if getattr(self,'_retain_on_close',False) and not getattr(self,'_force_close',False):
                self.hide();event.ignore()
                callback=getattr(self,'_on_scene_hidden',None)
                if callback is not None:callback()
                return
            if not getattr(self,'_closed_vtk',False):
                self._closed_vtk=True
                if hasattr(self,'_enforce_navigation_limits'):self._enforce_navigation_limits.detach()
                self._orientation_marker.SetEnabled(0);self._vtk_widget.close()
            super().closeEvent(event)
    from .window_icon import icon_3d
    window=ArchiveWindow(parent);window.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint, True)
    window.setWindowIcon(icon_3d());window.setWindowTitle('EchoDZPRO — 3D scene snapshot (read-only)');window.resize(1000,700)
    layout=QVBoxLayout(window)
    notice=QLabel('Read-only reduced snapshot. Layers can have different vertical references; '
                  'their visual placement does not establish a common physical datum.')
    notice.setToolTip('Horizontal reference: '+manifest['horizontal_reference'])
    notice.setWordWrap(True);layout.addWidget(notice)
    attribution=QLabel();attribution.setTextFormat(Qt.TextFormat.PlainText);attribution.setWordWrap(True)
    attribution.setObjectName('archiveAttribution3D');layout.addWidget(attribution)
    splitter=QSplitter(Qt.Orientation.Horizontal);tree=QTreeWidget()
    tree.setHeaderLabels(['Scene layers','Opacity'])
    tree.setSelectionMode(tree.SelectionMode.ExtendedSelection)
    widget=ViewportWidget(splitter)
    # Multiple windows in the same scene process share the basemap/readback
    # exclusion lock. Independent processes retain independent locks.
    shared_lock=getattr(parent, '_vtk_capture_lock', None)
    if shared_lock is not None and hasattr(widget, '_capture_lock'):
        widget._capture_lock=shared_lock
    from .render_lifecycle import ViewportRedraw
    window._viewport_redraw=ViewportRedraw(window,widget)
    from .layer_tree_ui import configure_layer_tree,layer_tree_panel
    tree_panel,window._layer_search_3d=layer_tree_panel(tree,splitter)
    splitter.addWidget(tree_panel);splitter.addWidget(widget)
    configure_layer_tree(tree,splitter);layout.addWidget(splitter,1)
    renderer=vtkRenderer();renderer.SetBackground(*background);widget.GetRenderWindow().AddRenderer(renderer)
    interactor=widget.GetRenderWindow().GetInteractor()
    from .camera_controls import install_sonar_navigation
    install_sonar_navigation(interactor,viewport=widget)
    from .navigation_limits import install_limits
    window._enforce_navigation_limits=install_limits(interactor,renderer,widget.GetRenderWindow(),
                                                      is_alive=lambda:not getattr(window,'_closed_vtk',False))
    from .camera_controls import orientation_marker
    marker,axes,orientation_button=orientation_marker(interactor,widget.GetRenderWindow(),window)
    window._orientation_marker=marker;window._orientation_axes=axes
    rows=[];groups={};labels={};credits={}
    def apply_matrix(actor,base,multiplier):
        transform=np.diag([1.,1.,multiplier,1.])@base
        value=vtkMatrix4x4()
        for i in range(4):
            for j in range(4):value.SetElement(i,j,float(transform[i,j]))
        actor.SetUserMatrix(value)
    for meta,data,transform,color,levels,opacity,point_size,width,lut in prepared:
        mapper=vtkPolyDataMapper();mapper.SetInputData(data);mapper.SetScalarRange(*levels)
        try:mapper.SetColorMode(int(meta['color_mode']));mapper.SetScalarMode(int(meta['scalar_mode']))
        except (KeyError,TypeError,ValueError) as exc:raise SceneError('Invalid scalar display mode.') from exc
        if meta.get('scalar_array') is not None:
            if not isinstance(meta['scalar_array'],str):raise SceneError('Invalid scalar array name.')
            mapper.SelectColorArray(meta['scalar_array'])
        if lut.size:
            table=vtkLookupTable();table.SetNumberOfTableValues(len(lut));table.Build()
            for index,rgba in enumerate(lut):table.SetTableValue(index,*rgba)
            lr=meta.get('lookup_table_range')
            if lr is not None:table.SetRange(*vector(lr,2,'lookup table range'))
            mapper.SetLookupTable(table)
        mapper.SetScalarVisibility(meta['scalar_visibility'])
        mapper.SetUseLookupTableScalarRange(bool(meta.get('use_lookup_table_range',False)))
        actor=vtkActor();actor.SetMapper(mapper);actor.GetProperty().SetColor(*color)
        actor.GetProperty().SetOpacity(opacity);actor.GetProperty().SetPointSize(point_size);actor.GetProperty().SetLineWidth(width)
        if '_texture_rgba' in meta:
            from vtkmodules.vtkCommonDataModel import vtkImageData
            from vtkmodules.util.numpy_support import numpy_to_vtk
            from vtkmodules.vtkRenderingCore import vtkTexture
            spec=meta['texture'];width,height=spec['width'],spec['height']
            image=vtkImageData();image.SetDimensions(width,height,1)
            rgba=np.frombuffer(meta['_texture_rgba'],dtype=np.uint8).reshape(-1,4)
            image.GetPointData().SetScalars(numpy_to_vtk(rgba,deep=True))
            texture=vtkTexture();texture.SetInputData(image);texture.SetColorModeToDirectScalars()
            texture.InterpolateOff();texture.RepeatOff();texture.EdgeClampOn();actor.SetTexture(texture)
            actor.GetProperty().LightingOff()
        apply_matrix(actor,transform,1.);actor.SetVisibility(meta['visible']);renderer.AddActor(actor)
        text=meta.get('annotation_label')
        if text is not None:
            if not isinstance(text,str) or len(text)>128 or data.GetNumberOfPoints()!=1:
                raise SceneError('Invalid waypoint label.')
            from vtkmodules.vtkRenderingCore import vtkBillboardTextActor3D
            label=vtkBillboardTextActor3D();label.SetInput(text);label.SetDisplayOffset(8,8);label.GetTextProperty().SetFontSize(14)
            label.GetTextProperty().SetColor(*color);label.GetTextProperty().SetOpacity(opacity)
            renderer.AddActor(label);labels[id(actor)]=label
            label_position=actor.GetMatrix().MultiplyPoint((*data.GetPoint(0),1.))
            label.SetPosition(*label_position[:3]);label.SetVisibility(meta['visible'])
        group=groups.get(meta['group'])
        if group is None:group=QTreeWidgetItem(tree,[meta['group']]);group.setExpanded(True);groups[meta['group']]=group
        item=QTreeWidgetItem(group,[meta['name']]);item.setFlags(item.flags()|Qt.ItemFlag.ItemIsUserCheckable)
        item.setCheckState(0,Qt.CheckState.Checked if meta['visible'] else Qt.CheckState.Unchecked)
        item.setToolTip(0,meta['vertical_reference']+'; '+meta['provenance'])
        spin=QSpinBox(tree);spin.setRange(0,100);spin.setSuffix('%');spin.setValue(round(opacity*100));tree.setItemWidget(item,1,spin)
        def set_opacity(value,a=actor):
            a.GetProperty().SetOpacity(value/100.)
            if id(a) in labels:labels[id(a)].GetTextProperty().SetOpacity(value/100.)
            widget.GetRenderWindow().Render()
        spin.valueChanged.connect(set_opacity)
        rows.append((item,actor,transform))
        credits[id(actor)]=meta.get('attribution','').strip()
    def update_attribution():
        visible=list(dict.fromkeys(credits[id(actor)] for _,actor,_ in rows if actor.GetVisibility() and credits[id(actor)]))
        attribution.setText('\n'.join(visible));attribution.setVisible(bool(visible))
    update_attribution()
    def visibility(item,column):
        for row,actor,_ in rows:
            if row is item:
                actor.SetVisibility(item.checkState(0)==Qt.CheckState.Checked)
                if id(actor) in labels:labels[id(actor)].SetVisibility(actor.GetVisibility())
        update_attribution()
        widget.GetRenderWindow().Render()
    tree.itemChanged.connect(visibility)
    active=renderer.GetActiveCamera();active.SetPosition(*position);active.SetFocalPoint(*focal);active.SetViewUp(*up)
    active.SetParallelProjection(camera['parallel_projection']);active.SetParallelScale(scale);active.SetViewAngle(angle)
    renderer.ResetCameraClippingRange()
    controls=QHBoxLayout();reset=QPushButton('Reset camera');controls.addWidget(reset)
    from vtkmodules.vtkRenderingCore import vtkCamera
    saved_camera=vtkCamera();saved_camera.DeepCopy(active)
    def reset_camera():
        active.DeepCopy(saved_camera);renderer.ResetCameraClippingRange();widget.GetRenderWindow().Render()
    reset.clicked.connect(reset_camera)
    from .camera_controls import camera_menu,navigation_button,navigation_overlay
    navigation=navigation_button(renderer,widget.GetRenderWindow(),window,constrain=window._enforce_navigation_limits)
    controls.addWidget(navigation)
    window._navigation_overlay=navigation_overlay(widget,navigation,reset)
    def camera_reference_key():return (tuple(sorted(id(item) for item,actor,_ in rows if actor.GetVisibility())),)
    controls.addWidget(camera_menu(renderer,widget.GetRenderWindow(),window,
        get_exaggeration=lambda:exaggeration.value(),set_exaggeration=lambda value:exaggeration.setValue(value),
        reference_key=camera_reference_key))
    from .camera_bookmarks import CameraBookmarks,bookmark_button
    def render_camera():renderer.ResetCameraClippingRange();widget.GetRenderWindow().Render()
    window._camera_bookmarks=CameraBookmarks(active,lambda:exaggeration.value(),
        lambda value:exaggeration.setValue(value),camera_reference_key,render_camera)
    controls.addWidget(bookmark_button(window._camera_bookmarks,window))
    focus=QPushButton('Focus selection');focus.setObjectName('focusSelection3D')
    focus.setToolTip('Fit the visible selected layers or groups without changing their data.')
    controls.addWidget(focus)
    focus_status=QLabel('');focus_status.setWordWrap(True)
    def focus_selection():
        from .camera_controls import focus_selected_layers
        count=focus_selected_layers(tree,rows,renderer,widget.GetRenderWindow())
        focus_status.setText(f'Focused on {count} visible layer(s).' if count else
                             'Select at least one visible layer or group to focus.')
    focus.clicked.connect(focus_selection)
    from .layer_tree_ui import layer_context_menu
    def set_layer_opacity(records,value):
        from PySide6.QtCore import QSignalBlocker
        for row,actor,_ in records:
            spin=tree.itemWidget(row,1)
            if spin is not None:
                with QSignalBlocker(spin):spin.setValue(value)
            actor.GetProperty().SetOpacity(value/100.)
            if id(actor) in labels:labels[id(actor)].GetTextProperty().SetOpacity(value/100.)
        widget.GetRenderWindow().Render()
    def make_layer_menu(item):
        row=next((record for record in rows if record[0] is item),None)
        curtain_groups=('Seismic curtains','Radar curtains','Radar instrument-relative',
                        'Airborne instrument-relative','Airborne terrain-aligned','Sonar acoustic range')
        is_curtain=(row is not None and item.parent() is not None and item.parent().text(0) in curtain_groups
                    and row[1].GetMapper().GetInput().GetNumberOfPolys()>0)
        def face_on():
            from .camera_controls import view_curtain_face_on
            if not view_curtain_face_on(renderer,widget.GetRenderWindow(),row[1]):
                QMessageBox.information(window,'View curtain','The track direction cannot be determined from this curtain.')
        return layer_context_menu(tree,item,rows,focus_selection,opacity=set_layer_opacity,
                                  face_on=face_on if is_curtain else None)
    def layer_menu(position):
        item=tree.itemAt(position)
        if item is None:return
        menu=make_layer_menu(item)
        if menu is not None:menu.exec(tree.viewport().mapToGlobal(position));menu.deleteLater()
    tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
    tree.customContextMenuRequested.connect(layer_menu)
    window._make_layer_menu=make_layer_menu
    exaggeration=QDoubleSpinBox();exaggeration.setRange(.01,100.);exaggeration.setDecimals(2);exaggeration.setValue(ve);exaggeration.setSuffix('×')
    controls.addWidget(QLabel('Vertical exaggeration'));controls.addWidget(exaggeration);controls.addWidget(orientation_button)
    def rescale(value):
        for _,actor,base in rows:
            apply_matrix(actor,base,value/ve)
            if id(actor) in labels:
                position=actor.GetMatrix().MultiplyPoint((*actor.GetMapper().GetInput().GetPoint(0),1.))
                labels[id(actor)].SetPosition(*position[:3])
        renderer.ResetCameraClippingRange();widget.GetRenderWindow().Render()
    exaggeration.valueChanged.connect(rescale);controls.addStretch();layout.addLayout(controls);layout.addWidget(focus_status)
    window._vtk_widget=widget;window._vtk_renderer=renderer;window._archive_rows=rows;window._archive_tree=tree
    window._archive_ve=exaggeration
    window._archive_labels=labels
    return window


def run_archive(path,server_name=None):
    """Load and display an archive in an isolated process with cancellation."""
    import sys
    from PySide6.QtCore import QThread
    from PySide6.QtWidgets import QApplication,QProgressDialog,QMessageBox,QDialog
    from echodzpro.readers.io import CancellationToken,Cancelled
    from .import_scene import load_scene
    from .window_icon import icon_3d,prepare_3d_process
    if QApplication.instance() is None:prepare_3d_process()
    app=QApplication.instance() or QApplication(sys.argv[:1])
    app.setWindowIcon(icon_3d())
    class Loader(QThread):
        def __init__(self):
            super().__init__();self.token=CancellationToken();self.result=None;self.error=None
        def run(self):
            try:self.result=load_scene(path,check=self.token.check)
            except Exception as exc:self.error=exc
    loader=Loader()
    progress=QProgressDialog('Loading 3D snapshot…','Cancel',0,0)
    progress.setWindowTitle('Open 3D scene');progress.setMinimumDuration(0)
    progress.canceled.connect(loader.token.cancel)
    loader.finished.connect(progress.accept);loader.start();progress.exec()
    if loader.isRunning():
        loader.token.cancel();loader.wait()
    try:loader.token.check()
    except Cancelled:return 0
    if isinstance(loader.error,Cancelled):return 0
    if loader.error is not None:
        QMessageBox.warning(None,'Open 3D scene',str(loader.error));return 1
    try:window=create_archive_window(*loader.result)
    except (ValueError,TypeError,RuntimeError,MemoryError) as exc:
        QMessageBox.warning(None,'Open 3D scene',str(exc));return 1
    socket=None
    if server_name:
        from PySide6.QtNetwork import QLocalSocket
        socket=QLocalSocket();socket.connectToServer(server_name)
        if not socket.waitForConnected(5000):return 1
        app.setQuitOnLastWindowClosed(False);window._retain_on_close=True
        window.finished.connect(lambda _result:app.quit())
        def hidden():socket.write(b'HIDDEN\n');socket.flush()
        window._on_scene_hidden=hidden
        def shutdown():window._force_close=True;window.close()
        socket.disconnected.connect(shutdown)
        commands=bytearray()
        def receive_command():
            commands.extend(bytes(socket.readAll()))
            if len(commands)>16384:commands.clear();return
            while b'\n' in commands:
                line,_,rest=commands.partition(b'\n');commands[:]=rest
                if line==b'CLOSE':shutdown();return
                if line==b'HIDE':window.close()
                elif line==b'SHOW':
                    window.showMaximized();window.raise_();window.activateWindow()
                    socket.write(b'SHOWN\n');socket.flush()
        socket.readyRead.connect(receive_command)
    window.showMaximized();window._vtk_widget.Initialize();window._vtk_widget.GetRenderWindow().Render()
    if socket is not None:socket.write(b'READY\n');socket.flush()
    return app.exec()
