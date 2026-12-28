"""Compact, non-destructive arrangement of existing 3D controls."""


def _terrain_icon(color='#42734e'):
    """Small mountain glyph, independent of the operating-system icon theme."""
    from PySide6.QtCore import QPointF,Qt
    from PySide6.QtGui import QColor,QIcon,QPainter,QPen,QPixmap,QPolygonF
    pixmap=QPixmap(24,24);pixmap.fill(Qt.GlobalColor.transparent)
    painter=QPainter(pixmap);painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(QColor(color),1.8,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap,Qt.PenJoinStyle.RoundJoin))
    painter.drawPolyline(QPolygonF([QPointF(2,19),QPointF(8,7),QPointF(12,14),
                                   QPointF(15,10),QPointF(22,19),QPointF(2,19)]))
    painter.drawLine(QPointF(5.8,11.5),QPointF(8,13))
    painter.end();return QIcon(pixmap)


def apply_icon_theme_3d(bar,dark):
    """Use explicit high-contrast glyphs, including Qt's disabled icon mode."""
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QAbstractButton
    from echodzpro.ui.icons import tool_icon
    for button in bar.findChildren(QAbstractButton):
        name=button.property('sceneIcon3d')
        if not name:continue
        make=(lambda color:_terrain_icon(color)) if name=='terrain' else (lambda color:tool_icon(name,color=color))
        normal=make('#e2f6ff' if dark else ('#42734e' if name=='terrain' else '#344b63'))
        disabled=make('#93a9b7' if dark else '#9caab4')
        icon=QIcon(normal)
        icon.addPixmap(disabled.pixmap(24,24),QIcon.Mode.Disabled)
        button.setIcon(icon)


def build_compact_controls(parent, tree_panel, *, reset, navigation, camera,
                           scene=(), tools=(), terrain=(), exaggeration,
                           progress, cancel, on_sidevu=None, on_recorded_bottom=None,
                           orientation='horizontal'):
    """Arrange existing controls without replacing their signals or state.

    Returns ``(bar, menus, footer)``. Menu sequences may contain existing
    QWidget or QAction instances. The caller owns insertion of the bar into
    its main layout; the footer is appended to the tree panel's layout.
    Optional callables add the two corresponding Scene commands. Vertical
    mode is a narrow icon rail; its camera selector is placed in a menu and
    job progress/cancellation are placed under the tree's scale control.
    """
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QAction
    from PySide6.QtWidgets import (QAbstractButton,QHBoxLayout,QLabel,QMenu,
                                   QToolButton,QVBoxLayout,QWidget,QWidgetAction)

    if tree_panel.layout() is None:
        raise ValueError('The 3D tree panel needs a layout for its footer.')
    groups={'Scene':tuple(scene),'Tools':tuple(tools),'Terrain':tuple(terrain)}
    direct=(reset,navigation,camera,exaggeration,progress,cancel)
    if any(not isinstance(widget,QWidget) for widget in direct):
        raise TypeError('Direct 3D controls must be widgets.')
    if any(not isinstance(item,(QWidget,QAction)) for entries in groups.values() for item in entries):
        raise TypeError('3D menu controls must be widgets or actions.')
    all_items=(*direct,*(item for entries in groups.values() for item in entries))
    if len({id(item) for item in all_items})!=len(all_items):
        raise ValueError('A 3D control cannot appear in more than one location.')
    if any(hook is not None and not callable(hook) for hook in (on_sidevu,on_recorded_bottom)):
        raise TypeError('Optional 3D commands must be callable.')
    if orientation not in ('horizontal','vertical'):
        raise ValueError('3D controls orientation must be horizontal or vertical.')
    if orientation=='vertical' and not all(isinstance(x,QAbstractButton) for x in (reset,navigation)):
        raise TypeError('Vertical reset and navigation controls must be buttons.')

    # Explicitly hidden progress/cancel controls must stay hidden until the
    # existing job code shows them, even after they are reparented.
    hidden_progress,hidden_cancel=progress.isHidden(),cancel.isHidden()
    bar=QWidget(parent);bar.setObjectName('compactControls3D')
    vertical=orientation=='vertical'
    line=QVBoxLayout(bar) if vertical else QHBoxLayout(bar)
    line.setContentsMargins(0,0,0,0);line.setSpacing(4)
    if vertical:
        from echodzpro.ui.icons import tool_icon
        bar.setFixedWidth(36)
        for control,icon,label in ((reset,'reset_view','Reset camera'),(navigation,'map_follow','Navigate')):
            original=control.text()
            if not control.toolTip():control.setToolTip(original or label)
            if not control.accessibleName():control.setAccessibleName(original or label)
            control.setIcon(tool_icon(icon));control.setText('');control.setFixedSize(32,32)
            control.setProperty('sceneIcon3d',icon)
            if isinstance(control,QToolButton):control.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
            line.addWidget(control)
        camera_button=QToolButton(bar);camera_button.setObjectName('compactCamera3D')
        camera_button.setProperty('sceneIcon3d','capture')
        camera_button.setIcon(tool_icon('capture'));camera_button.setToolTip('Camera views')
        camera_button.setAccessibleName('Camera views');camera_button.setFixedSize(32,32)
        camera_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        camera_popup=QMenu(camera_button);camera_popup.setObjectName('compactCameraMenu3D')
        camera_action=QWidgetAction(camera_popup);camera_action.setDefaultWidget(camera)
        camera_popup.addAction(camera_action);camera_button.setMenu(camera_popup);line.addWidget(camera_button)
    else:
        for control in (reset,navigation,camera):line.addWidget(control)
    menus={}
    for name,entries in groups.items():
        button=QToolButton(bar);button.setObjectName('compact'+name+'3D')
        if vertical:
            from echodzpro.ui.icons import tool_icon
            icon_name='terrain' if name=='Terrain' else {'Scene':'inspect','Tools':'settings'}[name]
            button.setProperty('sceneIcon3d',icon_name)
            button.setIcon(_terrain_icon() if name=='Terrain' else tool_icon(icon_name))
            button.setToolTip(name);button.setAccessibleName(name);button.setFixedSize(32,32)
        else:button.setText(name)
        button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu=QMenu(button);menu.setObjectName('compact'+name+'Menu3D')
        button.setMenu(menu);menus[name]=menu
        for entry in entries:
            if isinstance(entry,QAction):
                menu.addAction(entry)
            else:
                action=QWidgetAction(menu);action.setDefaultWidget(entry);menu.addAction(action)
                # A completed push action should dismiss the menu; checkable
                # tools remain selected through their original button state.
                if isinstance(entry,QAbstractButton):entry.clicked.connect(menu.close)
        if name=='Scene':
            for label,key,hook in (('SideVu projection…','openSideVu3D',on_sidevu),
                                   ('Recorded RSD bottom…','openRecordedBottom3D',on_recorded_bottom)):
                if hook is not None:
                    action=menu.addAction(label);action.setObjectName(key)
                    action.triggered.connect(lambda checked=False,callback=hook:callback())
        line.addWidget(button)
    line.addStretch(1)
    if not vertical:
        line.addWidget(progress);line.addWidget(cancel)

    footer=QWidget(tree_panel);footer.setObjectName('sceneTreeFooter3D')
    footer_layout=QVBoxLayout(footer);footer_layout.setContentsMargins(2,4,2,2);footer_layout.setSpacing(2)
    footer_line=QHBoxLayout();footer_line.setContentsMargins(0,0,0,0)
    caption=QLabel('Vertical exaggeration',footer)
    caption.setToolTip('Display-only scale; 1× uses equal metric axes.')
    footer_line.addWidget(caption);footer_line.addStretch(1);footer_line.addWidget(exaggeration)
    footer_layout.addLayout(footer_line)
    if vertical:
        status_line=QHBoxLayout();status_line.setContentsMargins(0,0,0,0)
        status_line.addWidget(progress);status_line.addWidget(cancel);footer_layout.addLayout(status_line)
    progress.setVisible(not hidden_progress);cancel.setVisible(not hidden_cancel)
    tree_panel.layout().addWidget(footer)
    return bar,menus,footer
