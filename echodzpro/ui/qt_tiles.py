"""Asynchronous, viewport-only OSM raster layer. No requests unless enabled."""
from collections import OrderedDict
import hashlib
import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QObject,Signal,QTimer,QUrl,QRectF,QStandardPaths
from PySide6.QtGui import QImage
from PySide6.QtNetwork import QNetworkAccessManager,QNetworkDiskCache,QNetworkRequest,QNetworkReply
from .basemap import visible_tiles,tile_rect,tile_url

# Esri sometimes returns a successful JPEG containing only its unavailable notice.
_ESRI_UNAVAILABLE_SHA256 = '9eafd300d61393184a4abc1d458564cfd1cd9b6f9c4e9c74687045c0a0e5b858'

class TileLayer(QObject):
    unavailable = Signal(bool)

    def retry(self):
        self.failed.clear()
        self.unavailable.emit(False)
        self.schedule()

    def __init__(self,plot):
        super().__init__(plot)
        self.plot=plot
        self.enabled=False
        self.provider="satellite"
        self.generation=0
        self.items={}
        self.pending={}
        self.cache=OrderedDict()
        self.wanted=set()
        self.failed=set()
        self.network=QNetworkAccessManager(self)
        self.disk=QNetworkDiskCache(self.network)
        self.disk.setCacheDirectory(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.CacheLocation)+"/EchoDZPRO/basemaps")
        self.disk.setMaximumCacheSize(64*1024*1024)
        self.network.setCache(self.disk)
        self.timer=QTimer(self);self.timer.setSingleShot(True)
        self.timer.setInterval(400);self.timer.timeout.connect(self.update)
        plot.getViewBox().sigRangeChanged.connect(self.schedule)

    def schedule(self,*args):
        if self.enabled:self.timer.start()

    def stop(self):
        self.enabled=False
        self.unavailable.emit(False)
        self.generation+=1
        self.timer.stop()
        self.wanted.clear()
        for reply in list(self.pending.values()):reply.abort()
        self.pending.clear()
        for item in self.items.values():self.plot.removeItem(item)
        self.items.clear()
        self.failed.clear()

    def start(self,provider="satellite"):
        if self.provider != provider:self.stop()
        self.provider=provider
        self.enabled=True
        self.schedule()

    def update(self):
        if not self.enabled or not self.plot.isVisible():return
        rect=self.plot.getViewBox().sceneBoundingRect()
        keys=set(visible_tiles(self.plot.getViewBox().viewRange(),rect.width(),rect.height()))
        # Request progressively coarser ancestors where higher-resolution imagery
        # is unavailable, including on the first view of a location.
        for key in tuple(keys):
            ancestor=key
            while ancestor in self.failed and ancestor[0] > 0:
                z,x,y=ancestor
                ancestor=(z-1,x//2,y//2)
                keys.add(ancestor)
        self.wanted=keys
        self.unavailable.emit(bool(keys & self.failed))
        self._retain_coverage()
        for k in set(self.pending)-keys:self.pending.pop(k).abort()
        for k in sorted(keys):
            if k in self.items or k in self.pending or k in self.failed:continue
            key=(self.provider,k)
            if key in self.cache:
                self.cache.move_to_end(key);self.draw(k,self.cache[key]);continue
            z,x,y=k
            request=QNetworkRequest(QUrl(tile_url(self.provider,z,x,y)))
            from echodzpro import __version__
            request.setRawHeader(b"User-Agent",f"EchoDZPRO/{__version__} (University of Chile sonar viewer)".encode())
            if self.provider=="satellite":
                request.setAttribute(QNetworkRequest.Attribute.CacheSaveControlAttribute,False)
            request.setTransferTimeout(10000)
            reply=self.network.get(request)
            self.pending[k]=reply
            reply.finished.connect(lambda k=k,r=reply,g=self.generation:self.finished(k,r,g))

    def finished(self,k,reply,generation):
        try:
            if self.pending.get(k) is not reply:return
            self.pending.pop(k)
            if generation!=self.generation or not self.enabled or k not in self.wanted:return
            if reply.error()!=QNetworkReply.NetworkError.NoError:
                self._failed_tile(k)
                return
            if reply.bytesAvailable()>2*1024*1024:
                self._failed_tile(k);return
            raw=bytes(reply.readAll())
            if self.provider == 'satellite' and hashlib.sha256(raw).hexdigest() == _ESRI_UNAVAILABLE_SHA256:
                self._failed_tile(k);return
            image=QImage.fromData(raw)
            if image.isNull() or image.width()!=256 or image.height()!=256:
                self._failed_tile(k);return
            image=image.convertToFormat(QImage.Format.Format_RGBA8888)
            data=np.frombuffer(image.constBits(),np.uint8).reshape(256,image.bytesPerLine())[:,:1024].reshape(256,256,4).copy()
            self.cache[(self.provider,k)]=data
            while len(self.cache)>64:self.cache.popitem(last=False)
            self.draw(k,data)
        finally:
            reply.deleteLater()
            if generation == self.generation and self.enabled:
                self.unavailable.emit(bool(self.wanted & self.failed))

    def _failed_tile(self,k):
        self.failed.add(k)
        if len(self.failed)>128:self.failed.clear()
        if k[0] > 0:
            QTimer.singleShot(0,self.update)

    def draw(self,k,data):
        if k in self.items or not self.enabled:return
        item=pg.ImageItem(np.flip(data,axis=0).copy(),axisOrder="row-major",autoLevels=False)
        item.setRect(QRectF(*tile_rect(*k)))
        self.plot.addItem(item,ignoreBounds=True)
        item.setZValue(-200+k[0])
        self.items[k]=item
        if self.wanted and self.wanted <= self.items.keys():
            self._retain_coverage()

    def _retain_coverage(self):
        # Keep overlapping tiles behind missing replacements, bounded during fast zoom.
        missing = [QRectF(*tile_rect(*k)).normalized() for k in self.wanted - self.items.keys()]
        retained = 0
        for key in reversed(tuple(self.items)):
            item = self.items[key]
            if key in self.wanted:
                item.setZValue(-200+key[0])
            elif retained < 32 and any(QRectF(*tile_rect(*key)).normalized().intersects(r) for r in missing):
                item.setZValue(-220+key[0])
                retained += 1
            else:
                self.plot.removeItem(self.items.pop(key))
