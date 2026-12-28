"""Session-only named camera bookmarks bound to the visible scene frame."""
from .camera_snapshot import capture,apply


class CameraBookmarks:
    def __init__(self, camera, get_exaggeration, set_exaggeration, reference_key, render):
        self.camera=camera;self.get_exaggeration=get_exaggeration;self.set_exaggeration=set_exaggeration
        self.reference_key=reference_key;self.render=render;self._items={}

    def names(self):return tuple(self._items)

    def save(self,name):
        if not isinstance(name,str) or not name.strip() or len(name.strip())>80:
            raise ValueError('Enter a name of 1–80 characters.')
        name=name.strip()
        if any(existing.casefold()==name.casefold() for existing in self._items):
            raise ValueError('A viewpoint with this name already exists.')
        if len(self._items)>=20:raise ValueError('At most 20 viewpoints are available per scene.')
        key=self.reference_key()
        if not isinstance(key,tuple) or not key:raise ValueError('A scene reference is required.')
        self._items[name]=(capture(self.camera,self.get_exaggeration()),key)

    def recall(self,name):
        if name not in self._items:raise ValueError('Select a saved viewpoint.')
        snapshot,key=self._items[name]
        if self.reference_key()!=key:
            raise ValueError('Visible layers or vertical reference changed; restore them before recalling this viewpoint.')
        previous=capture(self.camera,self.get_exaggeration())
        try:
            self.set_exaggeration(snapshot['exaggeration'])
            apply(self.camera,snapshot)
            self.render()
        except Exception:
            self.set_exaggeration(previous['exaggeration']);apply(self.camera,previous);self.render()
            raise

    def remove(self,name):
        if name not in self._items:raise ValueError('Select a saved viewpoint.')
        del self._items[name]


def bookmark_button(store,parent=None):
    """Open one compact dialog; named viewpoints last only for this scene."""
    from PySide6.QtWidgets import (QDialog,QHBoxLayout,QLabel,QLineEdit,QListWidget,
                                   QPushButton,QVBoxLayout)
    button=QPushButton('Viewpoints…',parent);button.setObjectName('cameraBookmarks3D')
    button.setToolTip('Save and recall named views for this scene; bookmarks are not saved in the project.')
    def open_dialog():
        dialog=QDialog(parent);dialog.setWindowTitle('Camera viewpoints')
        layout=QVBoxLayout(dialog)
        note=QLabel('Viewpoints last for this scene and require the same visible layers and vertical reference.')
        note.setWordWrap(True);layout.addWidget(note)
        names=QListWidget();names.setObjectName('cameraBookmarkList');names.addItems(store.names());layout.addWidget(names)
        name=QLineEdit();name.setObjectName('cameraBookmarkName');name.setPlaceholderText('Name for a new viewpoint');name.setMaxLength(80);layout.addWidget(name)
        status=QLabel();status.setObjectName('cameraBookmarkStatus');status.setWordWrap(True);layout.addWidget(status)
        row=QHBoxLayout()
        def selected():
            item=names.currentItem();return item.text() if item is not None else ''
        def perform(operation):
            try:
                if operation=='save':
                    store.save(name.text());names.addItem(name.text().strip());name.clear()
                elif operation=='recall':store.recall(selected())
                else:
                    chosen=selected();store.remove(chosen);names.takeItem(names.currentRow())
                status.setText('')
            except (ValueError,RuntimeError) as exc:status.setText(str(exc))
        for label,operation in (('Save','save'),('Go to','recall'),('Remove','remove')):
            control=QPushButton(label);control.setObjectName('cameraBookmark_'+operation)
            control.clicked.connect(lambda _checked=False,op=operation:perform(op));row.addWidget(control)
        close=QPushButton('Close');close.clicked.connect(dialog.accept);row.addWidget(close)
        layout.addLayout(row);dialog.exec()
    button.clicked.connect(open_dialog)
    return button
