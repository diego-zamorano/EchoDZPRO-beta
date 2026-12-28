"""Modal import transaction: worker never touches Qt widgets or session."""
import os
import tempfile
from pathlib import Path
from PySide6.QtCore import QThread, Signal, Qt
from PySide6.QtWidgets import QDialog,QVBoxLayout,QLabel,QProgressBar,QPushButton
from echodzpro.readers.io import CancellationToken
from echodzpro.readers.traditional import import_rsd
from echodzpro.readers.rsd_project import import_many, reopen_rsd, import_recording
from echodzpro.projects import save_project

class ImportWorker(QThread):
    progress=Signal(str,int)
    def __init__(self,path,parent=None,*,operation="import",project=None,dat_options=None):
        super().__init__(parent)
        self.path=path; self.token=CancellationToken(); self.operation=operation; self.project=project; self.dat_options=dat_options or {}
        self.result=None; self.error=None
    def run(self):
        try:
            storage = {}
            if self.operation == "reopen" and getattr(self, "relocations", None):
                storage["relocations"] = self.relocations
            if self.operation != "save":
                directory = os.environ.get("ECHODZPRO_CACHE_DIRECTORY")
                if directory:
                    storage["cache_directory"] = Path(directory)
                elif self.operation in ("import", "many", "append", "reopen"):
                    # A single merged recording can be larger than the heap
                    # budget, too. Maps preserve the native resolution.
                    storage["cache_directory"] = Path(tempfile.gettempdir())
                    self.progress.emit("Using temporary disk storage for recordings...", 0)
                budget = os.environ.get("ECHODZPRO_MEMORY_MIB")
                if budget is not None:
                    storage["max_profile_bytes"] = int(budget) * 1024**2
            if self.operation=="save":
                self.result=save_project(self.project,self.path,token=self.token,
                    progress=lambda s,d,t:self.progress.emit(s,int(100*d/max(1,t))))
                self.progress.emit("Project saved",100)
            elif self.operation=="append":
                self.result=import_many(self.path,existing=self.project,mixed=True,token=self.token,dat_options=self.dat_options,allow_partial=True,**storage,
                    progress=lambda s,d,t:self.progress.emit(s,int(100*d/max(1,t))))
            else:
                fn={"import":import_recording,"many":lambda p,**kw:import_many(p,mixed=True,allow_partial=True,**kw),"reopen":lambda p,**kw:reopen_rsd(p,mixed=True,**kw)}[self.operation]
                options=({"dat_options":self.dat_options.get(str(Path(self.path).resolve()))} if self.operation=="import" else {"dat_options":self.dat_options} if self.operation=="many" else {})
                self.result=fn(self.path,token=self.token,**options,**storage,
                    progress=lambda s,d,t:self.progress.emit(s,int(100*d/max(1,t))))
        except Exception as exc:
            self.error=exc

class ImportDialog(QDialog):
    def __init__(self,path,parent=None,*,operation="import",project=None,dat_options=None):
        super().__init__(parent)
        self.setWindowTitle({"import":"Import recording","many":"Open recordings","append":"Add recordings","reopen":"Load project","save":"Save project"}[operation])
        self.setWindowModality(Qt.WindowModality.ApplicationModal)
        layout=QVBoxLayout(self)
        self.label=QLabel("Verifying recording sources..." if operation in ("save","reopen") else "Reading recording...")
        self.bar=QProgressBar(); self.bar.setRange(0,100)
        self.cancel=QPushButton("Cancel")
        for w in (self.label,self.bar,self.cancel):layout.addWidget(w)
        self.worker=ImportWorker(path,self,operation=operation,project=project,dat_options=dat_options)
        self.worker.progress.connect(self.update_progress)
        self.worker.finished.connect(self.accept)
        self.cancel.clicked.connect(self.reject)
    def update_progress(self,stage,percent):
        if self.cancel.isEnabled():
            self.label.setText(stage); self.bar.setValue(percent)
    def reject(self):
        self.worker.token.cancel()
        self.cancel.setEnabled(False); self.label.setText("Cancelling...")
    def execute(self):
        self.worker.start()
        self.exec()
        self.worker.wait()
        if self.worker.operation!="save" or self.worker.result is None: self.worker.token.check()
        if self.worker.error is not None: raise self.worker.error
        return self.worker.result
