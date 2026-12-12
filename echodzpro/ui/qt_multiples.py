"""Temporary seismic diagnostics, independent of picking and undo history."""
import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QInputDialog, QProgressDialog
from echodzpro.filters1d import sample_rate
from echodzpro.multiples import multiples
from .seismic_display import time_factor


class MultipleOverlay:
    def __init__(self, window):
        self.window = window
        self.items = []
        self.catalog = None
        self.action = None

    def clear(self):
        for item in self.items:
            self.window.plot.removeItem(item)
        self.items.clear()
        self.catalog = None
        if self.action is not None:
            self.action.setChecked(False)

    def toggle(self, checked):
        self.clear()
        if not checked:
            return
        e = self.window.session.active
        if not e or not e.catalog:
            return
        options = [f"{h.label} | {h.name}" for h in e.catalog.horizons]
        name,ok = QInputDialog.getItem(self.window,"Water-bottom multiples",
            "Select the water-bottom TWT horizon (ORIGINAL data)",options,0,False)
        if not ok:return
        sensitivity,ok = QInputDialog.getDouble(self.window,"Candidate sensitivity",
            "Sensitivity (0 to 1). Candidates are not interpreted horizons.",.5,0.,1.,2)
        if not ok:return
        horizon = e.catalog.horizons[options.index(name)]
        plot = self.window.plot
        g = plot.display_geometry
        factor = time_factor(g)
        if not factor:return
        p = e.profile
        bar = QProgressDialog("Searching original traces...", "Cancel", 0, 1000, self.window)
        bar.setWindowModality(Qt.WindowModality.WindowModal)
        bar.setAutoReset(False)
        def update(fraction):
            bar.setValue(int(1000*fraction))
            if bar.wasCanceled():raise InterruptedError
        try:
            expected,hits = multiples(p.amplitudes,e.catalog.project(horizon.id)[0],
                1000/sample_rate(p),p.record_ids,sensitivity,mask=p.valid_mask,
                origin=g.y.origin*factor,progress=update)
            if self.window.session.active is None or self.window.session.active.catalog is not e.catalog:
                return
            if not np.isfinite(expected).any():
                raise ValueError("No predicted multiples within this profile. Check the bottom horizon.")
        except InterruptedError:
            return
        except ValueError as exc:
            self.window.statusBar().showMessage(str(exc),10000)
            return
        finally:
            bar.close()
            bar.deleteLater()
        self.catalog = e.catalog
        for values,color,size in [(expected,"#52dbff",3),(hits,"#ff4ea8",6)]:
            j,k = np.nonzero(np.isfinite(values))
            item = pg.ScatterPlotItem(g.x.origin+g.x.step*j,values[j,k]/factor,
                                      size=size,pen=None,brush=color,symbol="o")
            item.setZValue(22)
            plot.addItem(item,ignoreBounds=True)
            self.items.append(item)
        self.action.setChecked(True)
        counts = np.isfinite(hits).sum(axis=0)
        self.window.statusBar().showMessage(
            f"{horizon.label} | Cyan: predicted 2x, 3x, 4x | Pink: ORIGINAL energy candidates "
            f"({counts[0]}, {counts[1]}, {counts[2]}) | Diagnostic only")
