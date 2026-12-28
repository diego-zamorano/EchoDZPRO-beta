"""Shared Qt shell with scientific 2D viewport; production readers follow."""
from pathlib import Path
import os
import sys
import traceback
os.environ["PYQTGRAPH_QT_LIB"] = "PySide6"
from PySide6.QtCore import QFile, QIODevice, QEvent, Qt, QTimer, QSignalBlocker, QSize
from PySide6.QtGui import QAction, QActionGroup, QKeySequence, QColor, QIcon
from PySide6.QtUiTools import QUiLoader
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QLabel, QListWidget,
    QListWidgetItem, QDockWidget, QFileDialog, QInputDialog, QColorDialog,
    QMessageBox, QComboBox, QToolButton, QSlider, QGroupBox, QSizePolicy, QSplitter, QCheckBox, QVBoxLayout, QHBoxLayout, QDialog, QPushButton, QAbstractItemView, QMenu, QMenuBar, QProgressBar)
from echodzpro import __version__
from .qt_viewer import ProfilePlot
from .paired import PairView, transfer_acquisition_view
from .sidevu import side_of
from .session import Session, ChannelInfo, recording_family
from .qt_import import ImportDialog
from echodzpro.readers.io import Cancelled
from .demo import demo_project
from .icons import horizon_icon, tool_icon
from .navigation import SLIDER_MAX, slider_state, slider_range
from echodzpro.georeference import native_track
from .qt_processing import ProcessingPanel
from .qt_map import TrackMap, LargeMap
from .session_history import SessionHistory, record_change
import pyqtgraph as pg

class RecordingSelector(QComboBox):
    """Fit the selected label while allowing narrow profile windows."""
    def sizeHint(self):
        hint=super().sizeHint()
        hint.setWidth(self.fontMetrics().horizontalAdvance(self.currentText())+38)
        return hint

    def minimumSizeHint(self):
        return QSize(80,super().minimumSizeHint().height())


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"EchoDZPRO v{__version__}")
        self.setWindowIcon(QIcon(str(Path(__file__).with_name("app_icon.ico"))))
        self.session = Session()
        self.history = SessionHistory()
        self._checkpoints = []
        self._scene3d_process = None
        self._airborne_3d_timing = {}
        self._initial_layout = False
        self._rendered = None
        self._surface_applied = None
        self._surface_importing = False
        self._viewports = {}
        self._pair_cache = {}
        self._individual_sidevu = False
        self._dirty = False
        from .recovery import Recovery
        self.recovery = Recovery(self)
        self._unavailable_channels = ()
        f = QFile(str(Path(__file__).with_name("main.ui")))
        if not f.open(QIODevice.OpenModeFlag.ReadOnly):
            raise RuntimeError(f.errorString())
        loader = QUiLoader()
        try:
            panel = loader.load(f, self)
        finally:
            f.close()
        if panel is None:
            raise RuntimeError(loader.errorString())
        self.setCentralWidget(panel)
        self.setAcceptDrops(True)
        panel.setAcceptDrops(True)
        panel.installEventFilter(self)
        self.notice = panel.findChild(QLabel,"notice")
        host = panel.findChild(QWidget,"plotHost")
        self.plot = ProfilePlot()
        from .qt_annotations import AnnotationTool
        self.plot.annotation_tool=AnnotationTool(self.plot,self)
        self.plot.notice = self.notice
        self.value_notice=QLabel("")
        self.value_notice.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
        self.value_notice.setMinimumWidth(180)
        self.statusBar().addPermanentWidget(self.value_notice,1)
        self.plot.value_notice=self.value_notice
        self.plot.measure_notice=lambda text:self.statusBar().showMessage(text)
        self.plot.measurement.record_change=self._record_measurement_change
        self.plot.picking_tool.history_changed = self._refresh_undo
        self.plot.picking_tool.read_context=self._picking_context
        self.plot.picking_tool.commit=self._commit_picks
        self.plot.picking_tool.notice=lambda text:self.statusBar().showMessage(text)
        self.plot.picking_tool.smart_failed=lambda message:QMessageBox.warning(self,"Smart Picking",message)
        self.picking_progress = QProgressBar()
        self.picking_progress.setObjectName("smartPickingProgress")
        self.picking_progress.setAccessibleName("Calculating Smart Picking preview")
        self.picking_progress.setRange(0, 0)
        self.picking_progress.setTextVisible(False)
        self.picking_progress.setMaximumWidth(130)
        self.statusBar().addPermanentWidget(self.picking_progress)
        self.picking_progress.hide()
        self.smart_progress_dialog=QDialog(self)
        self.smart_progress_dialog.setObjectName("smartPickingProgressDialog")
        self.smart_progress_dialog.setWindowTitle("Smart Picking")
        self.smart_progress_dialog.setModal(False)
        self.smart_progress_dialog.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating,True)
        smart_layout=QVBoxLayout(self.smart_progress_dialog)
        self.smart_progress_label=QLabel("Calculating Smart Picking preview...")
        smart_bar=QProgressBar();smart_bar.setRange(0,0)
        self.smart_progress_cancel=QPushButton("Cancel")
        for widget in (self.smart_progress_label,smart_bar,self.smart_progress_cancel):smart_layout.addWidget(widget)
        def cancel_smart():
            worker=self.plot.picking_tool._smart_worker
            if worker is not None:
                worker.token.cancel()
                self.smart_progress_label.setText("Cancelling...")
                self.smart_progress_cancel.setEnabled(False)
        self.smart_progress_cancel.clicked.connect(cancel_smart)
        self.smart_progress_dialog.rejected.connect(cancel_smart)
        def smart_busy(busy):
            self.picking_progress.setVisible(busy)
            if busy:
                self.smart_progress_label.setText("Calculating Smart Picking preview...")
                self.smart_progress_cancel.setEnabled(True)
                self.smart_progress_dialog.show()
            else:self.smart_progress_dialog.hide()
        self.plot.picking_tool.busy_changed=smart_busy
        host.layout().addWidget(self.plot, 0, 0)
        self.plot.viewport().setAcceptDrops(True)
        self.plot.viewport().installEventFilter(self)
        self.image = self.plot.image
        self.profiles = QListWidget()
        self.horizons = QListWidget()
        self.processing = panel.findChild(QListWidget,"processingList")
        self.inspection = QListWidget()
        self.dock_profiles = self._dock("Profiles",self.profiles,Qt.DockWidgetArea.LeftDockWidgetArea)
        self.dock_inspection = self._dock("Recording inspection",self.inspection,Qt.DockWidgetArea.LeftDockWidgetArea)
        self.dock_picking = self._dock("Horizon details",self.horizons,Qt.DockWidgetArea.RightDockWidgetArea)
        # Keep full lists as optional detailed views; compact controls are primary.
        for dock in (self.dock_profiles,self.dock_inspection,self.dock_picking):
            dock.hide()
        self.channel_selector=panel.findChild(QComboBox,"channelSelector")
        self.horizon_selector=panel.findChild(QComboBox,"horizonSelector")
        self.trace_slider=panel.findChild(QSlider,"traceSlider")
        self.nav_label=panel.findChild(QLabel,"navLabel")
        self.picking_group=panel.findChild(QGroupBox,"pickingGroup")
        self.channel_selector.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        self.channel_selector.setMinimumWidth(84)
        self.channel_selector.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self.channel_selector.setMaximumWidth(380)
        self.channel_selector.view().setMinimumWidth(420)
        self.horizon_selector.setSizePolicy(QSizePolicy.Policy.Fixed,QSizePolicy.Policy.Fixed)
        self.horizon_selector.setMaximumWidth(260)
        self._fit_horizon_selector()
        self.channel_selector.currentIndexChanged.connect(self._channel_combo_changed)
        self.horizon_selector.currentIndexChanged.connect(self._horizon_combo_changed)
        self.trace_slider.setRange(0,SLIDER_MAX)
        self.trace_slider.valueChanged.connect(self._slider_changed)
        self.plot.getViewBox().sigRangeChanged.connect(self._sync_slider)
        body_row=panel.findChild(QWidget,"bodyRow")
        body=body_row.layout()
        top_bar=panel.findChild(QWidget,"topBar")
        plot_column=panel.findChild(QWidget,"plotColumn")
        right=panel.findChild(QWidget,"rightPanel")
        header_layout=top_bar.layout()
        plot_column.layout().removeWidget(self.notice)
        self.file_selector=RecordingSelector(top_bar)
        self.file_selector.setObjectName("fileSelector")
        from .modality_indicator import style_recording_selector
        style_recording_selector(self.file_selector)
        font=self.file_selector.font()
        font.setBold(True)
        self.file_selector.setFont(font)
        self.file_selector.setSizePolicy(QSizePolicy.Policy.Maximum,QSizePolicy.Policy.Fixed)
        self.file_selector.currentTextChanged.connect(lambda _:self.file_selector.updateGeometry())
        self.file_selector.currentIndexChanged.connect(self._file_combo_changed)
        self.file_selector.setToolTip("Select a recording or Add / Remove files.")
        header_layout.insertWidget(1,self.file_selector)
        self.frequency_label=QLabel('',top_bar)
        self.frequency_label.setObjectName('channelFrequency')
        self.frequency_label.setToolTip('Frequency supplied by the channel metadata.')
        self.frequency_label.hide()
        header_layout.insertWidget(header_layout.indexOf(self.file_selector)+1,self.frequency_label)
        self.notice.setWordWrap(False)
        self.notice.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        header_layout.insertWidget(header_layout.indexOf(self.picking_group),self.notice,1)
        tools=panel.findChild(QWidget,"sideTools")
        body.removeWidget(tools)
        plot_column.layout().removeWidget(host)
        profile_row=QHBoxLayout()
        profile_row.setSpacing(3)
        profile_row.addWidget(tools)
        profile_row.addWidget(host,1)
        plot_column.layout().insertLayout(0,profile_row,1)
        body.removeWidget(plot_column)
        body.removeWidget(right)
        # Keep the full-height map/history/layers column beside BOTH
        # the acoustic toolbar and the viewport, not underneath the toolbar.
        panel.layout().removeWidget(top_bar)
        panel.layout().removeWidget(body_row)
        left=QWidget(panel)
        left.setObjectName("acousticWorkspace")
        left_layout=QVBoxLayout(left)
        left_layout.setContentsMargins(0,0,0,0)
        left_layout.setSpacing(1)
        self._workspace_menu = QMenuBar(left)
        self._workspace_menu.setNativeMenuBar(False)
        left_layout.addWidget(self._workspace_menu)
        left_layout.addWidget(top_bar)
        body.addWidget(plot_column,1)
        left_layout.addWidget(body_row,1)
        self.workspace_splitter=QSplitter(Qt.Orientation.Horizontal,panel)
        self.workspace_splitter.setObjectName("workspaceSplitter")
        self.workspace_splitter.setChildrenCollapsible(False)
        self.workspace_splitter.addWidget(left)
        self.workspace_splitter.addWidget(right)
        self.workspace_splitter.setStretchFactor(0,1)
        self.workspace_splitter.setStretchFactor(1,0)
        self.workspace_splitter.setSizes([1000,220])
        self.workspace_splitter.setHandleWidth(6)
        panel.layout().addWidget(self.workspace_splitter,1)
        right.setMinimumWidth(220)
        plot_column.setMinimumWidth(300)
        self.panel_splitter=QSplitter(Qt.Orientation.Vertical,right)
        self.panel_splitter.setObjectName("panelSplitter")
        self.panel_splitter.setChildrenCollapsible(False)
        history_group=QGroupBox("History",right)
        history_group.setObjectName("historyGroup")
        history_layout=QVBoxLayout(history_group)
        history_layout.setContentsMargins(3,3,3,3)
        self.history_list=QListWidget(history_group)
        self.history_list.setObjectName("historyList")
        self.history_list.setToolTip("Click an action to restore it; right-click to save a session checkpoint. Ctrl+Z / Ctrl+Shift+Z step through edits.")
        self.history_list.itemClicked.connect(self._history_jump)
        self.history_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.history_list.customContextMenuRequested.connect(self._history_context_menu)
        history_layout.addWidget(self.history_list)
        for name in ("mapGroup","historyGroup","processingGroup"):
            group=panel.findChild(QGroupBox,name)
            right.layout().removeWidget(group)
            self.panel_splitter.addWidget(group)
        self.panel_splitter.setStretchFactor(0,5)
        self.panel_splitter.setStretchFactor(1,2)
        self.panel_splitter.setStretchFactor(2,3)
        self.panel_splitter.setSizes([360,145,220])
        self.panel_splitter.setHandleWidth(6)
        right.layout().addWidget(self.panel_splitter)
        panel.findChild(QWidget,"sideTools").setSizePolicy(QSizePolicy.Policy.Fixed,QSizePolicy.Policy.Expanding)
        panel.layout().setSpacing(1)
        panel.layout().setContentsMargins(3,2,3,3)
        panel.layout().setStretch(0,1)
        top_bar.layout().setSpacing(3)
        panel.findChild(QWidget,"mainTools").setSizePolicy(QSizePolicy.Policy.Fixed,QSizePolicy.Policy.Preferred)
        self.picking_group.layout().setContentsMargins(3,2,3,2)
        self.trace_slider.setMinimumWidth(80)
        self.trace_slider.setMaximumWidth(16777215)
        self.trace_slider.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed)
        self.processing.setAlternatingRowColors(True)
        self.processing_panel=ProcessingPanel(self.processing, panel.findChild(QGroupBox,"processingGroup").layout(), self)
        self.map_notice=panel.findChild(QLabel,"mapNotice")
        self.track_plot=TrackMap(self)
        self.track_plot.viewport().setAcceptDrops(True)
        self.track_plot.viewport().installEventFilter(self)
        self.plot.getViewBox().sigRangeChanged.connect(self.track_plot.update_viewport)
        self.track_plot.hide()
        map_layout=panel.findChild(QGroupBox,"mapGroup").layout()
        self.basemap_toggle=QCheckBox("Online base map",self)
        self.basemap_toggle.setObjectName("basemapToggle")
        self.basemap_toggle.setToolTip("Right-click map to select satellite, street map or track only.")
        self.basemap_toggle.setChecked(True)
        self.basemap_toggle.hide()
        self.track_plot.basemap=True
        self.basemap_toggle.toggled.connect(self._toggle_basemap)
        self.map_notice.hide()
        map_layout.setSpacing(1)
        map_layout.setContentsMargins(3,2,3,3)
        map_layout.addWidget(self.track_plot,1)
        self.track_plot.add_controls(map_layout)
        self.map_attribution=QLabel("")
        self.map_attribution.setWordWrap(True)
        self.map_attribution.setStyleSheet("font-size: 9px;")
        self.track_plot.attribution=self.map_attribution
        self.track_plot.update_attribution()
        self.map_attribution.setOpenExternalLinks(True)
        map_layout.addWidget(self.map_attribution)
        self._map_profile=object()
        self._rendered_stack=None
        panel.findChild(QLabel,"mapNotice").setStyleSheet("background:#eef2f5;color:#586779;padding:8px;")
        self.setStyleSheet("QToolButton { padding: 3px; } QGroupBox { font-weight: 600; } QComboBox { padding: 3px; }")

        self.profiles.currentItemChanged.connect(self._profile_changed)
        self.horizons.currentItemChanged.connect(self._horizon_changed)
        self.actions = {}
        file = self.menuBar().addMenu("&File")
        edit = self.menuBar().addMenu("&Edit")
        view = self.menuBar().addMenu("&View")
        from .qt_compare import ChannelComparison
        self.comparison = ChannelComparison(self)
        self.plot.sample_inspected.connect(self.comparison.inspect_sample)
        self.plot.profile_reset.connect(self.comparison.reset)
        self._action("compare_rsd", "Compare RSD channels", self.comparison.show, view)
        # Measurement tools live only in the left sidebar.
        settings = self.menuBar().addMenu("&Settings")
        self.menuBar().addMenu(self.processing_panel.menu)
        from .qt_vertical_cut_controller import run_vertical_cut
        self._action("cut_vertical","Cut vertical range...",lambda:run_vertical_cut(self),self.processing_panel.menu)
        self.processing_panel.menu.insertAction(self.processing_panel.gain_menu.menuAction(),self.actions["cut_vertical"])
        cut_merge=self.menuBar().addMenu("Cut && Merge")
        picking = self.menuBar().addMenu("&Picking")
        scene3d_menu = self.menuBar().addMenu("&3D Mode")
        # Keep the QAction wrappers alive for the lifetime of their menus (PySide6).
        self._menu_actions = self.menuBar().actions()
        toolbar = panel.findChild(QWidget,"mainTools").layout()
        self.picking_group.hide()
        self._action("show_picking_toolbar","Show/hide picking toolbar",
                     lambda checked:self.picking_group.setVisible(checked),picking,checkable=True)
        pickbar = panel.findChild(QWidget,"pickingTools").layout()
        self.horizon_color_button = QToolButton(self)
        self.horizon_color_button.setObjectName("horizonColorButton")
        self.horizon_color_button.setToolTip("Change horizon color")
        self.horizon_color_button.setAccessibleName("Change horizon color")
        self.horizon_color_button.setIconSize(QSize(16, 16))
        self.horizon_color_button.setFixedSize(22, 26)
        self.horizon_color_button.clicked.connect(self.change_color)
        pickbar.insertWidget(pickbar.indexOf(self.horizon_selector), self.horizon_color_button)
        sidebar = panel.findChild(QWidget,"sideTools").layout()
        self._action("open_rsd","Open File...",self.open_rsd,file,shortcut="Ctrl+O")
        self._action("open_project","Load Project...",self.open_rsd_project,file)
        self._action("save_project","Save Project...",self.save_rsd_project,file)
        self._action("recover_project","Recover Project...",self.recover_project,file)
        self._action("undo","Undo",lambda:self._history_step("undo"),edit,shortcut="Ctrl+Z")
        self._action("redo","Redo",lambda:self._history_step("redo"),edit,shortcut="Ctrl+Shift+Z")
        self._action("add","Add Horizon",self.new_picking,None)
        self._action("delete","Delete horizon",lambda:self._command("delete"),None)
        self._action("rename","Rename horizon...",self.rename,None)
        self._action("visibility","Toggle horizon visibility",self.toggle_visibility,None)
        self._action("lock","Toggle horizon lock",self.toggle_lock,None)
        for mode, title in (("manual", "Manual Picking"), ("smart", "Smart Picking")):
            action = self._action(f"pick_{mode}", title,
                                  lambda _checked, m=mode: self._select_picking_mode(m),
                                  None, checkable=True)
            button = self._toolbutton(pickbar, action)
            button.setStyleSheet("QToolButton:checked { background-color: #d5e7ff; border: 2px solid #315a98; border-radius: 4px; }")
        self._action("pick_gap", "Eraser — erase pick / gap", lambda: self.plot.picking_tool.start("gap"), None)
        self._action("pick_accept", "Preview or accept picking (Enter)", self._accept_picking_draft, None, pickbar)
        self._action("pick_cancel", "Discard current picking points...", self._discard_picking_draft, None, pickbar)
        self._action("pick_auto","Detect bottom (P1)...",self.auto_bottom,None)
        self._action("pick_settings","Picking detection settings...",self.pick_settings,None)
        detail=QMenu("Picking Settings",self)
        self.picking_settings_menu=detail
        detail.addAction(self.actions["add"])
        self._action("load_picking","Load Picking...",self.load_picking,detail)
        recorded=self._action("load_automatic_picking","Load automatic picking",self.load_recorded_picking,detail)
        recorded.setToolTip("Load the instrument-recorded bottom into P1; existing picks are preserved.")
        self._action("save_picking","Save Picking...",self.save_picking,detail)
        self._action("export_picking","Export Picking...",self.export_picking,detail)
        self._action("clear_picking","Clear picking",self.clear_active_picking,detail)
        detail.addSeparator()
        self._action("picking_interpolation","Picking interpolation...",self.pick_interpolation,detail)
        detail.addSeparator()
        pick_menu=QToolButton(self);pick_menu.setObjectName("pickingMenuButton");pick_menu.setIcon(tool_icon("picking_settings_gear"))
        pick_menu.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        pickbar.insertWidget(pickbar.indexOf(self.horizon_color_button),pick_menu)
        pick_menu.setToolTip("Picking Settings")
        for key in ("delete","rename","visibility","lock","pick_gap","pick_settings"):detail.addAction(self.actions[key])
        pick_menu.setMenu(detail)
        bottom=panel.findChild(QWidget,"bottomNav").layout()
        nav = QWidget(panel)
        nav.setObjectName("profileViewControls")
        horizontal = QHBoxLayout(nav)
        horizontal.setContentsMargins(0,0,0,0)
        horizontal.setSpacing(2)
        vertical_controls = QWidget(panel)
        vertical_controls.setObjectName("profileVerticalControls")
        vertical = QVBoxLayout(vertical_controls)
        vertical.setContentsMargins(0,0,0,0)
        vertical.setSpacing(2)
        self._action("reset_view","Reset view",self.plot.reset_view,None,horizontal)
        self._shrink_buttons={}
        for key,title,factors in (
            ("stretch_h","Stretch Horizontal +",(1.25,1.)),
            ("shrink_h","Stretch Horizontal -",(.8,1.)),
            ("stretch_v","Stretch Vertical +",(1.,1.25)),
            ("shrink_v","Stretch Vertical -",(1.,.8))):
            controls = horizontal if factors[1] == 1. else vertical
            if key.startswith('shrink_'):
                axis=0 if key=='shrink_h' else 1
                self._action(key,title,lambda a=axis:self.plot.shrink_screen_axis(a),None,controls)
                button=controls.itemAt(controls.count()-1).widget()
                button.setToolTip(title+' — at the full profile, press twice to add margins')
                self._shrink_buttons[axis]=button
            else:
                self._action(key,title,lambda f=factors:self.plot.move(zoom=f),None,controls)
        self._sync_shrink_controls()
        vertical.setAlignment(Qt.AlignmentFlag.AlignLeft)
        bottom.removeWidget(self.trace_slider)
        bottom.removeWidget(self.nav_label)
        bottom.addWidget(nav)
        bottom.addWidget(self.nav_label)
        bottom.addWidget(self.trace_slider,1)
        
        for key,title,mode in (("measure_ab","AB distance","ab"),("measure_depth","Point depth","depth"),
                               ("measure_shadow","Shadow height","shadow")):
            action = self._action(key, title, lambda _checked, m=mode: self.plot.measurement.start(m),
                                  None, checkable=True)
            button = self._toolbutton(sidebar, action)
            button.setStyleSheet("QToolButton:checked { background-color: #d5e7ff; border: 2px solid #315a98; border-radius: 4px; }")
        self.plot.measurement.mode_changed = self._refresh_measure_buttons
        self._action("measure_clear","Clear measurement",self.plot.measurement.clear,edit)
        from .qt_export import export_active
        self._action("export","Export...",lambda:export_active(self),file)
        self._action("cut","Cut interval...",self.cut_interval,cut_merge)
        self._action("merge","Merge profiles...",self.merge_profiles,cut_merge)
        self._action("settings","RSD coordinate reference system...",self.rsd_datum_settings,settings)
        self._action("advanced_import","Advanced import (GPS and acquisition settings)",lambda enabled:None,settings,checkable=True)
        from .coordinate_settings import configure
        self._action("coordinate_reference","Profile coordinate reference...",lambda:configure(self),settings)
        palette_button=QToolButton(self)
        palette_button.setObjectName("paletteButton")
        palette_button.setIcon(tool_icon("color"))
        palette_button.setIconSize(QSize(20,20))
        palette_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        palette_button.setFixedSize(28,28)
        palette_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        from PySide6.QtWidgets import QFrame
        def separator():
            line=QFrame()
            line.setFrameShape(QFrame.Shape.HLine)
            line.setFixedHeight(4)
            line.setStyleSheet("color:#a1adb9")
            return line
        sidebar.setSpacing(2)
        sidebar.insertWidget(0,palette_button)
        sidebar.insertWidget(1,separator())
        panel.findChild(QWidget,"mainTools").hide()
        sidebar.addWidget(separator())
        for key,title,mode in (("waypoint","Waypoint","waypoint"),("brush","Brush","brush"),("annotation_erase","Eraser — drawings and markers","erase")):
            a=self._action(key,title,lambda _checked,m=mode:self.plot.annotation_tool.start(m),None,checkable=True)
            b=self._toolbutton(sidebar,a)
            b.setStyleSheet("QToolButton:checked { background-color: #d5e7ff; border: 2px solid #315a98; border-radius: 4px; }")
            if mode=="waypoint":
                b.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
                b.customContextMenuRequested.connect(lambda pos, button=b:self.plot.annotation_tool.waypoint_menu(button,pos))
                b.setToolTip("Waypoint — right-click for color and export")
            if mode=="brush":
                b.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
                b.customContextMenuRequested.connect(lambda _:self.plot.annotation_tool.choose_color())
                b.setToolTip("Brush — right-click to choose color")
        self._action("clear_annotations","Clear All...",self.clear_annotations,edit,sidebar)
        sidebar.addWidget(separator())
        self._action("capture","Capture profile PNG",self.capture_profile,None,sidebar)
        sidebar.addStretch(1)
        sidebar.addWidget(vertical_controls, alignment=Qt.AlignmentFlag.AlignLeft)
        colors=QMenu("Palette",palette_button)
        palette_button.setMenu(colors)
        from .qt_palette import install_palette
        from .palettes import PALETTE_NAMES
        self.palette_control=install_palette(colors,self.plot)
        palette_button.setToolTip("Palette, brightness and contrast")
        # Keep programmatic actions for compatibility without duplicated menu rows.
        for name in PALETTE_NAMES:
            action=QAction(name,self)
            action.triggered.connect(lambda checked=False,n=name:self.palette_control.select(n))
            self.actions["palette_"+name]=action
        self._action("large_map","Large location map...",self.open_large_map,view)
        from .qt_file_info import show_file_info
        from .qt_wiggle import show_wiggle
        self._action("file_info","File Info...",lambda:show_file_info(self),view)
        self._action("trace_wiggle","Trace Wiggle...",lambda:show_wiggle(self),view)
        self._action("scene3d","Open 3D Viewer",self.open_scene3d,scene3d_menu)
        self._action("scene3d_sidevu","3D viewer with SideVu projection...",lambda:self.open_scene3d(with_sidevu=True),None)
        self._action("scene3d_recorded_bottom","3D viewer with recorded RSD bottom...",lambda:self.open_scene3d(with_recorded_bottom=True),None)
        self._action("open_scene3d_archive","Open 3D scene snapshot...",self.open_scene3d_archive,None)
        from .qt_spectrum import show_spectrum
        self._action("frequency_spectrum","Frequency Spectrum...",lambda: show_spectrum(self),view)
        self._action("individual_sidevu","Show individual SideVu channels",self._set_individual_sidevu,None,checkable=True)
        self._action("sidevu_overview","SideVu paired overview...",self.open_sidevu_overview,None)
        self._action("recorded_bottom","Show recorded bottom (not P1)",self.plot.show_recorded_bottom,None,checkable=True)
        from .qt_multiples import MultipleOverlay
        self.multiples = MultipleOverlay(self)
        self.multiples.action = self._action("multiples","Water-bottom multiples (diagnostic)...",
                                             self.multiples.toggle,view,checkable=True)
        self.plot.horizontal_axis_changed.connect(self.multiples.clear)
        self._action("gpr_display","Radar display settings...",self.configure_gpr_display,settings)
        self._action("airborne_3d_timing","Airborne 3D timing...",self.configure_airborne_3d_timing,settings)
        self._action("air_reference","Airborne reference and calculator...",self.configure_air_reference,view)
        self._action("load_surface_csv","Load airborne surface CSV...",self.load_airborne_surface,view)
        action=self._action("show_surface_relative","Surface-relative time",self._toggle_surface_relative,view,checkable=True)
        action.setToolTip("CSV times are instrument times in ns; ReflexW delays are not applied. Display uses nearest-neighbour shifting.")
        self._action("air_navigation","Attach airborne navigation CSV...",self.attach_air_navigation,view)
        self._action("seismic_display","Seismic display settings...",self.configure_seismic_display,view)
        axis_menu = settings.addMenu("Horizontal axis")
        self._horizontal_axis_menu = axis_menu
        self._axis_actions = QActionGroup(self)
        for key, label, metric in (("trace_axis", "Trace Number", False), ("distance_axis", "Distance (m)", True)):
            action = self._action(key,label,lambda checked, m=metric: self.plot.set_distance_axis(m),
                                  axis_menu,checkable=True)
            self._axis_actions.addAction(action)
        self.plot.horizontal_axis_changed.connect(self._refresh_horizontal_axis)
        self._refresh_horizontal_axis()
        self._action("background","Dark plot background",self._background,view,checkable=True)
        self.actions["background"].setChecked(True)
        self.setMinimumSize(900,520)
        self.resize(1200,740)
        self.refresh()

    def showEvent(self,event):
        super().showEvent(event)
        self.recovery.timer.start()
        if not self._initial_layout:
            self._initial_layout=True
            QTimer.singleShot(0,self._set_initial_layout)

    def _set_initial_layout(self):
        width=self.workspace_splitter.width()
        side=max(220,round(width*.12))
        self.workspace_splitter.setSizes([max(300,width-side),side])
        h=self.panel_splitter.height()
        self.panel_splitter.setSizes([round(h*.48),round(h*.22),round(h*.30)])
        self._align_map()

    def _align_map(self):
        right=self.centralWidget().findChild(QWidget,"rightPanel")
        right.layout().setContentsMargins(0,0,0,0)

    def _history_refresh(self):
        with QSignalBlocker(self.history_list):
            self.history_list.clear()
            for i,(name,_) in enumerate(self._checkpoints):
                item=QListWidgetItem("📌 " + name)
                item.setData(Qt.ItemDataRole.UserRole, ("checkpoint",i))
                item.setToolTip("Session checkpoint. Click to restore; right-click to delete. Not saved in the project file.")
                self.history_list.addItem(item)
            for i,action in enumerate(self.history.actions):
                item=QListWidgetItem(action.label)
                item.setData(Qt.ItemDataRole.UserRole, ("action",i))
                if i>=self.history.cursor:item.setForeground(QColor("#8a8a8a"))
                if action.undo is None:item.setToolTip("Session starting point; not reversible.")
                self.history_list.addItem(item)
            self.history_list.setCurrentRow(len(self._checkpoints)+self.history.cursor-1 if self.history.cursor else -1)

    def _history_context_menu(self, pos):
        item = self.history_list.itemAt(pos)
        if item is None:
            return
        kind, index = item.data(Qt.ItemDataRole.UserRole)
        menu = QMenu(self.history_list)
        if kind == "checkpoint":
            restore = menu.addAction("Restore checkpoint")
            delete = menu.addAction("Delete checkpoint")
            choice = menu.exec(self.history_list.viewport().mapToGlobal(pos))
            if choice is restore:
                self._restore_checkpoint(index)
            elif choice is delete:
                self._checkpoints.pop(index)
                self._history_refresh()
        else:
            save = menu.addAction("Save checkpoint...")
            if menu.exec(self.history_list.viewport().mapToGlobal(pos)) is save:
                name, ok = QInputDialog.getText(self, "Save checkpoint",
                    "Checkpoint name (available until the project is closed):", text=item.text())
                if ok and name.strip():
                    self._save_checkpoint(index, name.strip())

    def _save_checkpoint(self, index, name):
        from .checkpoints import Checkpoint
        if len(self._checkpoints) >= 20:
            self.statusBar().showMessage("Maximum 20 checkpoints; delete one first.",10000)
            return False
        before = self.history.cursor
        target = index + 1
        if self.plot.airborne_surface_active and any(a.picking for a in self.history.actions[min(before,target):max(before,target)]):
            self.statusBar().showMessage("Picking history is unavailable in surface-relative view.",10000)
            return False
        snapshot = None
        error = None
        try:
            if self.history.move_to(target) != target:
                raise RuntimeError("This history state cannot be reached.")
            snapshot = Checkpoint.capture(self.session)
        except (ValueError, RuntimeError, MemoryError) as exc:
            error = str(exc)
        finally:
            try:
                if self.history.move_to(before) != before:
                    raise RuntimeError("Could not return to the previous history state.")
            except RuntimeError as exc:
                error = str(exc)
        if error:
            self.refresh()
            self.statusBar().showMessage(error,10000)
            return False
        self._checkpoints.append((name, snapshot))
        self._history_refresh()
        self.statusBar().showMessage("Checkpoint saved for this session.",5000)
        return True

    def _restore_checkpoint(self, index):
        from .checkpoints import Checkpoint
        if len(self._checkpoints) >= 20:
            self._history_refresh()
            self.statusBar().showMessage("Delete a checkpoint to reserve the current state before restoring.",10000)
            return
        name, snapshot = self._checkpoints[index]
        try:
            backup = Checkpoint.capture(self.session)
            project = snapshot.materialize()
            self.session.attach(project, metadata=snapshot.metadata, demo=snapshot.demo)
        except (ValueError, TypeError, RuntimeError, MemoryError) as exc:
            self._history_refresh()
            self.statusBar().showMessage(str(exc),10000)
            return
        self.session._selected = dict(snapshot.selected)
        self.session._active_by_file = dict(snapshot.active_by_file)
        self._checkpoints.append(("Before restoring " + name, backup))
        self.recovery.reset()
        self.plot.picking_tool.clear()
        self.plot.measurement.clear()
        self.plot.annotation_tool.clear()
        self.actions["show_surface_relative"].setChecked(False)
        self.history.clear()
        self.history.record("Restored checkpoint: " + name)
        self._viewports.clear()
        self._pair_cache.clear()
        self._unavailable_channels = ()
        self.plot.set_profile(None)
        self.plot.clear_display_memory()
        self._rendered = None
        self._dirty = True
        self.refresh()
        self.statusBar().showMessage("Checkpoint restored. Previous state saved as a checkpoint.",10000)

    def _refresh_undo(self):
        check=getattr(self._scene3d_process,'request_snapshot_check',None)
        if callable(check):check()
        tool = self.plot.picking_tool
        draft = tool.anchor_history
        for op in ("undo", "redo"):
            enabled = bool(draft[op]) if any(draft.values()) else getattr(self.history, "can_" + op)
            if enabled and self.plot.airborne_surface_active and not any(draft.values()):
                index=self.history.cursor-1 if op=="undo" else self.history.cursor
                enabled=not self.history.actions[index].picking
            self.actions[op].setEnabled(enabled)
        for mode in ("manual", "smart"):
            self.actions[f"pick_{mode}"].setChecked(tool.mode == mode)
        for key in ("pick_accept", "pick_cancel"):
            self.actions[key].setVisible(tool.mode in ("manual", "smart"))
            waiting = key == "pick_accept" and tool.mode == "smart" and tool.busy
            self.actions[key].setEnabled(bool(tool.anchors) and not waiting)

    def _select_picking_mode(self, mode):
        tool = self.plot.picking_tool
        if tool.mode != mode:
            tool.start(mode)
        elif mode == "manual" and not tool.anchors:
            tool.clear()
            self._refresh_undo()
        else:
            self._refresh_undo()
            self.plot.setFocus()

    def _discard_picking_draft(self):
        tool = self.plot.picking_tool
        if tool.mode not in ("manual", "smart") or not tool.anchors:
            return
        answer = QMessageBox.question(
            self, "Discard current picking?", "Delete all points in the current picking operation?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        if answer == QMessageBox.StandardButton.Yes:
            tool.start(tool.mode)
        else:
            self.plot.setFocus()

    def _accept_picking_draft(self):
        self.plot.picking_tool.accept()
        self.plot.setFocus()

    def _history_step(self,op):
        if self.plot.picking_tool.anchor_step(op):
            return
        if self.plot.airborne_surface_active:
            index=self.history.cursor-1 if op=="undo" else self.history.cursor
            if 0<=index<len(self.history.actions) and self.history.actions[index].picking:
                self.statusBar().showMessage("Picking history is unavailable in surface-relative view.",10000)
                return
        try:
            if getattr(self.history,op)():
                self._dirty=True
                self.plot.picking_tool.clear()
                self.plot.measurement.clear()
                self.plot.annotation_tool.clear()
                self.refresh()
        except RuntimeError as exc:
            self.statusBar().showMessage(str(exc),10000)

    def _history_jump(self,item):
        kind,index=item.data(Qt.ItemDataRole.UserRole)
        if kind == "checkpoint":
            self._restore_checkpoint(index)
            return
        before=self.history.cursor
        error=None
        target=index+1
        if self.plot.airborne_surface_active and any(a.picking for a in self.history.actions[min(before,target):max(before,target)]):
            self._history_refresh()
            self.statusBar().showMessage("Picking history is unavailable in surface-relative view.",10000)
            return
        try:
            self.history.move_to(target)
        except RuntimeError as exc:
            error=str(exc)
        if self.history.cursor!=before:
            self._dirty=True
            self.plot.picking_tool.clear()
            self.plot.measurement.clear()
            self.plot.annotation_tool.clear()
        self.refresh()
        if error:self.statusBar().showMessage(error,10000)

    def _record_change(self,label,history,before,after,*,picking):
        active=self.session.active
        if active is not None:label+=" — "+self.session.compact_label(active)
        record_change(self.history,label,history,before,after,picking=picking)

    def menuBar(self):
        return self._workspace_menu

    def _refresh_horizontal_axis(self):
        self._horizontal_axis_menu.setEnabled(self.plot.can_change_horizontal_axis)
        self.actions["distance_axis"].setEnabled(bool(self.plot.can_use_distance_axis))
        self.actions["distance_axis"].setStatusTip(self.plot._axis_distance_note)
        self.actions["distance_axis" if self.plot.distance_axis else "trace_axis"].setChecked(True)

    def _dock(self,title,widget,area):
        dock = QDockWidget(title,self)
        dock.setObjectName(title.replace(" ","")+"Dock")
        dock.setWidget(widget)
        self.addDockWidget(area,dock)
        return dock

    def _action(self,key,title,callback,menu,toolbar=None,shortcut=None,checkable=False):
        a = QAction(title,self)
        a.setObjectName(key+"Action")
        a.setToolTip(title)
        a.setCheckable(checkable)
        a.setIcon(tool_icon("erase" if key=="pick_gap" else key))
        if shortcut:
            a.setShortcut(QKeySequence(shortcut))
        a.triggered.connect(callback if checkable else lambda checked=False:callback())
        self.actions[key]=a
        if menu is not None:menu.addAction(a)
        else:self.addAction(a)
        if toolbar is not None:
            self._toolbutton(toolbar,a)
        return a

    def _toolbutton(self,layout,action):
        button=QToolButton(self)
        button.setDefaultAction(action)
        button.setIconSize(QSize(20,20))
        button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        button.setFixedSize(28,28)
        layout.addWidget(button)
        return button

    def _file_combo_changed(self,index):
        if index<0:return
        digest=self.file_selector.itemData(index)
        if digest is None:
            # Restore current selection before opening the modal manager.
            active=self.session.active
            with QSignalBlocker(self.file_selector):
                self.file_selector.setCurrentIndex(self.file_selector.findData(active.profile.source.sha256) if active else -1)
            self.manage_recordings()
        else:
            self.session.select_recording(digest)
            self.refresh()

    def manage_recordings(self):
        """One list item per acquisition; remove whole files, not source data."""
        if not self.session.entries or self.session.demo:return
        dlg=QDialog(self)
        dlg.setWindowTitle("Add / Remove files")
        dlg.resize(580,330)
        layout=QVBoxLayout(dlg)
        layout.addWidget(QLabel("Select one recording to move, or one or more to remove from the session."))
        listing=QListWidget(dlg)
        listing.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        for digest,path in self.session.recordings:
            count=sum(e.profile.source.sha256==digest for e in self.session.entries)
            item=QListWidgetItem(f"{path.name} — {count} channel(s)")
            item.setData(Qt.ItemDataRole.UserRole,digest)
            item.setToolTip(str(path))
            listing.addItem(item)
        layout.addWidget(listing,1)
        controls=QHBoxLayout()
        add=QPushButton("Add Files...",dlg)
        remove=QPushButton("Remove selected",dlg)
        close=QPushButton("Close",dlg)
        up = QPushButton("Move up", dlg)
        down = QPushButton("Move down", dlg)
        apply_order = QPushButton("Apply order", dlg)
        original = tuple(digest for digest, _ in self.session.recordings)

        def order():
            return tuple(listing.item(i).data(Qt.ItemDataRole.UserRole) for i in range(listing.count()))

        def update_controls():
            selected = listing.selectedItems()
            index = listing.row(selected[0]) if len(selected) == 1 else -1
            up.setEnabled(index > 0)
            down.setEnabled(0 <= index < listing.count() - 1)
            changed = order() != original
            apply_order.setEnabled(changed)
            add.setEnabled(not changed)
            remove.setEnabled(bool(selected) and not changed)
            close.setText("Cancel" if changed else "Close")

        def move_selected(step):
            index = listing.row(listing.selectedItems()[0])
            with QSignalBlocker(listing):
                item = listing.takeItem(index)
                listing.insertItem(index + step, item)
                listing.setCurrentItem(item)
            update_controls()

        listing.itemSelectionChanged.connect(update_controls)
        up.clicked.connect(lambda: move_selected(-1))
        down.clicked.connect(lambda: move_selected(1))
        apply_order.clicked.connect(dlg.accept)
        update_controls()
        add.clicked.connect(lambda:dlg.done(2))
        remove.clicked.connect(lambda:dlg.done(3))
        close.clicked.connect(dlg.reject)
        for button in (up,down,apply_order,add,remove,close):controls.addWidget(button)
        layout.addLayout(controls)
        try:
            result=dlg.exec()
            requested = order()
            selected=[i.data(Qt.ItemDataRole.UserRole) for i in listing.selectedItems()]
        finally:dlg.deleteLater()
        if result == QDialog.DialogCode.Accepted:
            if self.session.project.reorder_recordings(requested):
                self._dirty = True
                project = self.session.project
                self.history.record("Reorder recordings",
                                    lambda: project.reorder_recordings(original),
                                    lambda: project.reorder_recordings(requested))
                self.refresh()
        elif result==2:self.open_rsd()
        elif result==3 and selected:
            self.remove_recordings(selected)

    def remove_recordings(self,digests):
        digests=set(digests)
        if not digests:return
        if QMessageBox.question(self,"Remove recordings?",
            "Remove selected recordings and their session interpretations? Original recording files remain on disk. This action cannot be undone.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel)!=QMessageBox.StandardButton.Yes:return
        self.session.remove_recordings(digests)
        # Older journal callbacks can retain removed acoustic profiles. Keep
        # labels as a non-reversible history, release their callbacks.
        from .session_history import Action
        self.history.actions=[Action(a.label) for a in self.history.actions[:self.history.cursor]]
        self.history.cursor=len(self.history.actions)
        self.history.record(f"Remove {len(digests)} recording(s)")
        self._viewports={k:v for k,v in self._viewports.items() if k[0].sha256 not in digests}
        self._pair_cache={k:v for k,v in self._pair_cache.items() if all(p.source.sha256 not in digests for p in k)}
        self._unavailable_channels=()  # avoid stale diagnostics for removed files
        self._dirty=bool(self.session.entries)
        self.refresh()

    def _channel_combo_changed(self,index):
        if index >= 0:
            self.session.select(self.channel_selector.itemData(index))
            self.refresh()

    def _horizon_combo_changed(self,index):
        self._fit_horizon_selector()
        if index >= 0:
            self.session.select_horizon(self.horizon_selector.itemData(index))
            with QSignalBlocker(self.horizons):
                self.horizons.setCurrentRow(index)
            self._refresh_actions()

    def _fit_horizon_selector(self):
        combo = self.horizon_selector
        combo.setFixedWidth(max(54, min(260, combo.fontMetrics().horizontalAdvance(combo.currentText()) + 32)))

    def _sync_slider(self,*args):
        if self.plot.display_geometry is None:
            value, enabled = 0, False
        else:
            value, enabled = slider_state(self.plot.display_geometry,self.plot.getViewBox().viewRange())
        with QSignalBlocker(self.trace_slider):
            self.trace_slider.setValue(value)
            self.trace_slider.setEnabled(enabled)
        self.nav_label.setText("Along-track position" if enabled else ("Full track — zoom to scroll" if self.plot.display_geometry is not None else "No profile"))
        self._sync_shrink_controls()

    def _sync_shrink_controls(self):
        for axis,button in getattr(self,'_shrink_buttons',{}).items():
            full=self.plot.at_full_extent(axis)
            button.setStyleSheet('QToolButton { background-color: #d76666; border: 1px solid #a52d2d; border-radius: 3px; }' if full else '')

    def _slider_changed(self,value):
        if self.plot.display_geometry is not None:
            self.plot._set_range(slider_range(self.plot.display_geometry,self.plot.getViewBox().viewRange(),value))

    def adjust_display(self):
        b,ok=QInputDialog.getDouble(self,"Brightness","Brightness (-1 to 1)",self.plot._brightness,-1,1,2)
        if not ok:return
        c,ok=QInputDialog.getDouble(self,"Contrast","Contrast (0.1 to 10)",self.plot._contrast,.1,10,2)
        if ok:self.plot.set_display_adjustment(b,c)

    def configure_gpr_display(self):
        from .qt_gpr import display_settings
        if self.plot.profile is None or str(self.plot.profile.modality) not in ("GPR", "Airborne radar"):
            return
        settings = display_settings(self,self.plot.radar_display)
        if settings is not None:
            self.plot.set_radar_display(settings)

    def configure_airborne_3d_timing(self):
        from echodzpro.scene3d.airborne_delay_ui import AirborneDelayDialog
        active=self.session.active
        if active is None or str(active.profile.modality)!="Airborne radar":
            return
        profile=active.profile
        has_headers=bool(profile.trace_headers and len(profile.trace_headers)==profile.shape[1]*154
                         and profile.source.stream.startswith('air:reflex:'))
        dialog=AirborneDelayDialog(self,has_reflex_headers=has_headers)
        current=self._airborne_3d_timing.get(profile.source)
        if current is not None and current.mode=='add_header_delay' and has_headers:
            dialog.add_delay.setChecked(True)
            dialog.provenance.setText(current.provenance)
        if dialog.exec()==QDialog.DialogCode.Accepted:
            self._airborne_3d_timing[profile.source]=dialog.selection
            self.statusBar().showMessage('Airborne 3D timing saved for this session; reopen the 3D viewer to apply.',8000)

    def load_airborne_surface(self):
        active=self.session.active
        project=self.session.project
        if active is None or project is None or self.session.demo or str(active.profile.modality)!="Airborne radar":return
        path,_=QFileDialog.getOpenFileName(self,"Load airborne surface CSV","","CSV files (*.csv)")
        if not path:return
        from .qt_airborne_surface import SurfaceImportDialog
        dialog=SurfaceImportDialog(path,active.profile,self)
        try:
            reference,digest=dialog.execute()
            current=self.session.active
            if (self.session.project is not project or current is None or current.id!=active.id
                    or current.profile is not active.profile or self.session.demo):
                self.statusBar().showMessage("Surface import discarded: session changed.")
                return
            previous=next(entry for entry in project.entries if entry.id==active.id)
            old_dirty=self._dirty
            action=self.actions["show_surface_relative"]
            old_checked=action.isChecked()
            old_enabled=action.isEnabled()
            old_reference=previous.surface_reference if self.plot.airborne_surface_active else None
            old_view=tuple(tuple(axis) for axis in self.plot.getViewBox().viewRange())
            old_applied=self._surface_applied
            try:
                project.set_surface_reference(active.id,reference,csv_sha256=digest)
                action.setChecked(True)
                self._surface_importing=True
                try:self.refresh()
                finally:self._surface_importing=False
            except Exception:
                project.set_surface_reference(active.id,previous.surface_reference,
                                              csv_sha256=previous.surface_csv_sha256)
                self._dirty=old_dirty
                with QSignalBlocker(action):
                    action.setChecked(old_checked)
                    action.setEnabled(old_enabled)
                try:
                    self.plot.set_airborne_surface_reference(old_reference)
                    self.plot._set_range(old_view)
                    self._refresh_actions()
                    self._sync_annotation_view()
                finally:
                    self._surface_applied=old_applied
                raise
            self._dirty=True
            self.statusBar().showMessage("Surface CSV loaded (instrument ns; no ReflexW delays applied).")
        except Cancelled:self.statusBar().showMessage("Surface import cancelled; no changes.")
        except Exception as exc:QMessageBox.warning(self,"Surface import failed",str(exc))
        finally:dialog.deleteLater()

    def _toggle_surface_relative(self,checked):
        try:
            self._sync_surface_reference()
            self._refresh_actions()
            self._sync_annotation_view()
            self.plot.picking_tool.refresh(self.session.active.catalog if self.session.active else None)
        except Exception as exc:
            with QSignalBlocker(self.actions["show_surface_relative"]):
                self.actions["show_surface_relative"].setChecked(not checked)
            QMessageBox.warning(self,"Surface display",str(exc))

    def _sync_surface_reference(self):
        active=self.session.active
        project=self.session.project
        reference=None
        if (active is not None and project is not None and str(active.profile.modality)=="Airborne radar"
                and self.actions["show_surface_relative"].isChecked()):
            reference=project.surface_reference(active.id)
        state=(active.profile if active else None,reference)
        if self._surface_applied != state or bool(reference) != self.plot.airborne_surface_active:
            self.plot.set_airborne_surface_reference(reference)
            self._surface_applied=state

    def _sync_annotation_view(self):
        tool=self.plot.annotation_tool
        if self.plot.airborne_surface_active:
            tool.clear()
            for item in tool.items:item.hide()
        else:
            tool.refresh()

    def configure_air_reference(self):
        active=self.session.active
        if active is None or str(active.profile.modality)!="Airborne radar":
            return
        from .qt_air_reference import configure
        project=self.session.project
        accepted,reference=configure(self,project.air_reference(active.id))
        if accepted and reference != project.air_reference(active.id):
            project.set_air_reference(active.id,reference)
            self._dirty=True

    def attach_air_navigation(self):
        active = self.session.active
        project = self.session.project
        if (active is None or self.session.demo or str(active.profile.modality) != "Airborne radar"
                or active.profile.coordinates is not None):
            return
        profile = active.profile
        answer = QMessageBox.question(self, "Airborne navigation",
            f"{active.path.name}\nAttach a verified CSV corresponding to this recording, "
            "with one row per trace (E, N, elevation, one-based trace number)?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes:
            return
        path, _ = QFileDialog.getOpenFileName(self, "Trace-matched navigation CSV",
                                               str(active.path.parent), "CSV (*.csv *.CSV)")
        if not path:
            return
        from .qt_air_navigation import NavigationDialog
        dialog = NavigationDialog(profile, path, self)
        try:
            pending, token = dialog.execute()
            current = self.session.active
            if (self.session.project is not project or current is None or current.id != active.id
                    or current.profile is not profile):
                self.statusBar().showMessage("Session changed; navigation was not attached.")
                return
            project.commit_airborne_navigation(active.id, pending, token=token)
            self._dirty = True
            self.refresh()
            from .coordinate_settings import select_reference
            select_reference(self, self.session.active, project, True)
            self.refresh()
        except Cancelled:
            self.statusBar().showMessage("Navigation attachment cancelled; no changes.")
        except Exception as exc:
            QMessageBox.warning(self, "Airborne navigation failed", str(exc))
        finally:
            dialog.deleteLater()

    def configure_seismic_display(self):
        from dataclasses import replace
        from .seismic_display import time_factor
        active=self.session.active
        if active is None or str(active.profile.modality)!="Seismics":return
        cfg=self.plot.seismic_display
        d=QDialog(self);d.setWindowTitle("Seismic display settings")
        from PySide6.QtWidgets import QFormLayout,QDoubleSpinBox,QDialogButtonBox
        form=QFormLayout(d)
        def spin(value,lo,hi):
            from .qt_filter_form import CompactNumber
            w=CompactNumber(d);w.setRange(lo,hi);w.setDecimals(2);w.setValue(value);return w
        water=spin(cfg.water_velocity,1,20000);sed=spin(cfg.sediment_velocity,1,20000)
        clip=spin(cfg.percentile,50,100)
        horizon=QComboBox(d);horizon.addItem("None — constant velocity",None)
        if active.catalog:
            for h in active.catalog.horizons:horizon.addItem(f"{h.label} | {h.name}",h.id)
        horizon.setCurrentIndex(max(0,horizon.findData(cfg.bottom_id)))
        symmetric=QCheckBox("Keep zero at palette midpoint");symmetric.setChecked(cfg.symmetric)
        polarity=QCheckBox("Reverse displayed amplitude polarity");polarity.setChecked(cfg.reverse_polarity)
        for label,w in (("Water / constant velocity (m/s)",water),("Sediment velocity (m/s)",sed),("Bottom horizon",horizon),("Amplitude percentile",clip)):
            form.addRow(label,w)
        for w in (symmetric,polarity):form.addRow(w)
        form.addRow(QLabel("Depth scale: middle visible trace. Cursor: local trace.\nMissing bottom picks have no depth estimate. TWT is unchanged."))
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel,d)
        buttons.accepted.connect(d.accept);buttons.rejected.connect(d.reject);form.addRow(buttons)
        if d.exec()==QDialog.DialogCode.Accepted:
            self.plot.set_seismic_display(replace(cfg,water_velocity=water.value(),sediment_velocity=sed.value(),bottom_id=horizon.currentData(),percentile=clip.value(),symmetric=symmetric.isChecked(),reverse_polarity=polarity.isChecked()))
        d.deleteLater()

    def rsd_datum_settings(self):
        project=self.session.project
        if project is None or not project.has_rsd:
            return
        from echodzpro.rsd_crs import crs_options
        options=crs_options(project.rsd_crs)
        labels=[name for name,_ in options]
        initial=next(i for i,(_,code) in enumerate(options) if code==project.rsd_crs)
        value,ok=QInputDialog.getItem(self,"Settings — RSD datum",
            "Horizontal source CRS (degrees). WGS84 is the default interpretation:",
            labels+["Other geographic CRS (advanced)..."],initial,False)
        if not ok:return
        if value=="Other geographic CRS (advanced)...":
            from .coordinate_settings import choose_named_crs
            code,ok=choose_named_crs(self,"Geographic coordinate system",
                "Select the geographic coordinate system by name:", kind="geographic", current=project.rsd_crs)
            if not ok:return
        else:code=dict(options)[value]
        try:
            previous=(project.rsd_crs,project.rsd_crs_origin)
            if project.set_rsd_crs(code):
                following=(project.rsd_crs,project.rsd_crs_origin)
                self.history.record("Change RSD datum",lambda:project.restore_rsd_crs(*previous),lambda:project.restore_rsd_crs(*following))
                self._dirty=True
                self.plot.measurement.clear()
                self.refresh()
        except ValueError as exc:
            QMessageBox.warning(self,"Invalid CRS",str(exc))

    def _background(self,checked):
        self.plot.setBackground("k" if checked else "w")

    def _confirm_discard(self):
        return not self._dirty or QMessageBox.question(self,"Discard session?",
            "This session has unsaved recordings, interpretations, processing or settings changes. Discard them?",
            QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel)==QMessageBox.StandardButton.Discard

    def attach_project(self,project,*,metadata=(),demo=False):
        if self._scene3d_process is not None:self._scene3d_process.stop()
        self.actions["show_surface_relative"].setChecked(False)
        self.session.attach(project,metadata=metadata,demo=demo)
        self.plot.annotation_tool.waypoint_order.clear()
        self.recovery.reset()
        self.history.clear()
        self._checkpoints.clear()
        self._unavailable_channels=()
        self._viewports.clear()
        self._pair_cache.clear()
        self.plot.set_profile(None)
        self.plot.clear_display_memory()
        self._rendered=None
        self._dirty=False
        self.refresh()

    def open_demo(self):
        if self._confirm_discard():
            p,m=demo_project()
            self.attach_project(p,metadata=m,demo=True)

    def clear_session(self):
        if self._confirm_discard():
            if self._scene3d_process is not None:self._scene3d_process.stop()
            self.session.clear()
            self.plot.annotation_tool.waypoint_order.clear()
            self.history.clear()
            self._checkpoints.clear()
            self._unavailable_channels=()
            self._viewports.clear()
            self._pair_cache.clear()
            self._dirty=False
            self.refresh()
            self.plot.clear_display_memory()

    def closeEvent(self,event):
        # A modal job can still be interrupted by a programmatic window close.
        # Keep the session alive until its caller has handled the result.
        from PySide6.QtCore import QThread
        pending = [thread.parent() for thread in self.findChildren(QThread)
                   if getattr(thread.parent(), "worker", None) is thread
                   and (thread.isRunning() or thread.parent().isVisible())]
        if pending:
            event.ignore()
            for dialog in pending:
                if dialog.worker.isRunning():
                    dialog.reject()
            return
        if getattr(self, '_waiting_viewport_close', False) or self._confirm_discard():
            if not self.plot.shutdown_viewport_worker():
                self._waiting_viewport_close=True
                self.setEnabled(False)
                event.ignore()
                QTimer.singleShot(100, self.close)
                return
            self._waiting_viewport_close=False
            if self._scene3d_process is not None:self._scene3d_process.stop()
            self.recovery.timer.stop()
            self.plot.stop()
            self.track_plot.stop_tiles()
            self.session.clear()
            self.history.clear()
            self._unavailable_channels=()
            self._viewports.clear()
            self._pair_cache.clear()
            self._dirty=False
            self.refresh()
            event.accept()
        else:
            event.ignore()

    def _set_individual_sidevu(self,checked):
        self._individual_sidevu=bool(checked)
        self.refresh()

    def _pair_entries(self,entry,*,include_hidden=False):
        if entry is None or (self._individual_sidevu and not include_hidden) or not side_of(entry.profile):return None
        same=[e for e in self.session.entries if e.profile.source.sha256==entry.profile.source.sha256]
        ports=[e for e in same if side_of(e.profile)=="Port"]
        stars=[e for e in same if side_of(e.profile)=="Starboard"]
        # Avoid pairing different frequencies or ambiguous multiple beams.
        if len(ports)!=1 or len(stars)!=1:return None
        a,b=ports[0],stars[0]
        from .viewer import geometry
        if any(geometry(e.profile).x.label!="Slant range (m)" for e in (a,b)):return None
        info=self.session._metadata
        def freq(e):
            x=info.get(e.profile.source)
            return None if x is None else (x.frequency_khz,x.frequency_band_khz)
        fa,fb=freq(a),freq(b)
        if fa is not None and fb is not None and fa!=fb:return None
        return a,b

    def _get_pair(self,entries):
        if entries is None:return None
        a,b=entries
        key=(a.profile,b.profile)
        if key not in self._pair_cache:self._pair_cache[key]=PairView.create(*key)
        return self._pair_cache[key]

    def open_sidevu_overview(self):
        from .sidevu import side_of
        from .qt_sidevu import SideVuOverview
        pairs=[(a,b) for a in self.session.entries for b in self.session.entries
               if side_of(a.profile)=="Port" and side_of(b.profile)=="Starboard"
               and a.profile.source.sha256==b.profile.source.sha256]
        if not pairs:
            self.statusBar().showMessage("No Port/Starboard pair in the same RSD acquisition.",10000)
            return
        if len(pairs)>1:
            labels=[f"{self.session.label(a)} + {self.session.label(b)} ({a.id}/{b.id})" for a,b in pairs]
            label,ok=QInputDialog.getItem(self,"Select SideVu channels","Pair:",labels,0,False)
            if not ok:return
            a,b=pairs[labels.index(label)]
        else:a,b=pairs[0]
        try:
            dlg=SideVuOverview(a.profile,b.profile,self,palette_name=self.plot._palette,inverse=self.plot._palette_inverse)
            try:dlg.exec()
            finally:dlg.deleteLater()
        except Exception as exc:
            QMessageBox.warning(self,"SideVu overview unavailable",str(exc))

    def open_rsd(self):
        append=bool(self.session.entries) and not self.session.demo
        title="Add Files (one or more recordings)" if append else "Open File (one or more recordings)"
        paths,_=QFileDialog.getOpenFileNames(self,title,"","Supported recordings (*.rsd *.RSD *.txt *.TXT *.dat *.DAT *.par *.PAR *.??t *.??T *.??r *.??R *.sgy *.SGY *.segy *.SEGY *.seg *.SEG *.bin *.BIN);;Garmin RSD (*.rsd *.RSD);;Ground radar (*.txt *.TXT);;Airborne radar (*.ad1.bin *.ad2.bin);;Seismic recordings (*.txt *.TXT *.dat *.DAT *.par *.PAR *.??t *.??T *.??r *.??R *.sgy *.SGY *.segy *.SEGY *.seg *.SEG *.bin *.BIN);;All files (*)")
        if paths:self._open_dropped_or_selected(paths)

    @staticmethod
    def _local_drop_paths(mime):
        if not mime.hasUrls():return []
        paths=[]
        for url in mime.urls():
            if not url.isLocalFile() or url.host():continue
            candidate=Path(url.toLocalFile())
            if candidate.is_file():paths.append(str(candidate))
        return list(dict.fromkeys(paths))

    def _open_dropped_or_selected(self, paths):
        paths=list(paths)
        if not paths:return
        projects=[p for p in paths if Path(p).suffix.lower()==".echo"]
        if projects:
            if len(paths)!=1:
                self.statusBar().showMessage("Drop one EchoDZPRO project separately from recordings.",10000)
            elif self._confirm_discard():
                self._import_transaction(projects[0],"reopen")
            return
        append=bool(self.session.entries) and not self.session.demo
        if append:self._import_transaction(paths,"append")
        elif self._confirm_discard():
            self._import_transaction(paths[0],"import") if len(paths)==1 else self._import_transaction(paths,"many")

    def _handle_drop_event(self,event):
        paths=self._local_drop_paths(event.mimeData())
        if not paths:
            event.ignore();return
        event.acceptProposedAction()
        if event.type()==QEvent.Type.Drop:
            self._open_dropped_or_selected(paths)

    def dragEnterEvent(self,event):self._handle_drop_event(event)
    def dragMoveEvent(self,event):self._handle_drop_event(event)
    def dropEvent(self,event):self._handle_drop_event(event)

    def eventFilter(self,watched,event):
        if event.type() in (QEvent.Type.DragEnter,QEvent.Type.DragMove,QEvent.Type.Drop):
            self._handle_drop_event(event);return True
        return super().eventFilter(watched,event)

    def open_multi_rsd(self):
        self.open_rsd()

    def recover_project(self):
        path,_=QFileDialog.getOpenFileName(self,"Recover project",str(self.recovery.directory),
                                            "Recovery copies (*.echo)")
        if path and self._confirm_discard():
            self._import_transaction(path,"reopen", recovery=True)

    def open_rsd_project(self):
        path,_=QFileDialog.getOpenFileName(self,"Load project","","EchoDZPRO project (*.echo)")
        if path and self._confirm_discard():self._import_transaction(path,"reopen")

    def save_rsd_project(self):
        if not self.session.entries or self.session.demo:return
        suggested=f"{self.session.active.path.stem}_project.echo"
        path,_=QFileDialog.getSaveFileName(self,"Save project",suggested,"EchoDZPRO project (*.echo)")
        if not path:return
        if Path(path).suffix.lower()!=".echo":path+=".echo"
        scene=self._scene3d_process
        if scene is not None and not scene.ready and (scene.job is not None or scene.process is not None):
            QMessageBox.warning(self,'Project save failed','The 3D viewer is still starting or closing. Wait for it to finish before saving the project.');return
        project=self.session.project
        old_scene=tuple(getattr(project,name,None) for name in ('_scene3d_state','_scene3d_base','_scene3d_staging_root'))
        saved=False
        if scene is not None and scene.ready and scene._archive_path is None:
            try:state=scene.capture_project_scene(path)
            except Cancelled:
                for name,value in zip(('_scene3d_state','_scene3d_base','_scene3d_staging_root'),old_scene):setattr(project,name,value)
                scene.release_project_scene_staging();self.statusBar().showMessage('Save cancelled.',10000);return
            except (ValueError,TypeError,RuntimeError,MemoryError,OSError) as exc:
                for name,value in zip(('_scene3d_state','_scene3d_base','_scene3d_staging_root'),old_scene):setattr(project,name,value)
                scene.release_project_scene_staging()
                QMessageBox.warning(self,'Project save failed','The 3D scene could not be captured: '+str(exc));return
            missing=state.get('unsupported',[])
            if missing:
                answer=QMessageBox.question(self,'3D scene is not fully saved',
                    'The following 3D elements cannot yet be restored from a project:\n\n'+'\n'.join(missing)+
                    '\n\nSave the project with these limitations?',
                    QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)
                if answer!=QMessageBox.StandardButton.Yes:
                    for name,value in zip(('_scene3d_state','_scene3d_base','_scene3d_staging_root'),old_scene):setattr(project,name,value)
                    scene.release_project_scene_staging();return
            project._scene3d_state=state
        dlg=ImportDialog(path,self,operation="save",project=self.session.project)
        try:
            dlg.execute()
            saved=True
            self._dirty=False
            self.statusBar().showMessage("Project saved.",10000)
        except Cancelled:
            self.statusBar().showMessage("Save cancelled.",10000)
        except Exception as exc:
            QMessageBox.warning(self,"Project save failed",str(exc))
        finally:
            if not saved:
                for name,value in zip(('_scene3d_state','_scene3d_base','_scene3d_staging_root'),old_scene):setattr(project,name,value)
            if scene is not None:scene.release_project_scene_staging()
            dlg.deleteLater()

    def merge_profiles(self):
        from .qt_merge import MergeDialog,AcquisitionMergeDialog
        if self.session.project is None or self.session.demo:return
        active=self.session.active
        if active is None:return
        dlg=MergeDialog(self) if str(active.profile.modality)=='Seismics' else AcquisitionMergeDialog(self)
        try:
            if dlg.exec() and dlg.destination:
                self.history.record("Merge saved: "+dlg.destination.name)
                self.refresh()
                if QMessageBox.question(self,"Merge profiles","Merged recording saved. Import as a new profile? Original profiles remain loaded.",QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)==QMessageBox.StandardButton.Yes:
                    self._import_transaction([str(dlg.destination)],"append",focus_imported=True)
        finally:dlg.deleteLater()

    def cut_interval(self):
        from echodzpro.projects.cut import apply_cut,install
        from .qt_cut import CutDialog,RSDCutDialog,RadarCutDialog
        e=self.session.active
        if e is None or self.session.demo:return
        if e.profile.source.stream.startswith('rsd:'):
            dlg=RSDCutDialog(self,e)
            try:dlg.exec()
            finally:dlg.deleteLater()
            return
        if str(e.profile.modality) in ('GPR','Airborne radar'):
            dlg=RadarCutDialog(self,e)
            try:dlg.exec()
            finally:dlg.deleteLater()
            return
        if str(e.profile.modality)!="Seismics":return
        dlg=CutDialog(self,e)
        try:
            if not dlg.exec() or dlg.result_options is None:return
            first,last,filtered=dlg.result_options
        finally:
            dlg.deleteLater()
        project=self.session.project
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            import os
            before,after=apply_cut(project,e.id,first-1,last,filtered=filtered,
                                   cache_directory=os.environ.get("ECHODZPRO_CACHE_DIRECTORY") or None,
                                   budget=int(os.environ.get("ECHODZPRO_MEMORY_MIB","1024"))*1024**2)
            self.history.record(f"Cut {e.path.name}: {first}–{last}",lambda:install(project,before,after),lambda:install(project,after,before))
            self._dirty=True
            self.refresh()
        except (ValueError,RuntimeError,MemoryError) as exc:
            QMessageBox.warning(self,"Cut failed",str(exc))
        finally:
            QApplication.restoreOverrideCursor()

    def open_large_map(self):
        if not self.track_plot._tracks:return
        dlg=getattr(self,"_large_map",None)
        if dlg is None:
            dlg=LargeMap(self)
            self._large_map=dlg
            def closed(_):
                self._large_map=None
                dlg.deleteLater()
            dlg.finished.connect(closed)
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()

    def open_scene3d(self, with_sidevu=False,with_recorded_bottom=False):
        try:
            if self._scene3d_process is None:
                from echodzpro.scene3d.launch import SceneProcess
                self._scene3d_process=SceneProcess(self)
            if with_recorded_bottom:self._scene3d_process.open(with_recorded_bottom=True)
            else:self._scene3d_process.open(with_sidevu=with_sidevu)
        except (ValueError, TypeError, RuntimeError, MemoryError) as exc:
            self.statusBar().showMessage("3D viewer: " + str(exc),15000)

    def open_scene3d_archive(self):
        path,_=QFileDialog.getOpenFileName(self,'Open 3D scene snapshot','','Scene archive (*.zip)')
        if not path:return
        try:
            if self._scene3d_process is None:
                from echodzpro.scene3d.launch import SceneProcess
                self._scene3d_process=SceneProcess(self)
            self._scene3d_process.open_archive(path)
        except (ValueError,TypeError,RuntimeError,MemoryError) as exc:
            self.statusBar().showMessage('3D viewer: '+str(exc),15000)

    def _import_transaction(self,path,operation, *, recovery=False, focus_imported=False):
        options={}
        if operation!="reopen":
            from echodzpro.readers.seismic_extended import canonical, reflex_header, reflex_info, segy_info, sibling
            import re
            try:
                paths=[]
                for item in ((path,) if operation=="import" else path):
                    try:
                        source=canonical(item)
                    except Exception:
                        if operation=="import": raise
                        source=Path(item).resolve()
                    if source not in paths: paths.append(source)
                path=str(paths[0]) if operation=="import" else [str(x) for x in paths]
                for source in paths:
                    try:
                        ext=source.suffix.lower()
                        from echodzpro.readers.airborne import channel,campaign
                        if channel(source):
                            settings = dict(samples=8192,dt_ns=2.5)
                            if not campaign(source) or self.actions["advanced_import"].isChecked():
                                from .qt_filter_form import parameters
                                values=parameters(self,"Airborne radar "+channel(source).upper(),[
                                    ("Samples per trace",8192,2,1000000,int),
                                    ("Sample interval (ns)",2.5,.000001,1e9)],
                                    source.name+" — Float32 little-endian. Confirm geometry.")
                                if values is None:return
                                settings=dict(samples=values[0],dt_ns=values[1])
                            if self.actions["advanced_import"].isChecked():
                                answer=QMessageBox.question(self,"Airborne navigation",
                                    f"{source.name}\nAttach a verified trace-matched CSV with E, N, elevation and one-based trace number?",
                                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No | QMessageBox.StandardButton.Cancel)
                                if answer==QMessageBox.StandardButton.Cancel:return
                                if answer==QMessageBox.StandardButton.Yes:
                                    csv_path,_=QFileDialog.getOpenFileName(self,"Trace-matched navigation CSV",
                                        str(source.parent),"CSV (*.csv *.CSV)")
                                    if not csv_path:return
                                    settings["navigation_path"]=csv_path
                            options[str(source)]=settings
                            continue
                        if ext == ".txt":
                            from echodzpro.readers.formats import gpr_txt
                            from echodzpro.readers.io import ByteSource
                            src = ByteSource(source)
                            if gpr_txt(src,src.read(0,min(3600,src.size))):
                                from .qt_gpr import acquisition_settings
                                from echodzpro.readers.gpr_txt import known_acquisition
                                settings = acquisition_settings(self,source,known=known_acquisition(src))
                                if settings is None:return
                                options[str(source)] = settings
                            continue
                        if ext not in (".dat",".bin",".sgy",".segy",".seg") and not re.fullmatch(r"\.\d{2}t",ext):continue
                        opt={}
                        reflex=ext==".dat" and reflex_header(source) is not None or bool(re.fullmatch(r"\.\d{2}t",ext))
                        if reflex:
                            from echodzpro.readers.radar_reflex import is_radar, radar_info
                            if is_radar(source):
                                radar_info(source)
                                continue
                        if reflex:reflex_info(source)
                        elif ext in (".sgy",".segy",".seg"):
                            from echodzpro.radar_segy import is_radar_segy
                            from echodzpro.readers.io import ByteSource
                            if is_radar_segy(ByteSource(source)):
                                continue
                            segy_info(source)
                            from echodzpro.projects.merge import archive_path
                            from echodzpro.projects.equidistance_export import provenance_path
                            from echodzpro.projects.vertical_crop_export import provenance_path as vertical_crop_provenance_path
                            if archive_path(source).is_file() or provenance_path(source).is_file() or vertical_crop_provenance_path(source).is_file():
                                options[str(source)]={}
                                continue
                        elif not self.actions["advanced_import"].isChecked():
                            from .coordinate_settings import raw_settings
                            opt = raw_settings(self,source,sibling(source,".csv"))
                            if opt is None:return
                            options[str(source)] = opt
                            continue
                        else:
                            rate,ok=QInputDialog.getDouble(self,"Seismic sampling",f"{source.name}: confirm sampling frequency (Hz)",8000.,.001,1e9,6)
                            if not ok:return
                            opt["sample_rate_hz"]=rate
                            if ext==".bin":
                                ns,ok=QInputDialog.getInt(self,"Headerless BIN",f"{source.name}: confirm samples per trace (Float32 little-endian, trace-major)",7920,2,10000000)
                                if not ok:return
                                opt["samples_per_trace"]=ns
                        if not self.actions["advanced_import"].isChecked():
                            options[str(source)] = dict(csv_path="")
                            continue
                        csv_path=sibling(source,".csv")
                        if csv_path is None:
                            answer=QMessageBox.question(self,"GPS metadata",f"{source.name}: attach a trace-matched GPS CSV? If not, embedded coordinates are retained when available.",QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No|QMessageBox.StandardButton.Cancel)
                            if answer==QMessageBox.StandardButton.Cancel:return
                            if answer==QMessageBox.StandardButton.Yes:
                                csv_path,_=QFileDialog.getOpenFileName(self,"Trace-matched GPS CSV",str(source.parent),"CSV (*.csv *.CSV)")
                                if not csv_path:return
                        latlon = csv_path and str(csv_path).lower().endswith("_latlon.csv")
                        if reflex and latlon:
                            choices = ["Open without this CSV",
                                       "First CSV row matches first trace",
                                       "First CSV row matches last trace (reverse GPS only)"]
                            choice, ok = QInputDialog.getItem(
                                self, "Check trace direction",
                                f"{source.name}\n{Path(csv_path).name}\n"
                                "Choose a GPS match only if verified. Trace order stays unchanged.",
                                choices, 0, False)
                            if not ok:return
                            opt["csv_path"] = "" if choice == choices[0] else str(csv_path)
                            opt["reverse_csv"] = choice == choices[2]
                        elif ext == ".dat" and latlon:
                            answer = QMessageBox.question(
                                self, "Check trace direction",
                                f"{source.name}\nSome DAT exports reverse the BIN trace order. "
                                "Row numbers alone cannot verify GPS direction. "
                                "Does the first CSV row correspond to the first DAT trace? "
                                "Choose No to open without this CSV.",
                                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No |
                                QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Cancel)
                            if answer == QMessageBox.StandardButton.Cancel:return
                            if answer == QMessageBox.StandardButton.No:
                                # An empty path also suppresses fallback to a different sibling CSV.
                                opt["csv_path"] = ""
                            else:opt["csv_path"] = str(csv_path)
                        else:
                            opt["csv_path"]=str(csv_path) if csv_path else None
                        if ext == ".bin" and csv_path:
                            from .coordinate_settings import choose_named_crs
                            crs, ok = choose_named_crs(self, "BIN coordinates",
                                "Select the coordinate system by name, or leave unassigned for automatic geographic CSV detection.")
                            if not ok:return
                            opt["crs"] = crs
                        if (reflex or ext in (".sgy",".segy",".seg")) and not csv_path:
                            from .coordinate_settings import choose_named_crs
                            crs,ok=choose_named_crs(self,"Embedded coordinates",f"{source.name}: select the coordinate system by name or retain native coordinates unassigned.")
                            if not ok:return
                            opt["crs"]=crs
                        options[str(source)]=opt
                    except Exception:
                        if operation=="import": raise
                        # The worker will report this file and keep the others.
                        continue
            except Exception as exc:
                QMessageBox.warning(self,"Recording import failed",str(exc))
                return
        kwargs={"dat_options":options} if options else {}
        from echodzpro.projects.storage import MissingSource
        relocations = {}
        dlg = None
        try:
            while True:
                dlg=ImportDialog(path,self,operation=operation,project=self.session.project if operation=="append" else None,**kwargs)
                if relocations:
                    dlg.worker.relocations = relocations.copy()
                try:
                    result=dlg.execute()
                    break
                except MissingSource as exc:
                    if operation != "reopen" or exc.digest in relocations:
                        raise
                    replacement,_=QFileDialog.getOpenFileName(self,
                        f"Locate {exc.path.name} (SHA-256 {exc.digest[:12]}...)","","All files (*)")
                    if not replacement:
                        return
                    relocations[exc.digest] = replacement
                    dlg.deleteLater()
                    dlg = None
            from .coordinate_settings import resolve_import
            resolve_import(self,result.project,operation)
            info=[]
            for sid,hz in result.frequencies:
                if len(hz)==1: info.append(ChannelInfo(sid,hz[0]/1000))
                elif len(hz)==2: info.append(ChannelInfo(sid,frequency_band_khz=(hz[0]/1000,hz[1]/1000)))
                else: info.append(ChannelInfo(sid))
            if operation=="append":
                old_family = recording_family(self.session.active) if self.session.active else None
                self.session.append(result.project,metadata=info)
                imported = result.project.entries[0]
                if focus_imported or recording_family(imported) != old_family:
                    self.session.select_recording(imported.profile.source.sha256)
                self._dirty=True
                self._unavailable_channels+=result.unavailable
            else:
                if operation != "reopen":
                    entries = result.project.entries
                    digest = entries[0].profile.source.sha256
                    order = {"Traditional": 0, "ClearVu": 1, "SideVu": 2}
                    first = min((e for e in entries if e.profile.source.sha256 == digest),
                                key=lambda e: order.get(str(e.profile.modality), 3))
                    result.project.select(first.id)
                self.attach_project(result.project,metadata=info)
                scene_state=getattr(result.project,'_scene3d_state',None)
                if operation=='reopen' and scene_state and scene_state.get('unsupported'):
                    QMessageBox.warning(self,'Saved 3D scene limitations',
                        'Some 3D elements were not saved and cannot be restored:\n\n'+'\n'.join(scene_state['unsupported']))
                if relocations or recovery:
                    self._dirty = True
                self._unavailable_channels=result.unavailable
            if operation!="reopen":
                count=len({e.profile.source.sha256 for e in result.project.entries})
                self.history.record(f"{'Add' if operation=='append' else 'Open'} {count} recording(s)")
                self._dirty=True
            self.refresh()
            failures=getattr(result,"failures",())
            clock_notices=[notice for notice in result.unavailable if "out-of-order UTC timestamp(s)" in notice]
            if failures or clock_notices:
                parts=[]
                if failures:
                    details="\n".join(f"{Path(path).name}: {reason}" for path,reason in failures)
                    parts.append(f"The other recordings were imported successfully.\n\n{details}")
                if clock_notices:parts.append("\n".join(clock_notices))
                QMessageBox.warning(self,"Recording import notices","\n\n".join(parts))
            self.statusBar().showMessage(
                f"Imported: {len(result.project.entries)} channel(s); "
                f"{len(result.unavailable)} import notice(s). See Recording inspection.",20000)
        except Cancelled:
            self.statusBar().showMessage("Import cancelled; previous session preserved.",10000)
        except Exception as exc:
            QMessageBox.warning(self,"Recording import failed",str(exc))
        finally:
            if dlg is not None:
                dlg.deleteLater()

    def inspect_files(self):
        paths,_=QFileDialog.getOpenFileNames(self,"Inspect recordings","",
            "Recordings (*.rsd *.RSD *.txt *.dat *.sgy *.segy *.seg *.ad1.bin *.ad2.bin);;All files (*)")
        if paths:
            try:
                self.session.inspect(paths)
                self.refresh()
                self.dock_inspection.show()
            except Exception as exc:
                self.statusBar().showMessage(str(exc),10000)

    def _profile_changed(self,item,previous):
        if item is not None:
            self.session.select(item.data(Qt.ItemDataRole.UserRole))
            self.refresh()

    def _horizon_changed(self,item,previous):
        if item is not None:
            self.session.select_horizon(item.data(Qt.ItemDataRole.UserRole))
            with QSignalBlocker(self.horizon_selector):
                self.horizon_selector.setCurrentIndex(self.horizons.currentRow())
            self._fit_horizon_selector()
            self._refresh_actions()

    def _command(self,key,**changes):
        try:
            before=self.session.active.catalog
            if key == "add" and "color" not in changes:
                from .palettes import contrasting_horizon_color
                changes["color"] = contrasting_horizon_color(self.plot._palette, before.horizons)
            after=self.session.execute(key,**changes)
            if before is not after:
                # A color change does not invalidate in-progress anchors or
                # the calculated Smart preview. Other catalog edits still do.
                tool=self.plot.picking_tool
                context=tool.context
                if key=="properties" and set(changes)=={"color"} and context is not None and context[2] is before:
                    updated=(context[0],context[1],after)
                    tool.context=updated
                    worker=tool._smart_worker
                    if worker is not None and worker.context==context:
                        worker.context=updated
                self._record_change({"add":"Add horizon","delete":"Delete horizon","properties":"Edit horizon"}.get(key,key),
                    self.session.project.history(),before,after,picking=True)
                self._dirty=True
            self.refresh()
        except (ValueError,KeyError,TypeError,RuntimeError) as exc:
            self.statusBar().showMessage(str(exc),10000)

    def rename(self):
        h=self.session.selected_horizon
        if h:
            name,ok=QInputDialog.getText(self,"Rename horizon","Name:",text=h.name)
            if ok:
                self._command("properties",name=name.strip())

    def change_color(self):
        h=self.session.selected_horizon
        if h:
            color=QColorDialog.getColor(QColor(h.color),self,"Horizon color")
            if color.isValid():
                self._command("properties",color=color.name())

    def toggle_visibility(self):
        h=self.session.selected_horizon
        if h:
            self._command("properties",visible=not h.visible)

    def toggle_lock(self):
        h=self.session.selected_horizon
        if h:
            self._command("properties",locked=not h.locked)

    def _picking_context(self):
        e=self.session.active; h=self.session.selected_horizon
        if not e or not h or h.locked or not h.visible or self.plot.airborne_surface_active:return None
        from .viewer import geometry
        from echodzpro.picking.unified import display_factor
        if display_factor(e.profile,geometry(e.profile)) is None:return None
        return (e.profile.source,h.id,e.catalog)

    def _commit_picks(self,updates,label,expected):
        before=self.session.active.catalog
        after=self.session.apply_picks(updates,label=label,expected=expected)
        if before is not after:
            self._record_change(label,self.session.project.history(),before,after,picking=True)
            self._dirty=True
        self.refresh()
        self.statusBar().showMessage(label+f" | {sum(v is not None for _,v in updates)} valid picks")

    def pick_settings(self):
        from dataclasses import replace
        if self.session.active is not None and str(self.session.active.profile.modality) in ("GPR", "Airborne radar"):
            from .qt_filter_form import parameters
            tool = self.plot.picking_tool
            c = tool.radar_config
            values = parameters(self,"Radar Smart Picking",[
                ("Polarity",{s:s for s in ("Auto","Positive","Negative","Absolute")},c.polarity),
                ("Search radius (samples)",c.radius_samples,1,512,int),
                ("Relative contrast",c.contrast,0.,1.),
                ("Smoothing (traces)",{str(i):i for i in range(3,102,2)},c.smooth_traces)],
                "The search band follows the anchors. Picks use instrument time (ns).")
            if values is not None:
                mode,width,contrast,window=values
                tool.clear()
                tool.radar_config=replace(c,radius_samples=int(width),contrast=contrast,
                                          polarity=mode,smooth_traces=window)
            return
        if self.session.active is not None and str(self.session.active.profile.modality)=="Seismics":
            c=self.plot.picking_tool.seismic_config
            from .qt_filter_form import parameters
            modes={name:name for name in ("Reflector","Auto","Positive","Negative","Absolute")}
            values=parameters(self,"Smart Picking",[
                ("Tracking mode",modes,c.polarity),
                ("Peak search radius (ms)",c.corridor_ms,.001,10000.),
                ("Relative contrast",c.contrast,0.,1.),
                ("Smoothing (traces)",{str(i):i for i in range(3,102,2)},c.smooth_traces)],
                "Reflector follows energy between anchors. The peak search radius applies to the other modes. The preview band is +/-5 ms.")
            if values is not None:
                mode,width,contrast,window=values
                self.plot.picking_tool.clear()
                self.plot.picking_tool.seismic_config=replace(c,corridor_ms=width,contrast=contrast,
                                                              polarity=mode,smooth_traces=window)
            return
        c=self.plot.picking_tool.config
        d,ok=QInputDialog.getDouble(self,"Picking settings","Minimum acoustic depth (m)",c.min_depth_m,0,10000,3)
        if not ok:return
        r,ok=QInputDialog.getDouble(self,"Picking settings","Relative peak threshold",c.relative,.01,1,2)
        if not ok:return
        n,ok=QInputDialog.getInt(self,"Picking settings","Minimum consecutive samples",c.min_run,1,128)
        if not ok:return
        w,ok=QInputDialog.getDouble(self,"Picking settings","Smart search half-width (m)",c.corridor_m,.001,1000,3)
        if not ok:return
        contrast,ok=QInputDialog.getDouble(self,"Picking settings","Smart minimum anchor-relative contrast (0–1)",c.smart_contrast,0,1,2)
        if not ok:return
        wins,ok=QInputDialog.getItem(self,"Picking settings","Smart smoothing window (traces)",[str(i) for i in range(3,102,2)],(c.smooth_traces-3)//2,False)
        if ok:
            self.plot.picking_tool.clear()
            self.plot.picking_tool.config=replace(c,min_depth_m=d,relative=r,min_run=n,corridor_m=w,smart_contrast=contrast,smooth_traces=int(wins))

    def pick_interpolation(self):
        from .qt_picking_interpolation import PickingInterpolationDialog
        tool=self.plot.picking_tool
        old_manual,old_smart=tool.manual_interpolation,tool.smart_interpolation
        dialog=PickingInterpolationDialog(old_manual,old_smart,self)
        try:
            if dialog.exec()!=QDialog.DialogCode.Accepted:return
            manual,smart=dialog.values()
        finally:dialog.deleteLater()
        tool.manual_interpolation,tool.smart_interpolation=manual,smart
        if (tool.mode=='manual' and manual!=old_manual) or (tool.mode=='smart' and smart!=old_smart):
            tool._redraw_anchors()
        self.statusBar().showMessage(f"Picking interpolation: Manual {manual}; Smart {smart}",8000)

    def auto_bottom(self):
        from .qt_picking import BottomDialog
        from echodzpro.picking.rsd import preserve_interpreted_bottom
        context=self._picking_context()
        if context is None or context[1]!=1 or str(self.session.active.profile.modality)=="Seismics":return
        self.plot.picking_tool.clear(); self.plot.measurement.clear()
        e=self.session.active
        dlg=BottomDialog(e.profile,self.plot.picking_tool.config,self)
        try:
            updates=dlg.execute()
            updates=preserve_interpreted_bottom(e.catalog,updates)
            self._commit_picks(updates,"Automatic bottom",context)
        except Cancelled:self.statusBar().showMessage("Bottom detection cancelled; no changes.")
        except Exception as exc:self.statusBar().showMessage(str(exc))
        finally:dlg.deleteLater()

    def load_recorded_picking(self):
        from .qt_picking import RecordedBottomDialog
        from echodzpro.picking.unified import apply_updates
        context = self._picking_context()
        if context is None or context[1] != 1:
            return
        if self.plot.picking_tool.anchors or self.plot.picking_tool.pending is not None:
            self.statusBar().showMessage("Finish or discard the current picking operation first.", 10000)
            return
        dlg=RecordedBottomDialog(self.session.active.catalog,self)
        try:
            updates = dlg.execute()
            if self._picking_context() != context:
                raise ValueError("Picking context changed; automatic picking was not applied.")
            if not updates:
                self.statusBar().showMessage("No additional supported recorded-bottom points are available.", 10000)
                return
            hist=self.session.project.history();before=hist.current
            after=hist.apply("Load recorded bottom",lambda c:apply_updates(c,1,updates).properties(1,name="Automatic picking"))
            self._record_change("Load recorded bottom",hist,before,after,picking=True)
            self._dirty=True;self.refresh()
            self.statusBar().showMessage(f"Loaded {len(updates)} recorded bottom points.",10000)
        except Cancelled:self.statusBar().showMessage("Automatic picking loading cancelled.",10000)
        except (ValueError, TypeError, KeyError) as exc:
            self.statusBar().showMessage(str(exc), 10000)
        finally:dlg.deleteLater()

    def clear_active_picking(self):
        context=self._picking_context()
        if context is None:return
        h=self.session.selected_horizon
        if not h.picks:return
        self.plot.picking_tool.clear()
        try:self._commit_picks(tuple((key,None) for key in h.picks),"Clear picking",context)
        except (ValueError,TypeError,RuntimeError) as exc:self.statusBar().showMessage(str(exc),10000)

    def _refresh_actions(self):
        c=self.session.capabilities
        self.actions["open_rsd"].setText("Add Files..." if self.session.entries and not self.session.demo else "Open File...")
        for key in ("add","delete","reset_view"):
            self.actions[key].setEnabled(getattr(c,key))
        self._refresh_undo()
        for key in ("rename","visibility","lock"):
            self.actions[key].setEnabled(c.properties)
        for key in ("stretch_h","shrink_h","stretch_v","shrink_v"):
            self.actions[key].setEnabled(c.reset_view)
        active=self.session.active
        p=active.profile if active else None
        self.actions["file_info"].setEnabled(p is not None)
        self.actions["trace_wiggle"].setEnabled(p is not None)
        self.actions["scene3d"].setEnabled(True)
        from echodzpro.domain.profile import Modality
        self.actions["scene3d_sidevu"].setEnabled(any(e.profile.modality is Modality.SIDEVU for e in self.session.entries))
        self.actions["scene3d_recorded_bottom"].setEnabled(any(e.profile.modality in (Modality.TRADITIONAL,Modality.CLEARVU) and e.profile.ping_depth is not None for e in self.session.entries))
        rsd = p is not None and str(p.modality) in ("Traditional", "ClearVu", "SideVu")
        self.actions["frequency_spectrum"].setEnabled(p is not None and str(p.modality) in ("Seismics", "GPR", "Airborne radar"))
        for key in ("compare_rsd", "sidevu_overview", "individual_sidevu"):
            self.actions[key].setVisible(rsd)
        from .viewer import geometry
        g=geometry(p) if p is not None else None
        side=bool(g and g.side)
        axis=(g.x if side else g.y) if g else None
        metric=bool(axis and axis.label.startswith(("Acoustic range (","Slant range (","Depth (")) and str(p.modality)!="Seismics")
        self.actions["gpr_display"].setEnabled(p is not None and str(p.modality) in ("GPR", "Airborne radar"))
        self.actions["airborne_3d_timing"].setEnabled(p is not None and str(p.modality)=="Airborne radar")
        self.actions["air_reference"].setEnabled(p is not None and str(p.modality)=="Airborne radar")
        airborne=p is not None and str(p.modality)=="Airborne radar"
        self.actions["load_surface_csv"].setEnabled(airborne and not self.session.demo)
        self.actions["show_surface_relative"].setEnabled(bool(airborne and self.session.project and self.session.project.surface_reference(active.id)))
        self.actions["air_navigation"].setEnabled(p is not None and str(p.modality)=="Airborne radar" and p.coordinates is None and not self.session.demo)
        self.actions["seismic_display"].setEnabled(p is not None and str(p.modality)=="Seismics")
        self.actions["cut"].setEnabled(p is not None and (str(p.modality) in ('Seismics','GPR','Airborne radar') or p.source.stream.startswith('rsd:')) and p.shape[1]>1 and not self.session.demo)
        self.actions["cut_vertical"].setEnabled(p is not None and str(p.modality) in ('Seismics','GPR','Airborne radar') and not self.session.demo)
        if p is None or self.session.demo:
            merge_count=0
        elif p.source.stream.startswith('rsd:'):
            merge_count=len({e.profile.source.sha256 for e in self.session.entries if e.profile.source.stream.startswith('rsd:')})
        else:
            merge_count=sum(e.profile.modality==p.modality for e in self.session.entries)
        self.actions["merge"].setEnabled(p is not None and (str(p.modality) in ('Seismics','GPR','Airborne radar') or p.source.stream.startswith('rsd:')) and merge_count>=2 and not self.session.demo)
        from .seismic_display import time_factor
        seismic=bool(p is not None and str(p.modality)=="Seismics" and time_factor(g) is not None)
        self.actions["multiples"].setEnabled(seismic and active.catalog is not None)
        surface_view=bool(airborne and self.actions["show_surface_relative"].isChecked()
                          and self.session.project and self.session.project.surface_reference(active.id))
        if surface_view:
            for key in ("add", "delete", "rename", "visibility", "lock", "load_picking"):
                self.actions[key].setEnabled(False)
        self.actions["clear_annotations"].setEnabled(p is not None and not surface_view and bool(self.plot.annotation_tool.marks()))
        self.actions["measure_ab"].setEnabled(metric or seismic)
        self.actions["measure_depth"].setEnabled((metric and not side) or seismic)
        self.actions["measure_shadow"].setEnabled(metric and side and p.ping_depth is not None)
        self.actions["measure_clear"].setEnabled(p is not None)
        for key in ("brush","annotation_erase","waypoint"):self.actions[key].setEnabled(p is not None and not surface_view)
        self.actions["capture"].setEnabled(p is not None)
        for key in ("save_picking","load_picking","export_picking"):
            self.actions[key].setEnabled(active is not None and active.catalog is not None and (key != "load_picking" or not surface_view))
        self.actions["export"].setEnabled(p is not None)
        project=self.session.project
        self.actions["settings"].setEnabled(project is not None and project.has_rsd)
        from echodzpro.rsd_crs import effective_rsd_crs
        self.actions["coordinate_reference"].setEnabled(bool(p and p.coordinates is not None
            and not p.coordinates.crs and not p.source.stream.startswith("rsd:")))
        self.plot.measurement.source_crs=self.track_plot.source_reference(p) if p is not None else None
        context=self._picking_context()
        for key in ("pick_manual","pick_gap","pick_smart","pick_settings"):
            self.actions[key].setEnabled(context is not None)
        self.actions['picking_interpolation'].setEnabled(context is not None)
        self.actions["clear_picking"].setEnabled(bool(context is not None and self.session.selected_horizon.picks))
        self.actions["pick_auto"].setEnabled(context is not None and context[1]==1 and metric and not side)
        self.actions["load_automatic_picking"].setVisible(rsd)
        self.actions["load_automatic_picking"].setEnabled(bool(rsd and context is not None and context[1]==1 and metric and not side and p.ping_depth is not None))
        if self.plot.picking_tool.context is not None and self.plot.picking_tool.context!=context:
            self.plot.picking_tool.clear()
        horizon = self.session.selected_horizon
        self.horizon_color_button.setEnabled(horizon is not None and c.properties and not surface_view)
        self.horizon_color_button.setIcon(horizon_icon(horizon.color) if horizon else tool_icon("color"))
        self.horizons.setEnabled(c.picking and not surface_view)
        self.picking_group.setEnabled(c.picking and not surface_view)

    def refresh(self):
        active=self.session.active
        h=self.session.selected_horizon
        real=bool(self.session.entries) and not self.session.demo
        with QSignalBlocker(self.file_selector):
            self.file_selector.clear()
            if real:
                family=recording_family(active)
                allowed={e.profile.source.sha256 for e in self.session.entries if recording_family(e)==family}
                recordings=tuple((digest,path) for digest,path in self.session.recordings if digest in allowed)
                for digest,path in recordings:
                    label=path.name
                    if sum(other.name==path.name for _,other in recordings)>1:
                        label+=f" [{digest[:8]}]"
                    self.file_selector.addItem(label,digest)
                    self.file_selector.setItemData(self.file_selector.count()-1,str(path),Qt.ItemDataRole.ToolTipRole)
                self.file_selector.addItem("Add / Remove files...",None)
                self.file_selector.setCurrentIndex(self.file_selector.findData(active.profile.source.sha256))
            if real:
                metrics=self.file_selector.fontMetrics()
                width=max(metrics.horizontalAdvance(self.file_selector.itemText(i))
                          for i in range(self.file_selector.count()))+42
                self.file_selector.view().setMinimumWidth(min(width,self.screen().availableGeometry().width()-40))
                self.file_selector.setToolTip(self.file_selector.currentText())
                self.file_selector.updateGeometry()
            self.file_selector.setVisible(real)
        with QSignalBlocker(self.profiles), QSignalBlocker(self.channel_selector):
            self.profiles.clear()
            self.channel_selector.clear()
            channel_options=[]
            representatives={}
            if real:
                for entry in self.session.entries:
                    representatives.setdefault(recording_family(entry), entry.profile.source.sha256)
                representatives[recording_family(active)] = active.profile.source.sha256
            for e in self.session.entries:
                item=QListWidgetItem(f"{e.path.name} | {self.session.label(e)}")
                item.setData(Qt.ItemDataRole.UserRole,e.id)
                self.profiles.addItem(item)
                pair_entries=self._pair_entries(e)
                if (not real or e.profile.source.sha256==representatives[recording_family(e)]) and (pair_entries is None or e.id==pair_entries[0].id):
                    label=self.session.compact_label(e,within_recording=real,include_frequency=False) if pair_entries is None else 'SideVu'
                    selected = active is not None and (e.id==active.id or (pair_entries and active.id in [a.id for a in pair_entries]))
                    channel_options.append((e, label, item.text(), selected))
                if active is not None and e.id==active.id:
                    self.profiles.setCurrentItem(item)
            if real:
                order={"Traditional":0,"ClearVu":1,"SideVu":2}
                channel_options.sort(key=lambda item:order.get(str(item[0].profile.modality),3))
            from .modality_indicator import modality_icon
            for e, label, tooltip, selected in channel_options:
                self.channel_selector.addItem(modality_icon(e.profile.modality),label,e.id)
                self.channel_selector.setItemData(self.channel_selector.count()-1,tooltip,Qt.ItemDataRole.ToolTipRole)
                if selected:
                    self.channel_selector.setCurrentIndex(self.channel_selector.count()-1)
            self.channel_selector.setEnabled(bool(self.session.entries))
            self.channel_selector.setToolTip(str(active.path) if active else "No decoded channels")
            from .modality_indicator import set_modality_indicator
            set_modality_indicator(self.channel_selector,active.profile.modality if active else None)
            frequency=self.session.frequency_label(active) if active else ''
            self.frequency_label.setText(frequency)
            self.frequency_label.setVisible(bool(frequency))
        with QSignalBlocker(self.horizons), QSignalBlocker(self.horizon_selector):
            self.horizons.clear()
            self.horizon_selector.clear()
            if active and active.catalog:
                for horizon in active.catalog.horizons:
                    flags=(" | Hidden" if not horizon.visible else "")+(" | Locked" if horizon.locked else "")+(" | Bottom protected" if horizon.protected else "")
                    item=QListWidgetItem(f"{horizon.label} | {horizon.name}{flags}")
                    item.setData(Qt.ItemDataRole.UserRole,horizon.id)
                    item.setForeground(QColor(horizon.color))
                    self.horizons.addItem(item)
                    caption=(horizon.name if horizon.name == "Automatic picking" or horizon.name.lower().endswith('.epick')
                             else f"{horizon.label} | {horizon.name}")
                    self.horizon_selector.addItem(caption + ("  🔒" if horizon.locked else ""),horizon.id)
                    self.horizon_selector.setItemData(self.horizon_selector.count()-1,item.text(),Qt.ItemDataRole.ToolTipRole)
                    if h is not None and horizon.id==h.id:
                        self.horizons.setCurrentItem(item)
                        self.horizon_selector.setCurrentIndex(self.horizon_selector.count()-1)
        self._fit_horizon_selector()
        self.inspection.clear()
        for message in self._unavailable_channels:
            self.inspection.addItem(message)
        for r in self.session.candidates:
            label=f"{Path(r.path).name} | "
            label+=f"{r.candidate.format} candidate (not decoded)" if r.candidate else f"Error: {r.error}"
            self.inspection.addItem(label)
        self._history_refresh()
        self.processing_panel.refresh(active)
        self._refresh_actions()
        p=active.profile if active else None
        pe=self._pair_entries(active)
        pair=self._get_pair(pe)
        stack=tuple(e.processing for e in pe) if pe else (active.processing if active else None)
        if p is not self._rendered or pair is not self.plot.pair:
            previous=self._rendered
            oldg=self.plot.native_display_geometry
            oldrange=self.plot.instrument_viewport()
            if self.plot.airborne_surface_active and previous is not None:
                from .viewer import geometry
                oldg=geometry(previous)
            if previous is not None and p is not None and any(e.profile is previous for e in self.session.entries):
                self._viewports[(previous.source,self.plot.pair is not None)]=oldrange
            viewport=self._viewports.get((p.source,pair is not None)) if p is not None else None
            if previous is not None and p is not None and oldg is not None and previous.source.sha256==p.source.sha256 and (previous.source!=p.source or str(p.modality)!="Seismics"):
                from .viewer import geometry
                saved_viewport=viewport
                viewport=transfer_acquisition_view(previous,p,oldg,pair.geometry if pair else geometry(p),oldrange,
                    old_pair=self.plot.pair,new_pair=pair,target_saved=viewport)
                previous_ratio=self.plot._ratio_for(oldrange)
                if (saved_viewport is None and oldg.side != (pair.geometry if pair else geometry(p)).side
                        and previous_ratio is not None and abs(previous_ratio/2.-1.) < .05):
                    viewport=None
            if previous is not None and p is not None and previous.source==p.source and str(p.modality)=="Seismics":
                viewport=None
                self._viewports.pop((p.source,False),None)
            self._rendered=p
            prefix="SYNTHETIC DEMO — " if self.session.demo else ""
            label=prefix+active.path.name+" — "+self.session.compact_label(active) if active else ""
            if pair:label=prefix+active.path.name+" — SideVu"
            if real:label=""
            self.plot.set_profile(p,label,viewport,processing=stack,pair=pair)
            self.palette_control.sync()
            self._rendered_stack=stack
        elif active and stack != self._rendered_stack:
            self.plot.set_processing(stack)
            self._rendered_stack=stack
        elif p is None:
            self.notice.setText("No decoded profile. Inspection does not import channels.")
        self.processing_panel.widget.setToolTip("Processing applies to "+self.session.compact_label(active) if active else "")
        if self.multiples.catalog is not (active.catalog if active else None):
            self.multiples.clear()
        if p is not None:
            from echodzpro.distances import cumulative_distance
            source_crs = self.track_plot.source_reference(p)
            if getattr(self.plot,"_distance_source",None) != (p,source_crs):
                self.plot._distance_source = (p,source_crs)
                self.plot.update_track_distance(*cumulative_distance(p,source_crs))
        try:self._sync_surface_reference()
        except Exception as exc:
            if self._surface_importing:raise
            with QSignalBlocker(self.actions["show_surface_relative"]):
                self.actions["show_surface_relative"].setChecked(False)
            self._sync_surface_reference()
            self._refresh_actions()
            self.statusBar().showMessage("Surface display unavailable: "+str(exc))
        self.plot.set_catalog(active.catalog if active else None)
        self.plot.picking_tool.refresh(active.catalog if active else None)
        self._sync_annotation_view()
        self._refresh_track(p)
        self._sync_slider()
        self._align_map()
        sync=getattr(self._scene3d_process,'sync_active',None)
        if callable(sync):sync(active)
        check=getattr(self._scene3d_process,'request_snapshot_check',None)
        if callable(check):check()
        self.statusBar().showMessage("Ready" if active else "No decoded profile")

    def _refresh_measure_buttons(self):
        for key, mode in (("measure_ab", "ab"), ("measure_depth", "depth"), ("measure_shadow", "shadow")):
            self.actions[key].setChecked(self.plot.measurement.mode == mode)

    def clear_annotations(self):
        tool=self.plot.annotation_tool
        key=tool.key()
        marks=tool.marks()
        if not marks:return
        has_brush = any(mark.kind == "brush" for mark in marks)
        has_waypoints = any(mark.kind != "brush" for mark in marks)
        choices = [label for label, present in (("Brush strokes", has_brush),
                                                 ("Waypoints", has_waypoints)) if present]
        if len(choices) == 2:
            choices.append("All annotations")
        if len(choices) == 1:
            choice = choices[0]
            confirmed = QMessageBox.question(
                self, "Clear All", f"Remove all {choice.lower()} from this view?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel) == QMessageBox.StandardButton.Yes
        else:
            choice, confirmed = QInputDialog.getItem(self, "Clear All", "Remove from this view:",
                                                    choices, 0, False)
        if confirmed:
            keep = {"Brush strokes": lambda mark: mark.kind != "brush",
                    "Waypoints": lambda mark: mark.kind == "brush",
                    "All annotations": lambda mark: False}[choice]
            tool.clear()
            self.commit_marks(key, marks, tuple(filter(keep, marks)), "Clear " + choice.lower())

    def commit_marks(self,key,before,after,label):
        if key is None or before==after:return
        project=self.session.project
        if project.marks(*key)!=before:raise ValueError("Annotation context changed.")
        project.set_marks(*key,after)
        tool=self.plot.annotation_tool
        if label == "Add waypoint":
            added=[m for m in after if m.kind != 'brush' and m not in before]
            tool.waypoint_order.extend((project,key,m) for m in added)
            del tool.waypoint_order[:-10000]
        self.history.record(label,lambda:project.set_marks(*key,before),lambda:project.set_marks(*key,after))
        self._dirty=True
        self.refresh()

    def _record_measurement_change(self,label,undo,redo):
        self.history.record(label,undo,redo)
        self._history_refresh()
        self._refresh_undo()

    def new_picking(self):
        self._command("add")
        if self._picking_context() is not None:self.plot.picking_tool.start("manual")

    def export_picking(self):
        from .qt_export import export_picking
        export_picking(self)

    def save_picking(self):
        from echodzpro.picking.files import save_picking
        e=self.session.active
        if e is None or e.catalog is None:return
        horizon = self.session.selected_horizon
        if horizon is None:
            return
        filters="Active horizon (*.epick);;All horizons (*.epick)"
        filename = f"{e.path.stem}_{horizon.label}.epick"
        suggestion=filename
        if e.path.is_file():
            folder=e.path.parent/'Picking'
            try:
                folder.mkdir(exist_ok=True)
                suggestion=str(folder/filename)
            except OSError as exc:
                QMessageBox.warning(self,'Save Picking',f'Could not create {folder}. Choose another location.\n\n{exc}')
                suggestion=str(e.path.parent/filename)
        path,chosen=QFileDialog.getSaveFileName(self,"Save Picking",suggestion,filters)
        if not path:return
        try:
            if not path.lower().endswith(".epick"):path+=".epick"
            single=not chosen.startswith("All horizons")
            save_picking(e.catalog,path,horizon_id=horizon.id if single else None)
        except Exception as exc:QMessageBox.warning(self,"Save Picking",str(exc))

    def load_picking(self):
        from echodzpro.picking.files import load_picking, PickingSourceMismatch
        e=self.session.active
        if e is None or e.catalog is None:return
        filters="EchoDZPRO picking (*.epick)"
        folder=e.path.parent/'Picking'
        initial=str(folder) if folder.is_dir() else str(e.path.parent) if e.path.is_file() else ''
        path,_=QFileDialog.getOpenFileName(self,"Load Picking",initial,filters)
        if not path:return
        try:
            before=e.catalog
            loaded=load_picking(e.profile,path,current=before)
            loaded=loaded.properties(loaded.active_id,name=Path(path).name)
            hist=self.session.project.history()
            after=hist.apply("Load Picking",lambda c:loaded._copy(next_id=max(c.next_id,loaded.next_id)))
            self._record_change("Load Picking",hist,before,after,picking=True)
            self.session.select_horizon(after.active_id)
            self._dirty=True;self.refresh()
        except PickingSourceMismatch:
            QMessageBox.warning(self,"Load Picking",f"This picking does not match the active profile: {e.path.name}.\n\n"
                                "Select the profile used to create the picking and try again. "
                                "Matching file names alone do not establish a match.")
        except Exception as exc:QMessageBox.warning(self,"Load Picking",str(exc))

    def _capture_error(self, title, error):
        from echodzpro.readers.io import Cancelled
        if isinstance(error, Cancelled):
            self.statusBar().showMessage(str(error), 5000)
        else:
            QMessageBox.warning(self, title, str(error))

    def capture_profile(self):
        if self.plot.profile is None:return
        self.plot.when_viewport_ready(self._capture_profile_ready,
                                     lambda error: self._capture_error('Capture failed', error))

    def _capture_profile_ready(self):
        self.plot.flush_window_contrast()
        image=self.plot.grab()
        entry=self.session.active
        suggested=f"{entry.path.stem}_capture.png" if entry is not None else "profile_capture.png"
        flash=QWidget(self.plot);flash.setStyleSheet("background:white;")
        flash.setGeometry(self.plot.rect());flash.show();flash.raise_()
        def finish():
            flash.hide();flash.deleteLater()
            path,_=QFileDialog.getSaveFileName(self,"Save screenshot",suggested,"PNG image (*.png)")
            if path:
                if not path.lower().endswith(".png"):path+=".png"
                if not image.save(path,"PNG"):QMessageBox.warning(self,"Capture failed","Could not save PNG.")
        QTimer.singleShot(100,finish)

    def _toggle_basemap(self,checked):
        self.track_plot.set_basemap(checked)
        self._refresh_track(self.session.active.profile if self.session.active else None)

    def _refresh_track(self,p):
        self.track_plot.refresh_tracks()
        if getattr(self,"_large_map",None) is not None:
            self._large_map.map.refresh_tracks()
        t=self.track_plot.active_track
        self.track_plot.setVisible(True)
        self.track_plot.update_attribution()
        self.actions["large_map"].setEnabled(bool(self.track_plot._tracks))
        self.actions["save_project"].setEnabled(bool(self.session.entries) and not self.session.demo and all(e.profile.source.stream.startswith(("rsd:","bubbles:","reflex:","segy:","gpr:","air:")) for e in self.session.entries))
        from echodzpro.rsd_crs import effective_rsd_crs, is_rsd
        if t is not None:
            reference=t.reference
            if p is not None and is_rsd(p):
                crs=effective_rsd_crs(p,self.session.project)
                reference=f"Native coordinates | {crs or 'CRS unknown'}"
            elif p is not None and p.coordinates is not None and not p.coordinates.crs:
                crs = self.track_plot.source_reference(p)
                reference = f"{crs or 'Local XY'} | Settings > Profile coordinate reference"
            self.map_notice.setText(reference+(" | Online base map (when available)" if self.track_plot.projected else " | Track only"))
        else:
            self.map_notice.setText("No valid native coordinates.")

def run(smoke=False):
    if sys.platform == "win32":
        # Stable taskbar grouping and icon, independent of python.exe.
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("EchoDZPRO.Desktop")
    app=QApplication(["EchoDZPRO"])
    app.setApplicationName("EchoDZPRO")
    app.setWindowIcon(QIcon(str(Path(__file__).with_name("app_icon.ico"))))
    from time import monotonic
    from .splash import startup_splash
    started=monotonic()
    ready=os.environ.pop("ECHODZPRO_BOOTSTRAP_READY", None) if not smoke else None
    splash=None if ready else startup_splash(app)
    try:
        w=MainWindow()
        if smoke:
            w.open_demo()
    except BaseException:
        if splash is not None: splash.close()
        raise
    def show_main():
        # Maximized desktop window retains menu and operating-system controls.
        w.showMaximized()
        if splash is not None: splash.close()
        if ready:
            try:
                Path(ready).write_text("ready",encoding="utf-8")
            except OSError:
                traceback.print_exc()
                app.exit(1)
                return
        if smoke:
            QTimer.singleShot(300,verify)
    if smoke:
        def verify():
            try:
                if not w.isMaximized() or w.plot.grab().isNull() or len(w.session.entries)!=5:
                    raise RuntimeError("Main window smoke failed")
                w.actions["compare_rsd"].trigger()
                if not w.comparison.isVisible() or w.comparison.grab().isNull():
                    raise RuntimeError("RSD comparison window failed")
                w.comparison.close()
                print("RSD comparison window OK", flush=True)
                if not w.close() or w.isVisible():
                    raise RuntimeError("Window did not close")
                print("GUI smoke OK",flush=True)
                app.exit(0)
            except Exception:
                traceback.print_exc()
                app.exit(1)
        QTimer.singleShot(10000,lambda:app.exit(3))
    QTimer.singleShot(0 if ready else max(0,900-int((monotonic()-started)*1000)),show_main)
    return app.exec()
