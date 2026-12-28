"""Shared layout for the live and snapshot scene layer trees."""

_SUPPRESSED_VARIANT_ROLE=0x0100+41
_INTERNAL_GROUP_ROLE=0x0100+42

def set_internal_group(item):
    """Keep internal actors addressable without exposing duplicate tree rows."""
    item.setData(0,_INTERNAL_GROUP_ROLE,True)
    item.setHidden(True)


def suppressed_variant(item):
    return bool(item.data(0,_SUPPRESSED_VARIANT_ROLE))


def set_suppressed_variant(item,suppressed):
    """Keep inactive original/processed variants out of the visible tree."""
    item.setData(0,_SUPPRESSED_VARIANT_ROLE,bool(suppressed))
    item.setHidden(bool(suppressed))


def layer_tree_panel(tree, splitter):
    """Add a non-destructive, debounced name filter above the layer tree."""
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QLineEdit,QVBoxLayout,QWidget

    panel=QWidget(splitter)
    panel.setObjectName('sceneLayerPanel3D')
    layout=QVBoxLayout(panel);layout.setContentsMargins(0,0,0,0);layout.setSpacing(3)
    search=QLineEdit(panel);search.setObjectName('sceneLayerSearch3D')
    search.setPlaceholderText('Find layers…');search.setAccessibleName('Find 3D layers')
    search.setClearButtonEnabled(True)
    search.setToolTip('Filter layer and group names without changing the scene. Hidden rows are deselected. Group visibility controls still affect all layers, including filtered layers.')
    layout.addWidget(search);layout.addWidget(tree,1)
    timer=QTimer(panel);timer.setSingleShot(True);timer.setInterval(100)
    expanded={};active=False

    def filter_tree():
        nonlocal active
        query=search.text().strip().casefold()
        groups=[tree.topLevelItem(i) for i in range(tree.topLevelItemCount())]
        if query and not active:
            expanded.clear();expanded.update((id(group),group.isExpanded()) for group in groups)
        tree.setUpdatesEnabled(False)
        try:
            for group in groups:
                if group.data(0,_INTERNAL_GROUP_ROLE):
                    group.setHidden(True)
                    continue
                group_match=bool(query and query in group.text(0).casefold())
                any_match=False
                for index in range(group.childCount()):
                    child=group.child(index)
                    visible=(not suppressed_variant(child) and
                             (not query or group_match or query in child.text(0).casefold()))
                    child.setHidden(not visible)
                    if not visible and child.isSelected():child.setSelected(False)
                    any_match|=visible
                group_visible=not query or group_match or any_match
                group.setHidden(not group_visible)
                if not group_visible and group.isSelected():group.setSelected(False)
                if query and group_visible:group.setExpanded(True)
                elif active and not query and id(group) in expanded:group.setExpanded(expanded[id(group)])
        finally:
            tree.setUpdatesEnabled(True)
        active=bool(query)
        if not active:expanded.clear()
    timer.timeout.connect(filter_tree)
    search.textChanged.connect(lambda text:timer.start())
    def model_changed(*args):
        if search.text().strip():timer.start()
    tree.model().rowsInserted.connect(model_changed)
    tree.model().rowsRemoved.connect(model_changed)
    tree.model().dataChanged.connect(model_changed)
    return panel,search


def configure_layer_tree(tree, splitter):
    from PySide6.QtWidgets import QHeaderView

    tree.setMinimumWidth(230)
    header = tree.header()
    header.setStretchLastSection(False)
    header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
    header.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
    header.resizeSection(1, 88)
    tree.setColumnHidden(1,True)
    splitter.setStretchFactor(0, 0)
    splitter.setStretchFactor(1, 1)
    splitter.setSizes([340, 660])


def layer_context_menu(tree, item, rows, focus, *, clip=None, export=None, opacity=None, face_on=None,
                       processing_details=None, hide_above_picking=None, restore_full_curtain=None,
                       profile_information=None, change_local_name=None,
                       toggle_track=None, track_visible=None, toggle_names=None, names_visible=None,
                       fit_scene=None):
    """Build actions without changing data or selection until triggered.

    Optional profile callbacks receive the selected item. Visibility callbacks
    additionally receive the requested new boolean state. The caller owns the
    identity, applicability and lifetime of the objects behind each action.
    """
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QHBoxLayout,QLabel,QMenu,QSlider,QSpinBox,QWidget,QWidgetAction

    row=next((record for record in rows if record[0] is item),None)
    records=[row] if row is not None else [record for record in rows if record[0].parent() is item]
    if not records:return None
    if toggle_track is not None and type(track_visible) is not bool:
        raise ValueError('An explicit track visibility state is required.')
    if toggle_names is not None and type(names_visible) is not bool:
        raise ValueError('An explicit name visibility state is required.')
    menu=QMenu(tree)
    def select_only():
        tree.clearSelection();item.setSelected(True)
    focus_action=menu.addAction('Focus layer')
    focus_action.setObjectName('focusLayer3D')
    focus_action.setEnabled(any(record[1].GetVisibility() for record in records))
    def focus_layer():select_only();focus()
    focus_action.triggered.connect(focus_layer)
    if fit_scene is not None:
        action=menu.addAction('Fit Scene');action.setObjectName('fitScene3D')
        action.triggered.connect(lambda checked=False:fit_scene())
    if profile_information is not None:
        action=menu.addAction('Profile information…');action.setObjectName('profileInformation3D')
        action.triggered.connect(lambda checked=False:profile_information(item))
    if change_local_name is not None:
        action=menu.addAction('Change local name…');action.setObjectName('changeLocalName3D')
        action.triggered.connect(lambda checked=False:change_local_name(item))
    if toggle_track is not None:
        action=menu.addAction('Hide track' if track_visible else 'Show track');action.setObjectName('toggleTrack3D')
        action.triggered.connect(lambda checked=False:toggle_track(item,not track_visible))
    if toggle_names is not None:
        action=menu.addAction('Hide names' if names_visible else 'Show names');action.setObjectName('toggleNames3D')
        action.triggered.connect(lambda checked=False:toggle_names(item,not names_visible))
    if processing_details is not None and row is not None:
        action=menu.addAction('Processing details…');action.setObjectName('processingDetails3D')
        action.triggered.connect(lambda checked=False:processing_details(item))
    if face_on is not None:
        action=menu.addAction('View curtain face-on');action.setObjectName('faceOnCurtain3D')
        action.setEnabled(row is not None and bool(row[1].GetVisibility()))
        action.triggered.connect(face_on)
    if item.flags() & Qt.ItemFlag.ItemIsUserCheckable:
        visible=item.checkState(0)==Qt.CheckState.Checked
        visibility=menu.addAction('Hide layer' if visible else 'Show layer')
        visibility.setObjectName('toggleLayer3D')
        visibility.triggered.connect(lambda:item.setCheckState(0,Qt.CheckState.Unchecked if visible else Qt.CheckState.Checked))
    if opacity is not None:
        spins=[tree.itemWidget(record[0],1) for record in records]
        values=[spin.value() for spin in spins if spin is not None]
        if values:
            sub=menu.addMenu('Opacity');sub.setObjectName('opacityMenu3D')
            container=QWidget(sub);layout=QHBoxLayout(container);layout.setContentsMargins(8,4,8,4)
            label=QLabel('Mixed' if len(set(values))>1 else 'Opacity',container)
            slider=QSlider(Qt.Orientation.Horizontal,container);slider.setObjectName('opacitySlider3D')
            slider.setRange(0,100);slider.setValue(values[0]);slider.setMinimumWidth(140)
            number=QSpinBox(container);number.setObjectName('opacityValue3D')
            number.setRange(0,100);number.setSuffix('%');number.setValue(values[0])
            layout.addWidget(label);layout.addWidget(slider);layout.addWidget(number)
            action=QWidgetAction(sub);action.setDefaultWidget(container);sub.addAction(action)
            def changed(value):
                label.setText('Opacity');opacity(records,value)
            slider.valueChanged.connect(number.setValue);number.valueChanged.connect(slider.setValue)
            slider.valueChanged.connect(changed)
    if clip is not None:
        action=menu.addAction('Clip curtain…');action.setObjectName('clipLayer3D')
        def clip_layer():select_only();clip()
        action.triggered.connect(clip_layer)
    if hide_above_picking is not None:
        action=menu.addAction('Hide above by picking…');action.setObjectName('hideAbovePicking3D')
        action.triggered.connect(lambda checked=False:hide_above_picking(item))
    if restore_full_curtain is not None and row is not None:
        action=menu.addAction('Restore full curtain');action.setObjectName('restoreFullCurtain3D')
        action.triggered.connect(lambda checked=False:restore_full_curtain(item))
    if export is not None:
        menu.addSeparator()
        action=menu.addAction('Export native, unplaced layer as VTP…');action.setObjectName('exportLayer3D')
        action.triggered.connect(export)
    return menu
