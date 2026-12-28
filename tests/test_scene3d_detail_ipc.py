import json
import threading
import time

from PySide6.QtCore import QObject,Signal
from PySide6.QtWidgets import QWidget

from echodzpro.scene3d.launch import SceneProcess
from test_scene3d_detail_tiles import source


class Plot(QObject):
    trace_hovered=Signal(object)


class Window(QWidget):
    def __init__(self):
        super().__init__();self.plot=Plot(self)


class Socket:
    def __init__(self):self.packets=[]
    def bytesToWrite(self):return 0
    def write(self,data):self.packets.append(bytes(data));return len(data)
    def flush(self):pass
    def deleteLater(self):pass


def setup_process(qtbot):
    entry,nav,request=source();window=Window();qtbot.addWidget(window)
    process=SceneProcess(window);socket=Socket()
    process.ready=True;process.socket=socket
    process._snapshot_state=(None,((entry,),{},None),{}, {},())
    process._cut_snapshot_current=lambda:True
    process._cursor_scene={'tracks':[nav]}
    process._detail_curtains={(entry.id,'ORIGINAL'):{'detail_source':{'first_trace':0,'last_trace':39},
                                                       'texture':{'scale':800.}}}
    return process,socket,request


def test_detail_request_runs_off_gui_thread_and_returns_bounded_tile(qtbot,monkeypatch):
    import echodzpro.scene3d.detail_tiles as details
    producer=details.prepare_detail_tile;threads=[]
    def wrapped(*args,**kwargs):threads.append(threading.get_ident());return producer(*args,**kwargs)
    monkeypatch.setattr(details,'prepare_detail_tile',wrapped)
    process,socket,request=setup_process(qtbot);main=threading.get_ident()
    process._request_detail(request)
    qtbot.waitUntil(lambda:process._detail_job is None,timeout=10000)
    message=json.loads(socket.packets[-1]);assert message['type']=='detail_tile'
    assert message['value']['id']==request['id'] and threads and threads[0]!=main
    assert message['value']['width']*message['value']['height']<=240000


def test_newest_request_cancels_stale_response(qtbot,monkeypatch):
    import echodzpro.scene3d.detail_tiles as details
    producer=details.prepare_detail_tile;started=threading.Event()
    def slow(entry,track,request,*,scale,check):
        if request['id']=='first':
            started.set()
            while True:
                check();time.sleep(.005)
        return producer(entry,track,request,scale=scale,check=check)
    monkeypatch.setattr(details,'prepare_detail_tile',slow)
    process,socket,request=setup_process(qtbot)
    process._request_detail({**request,'id':'first'})
    qtbot.waitUntil(started.is_set,timeout=5000)
    process._request_detail({**request,'id':'newest'})
    qtbot.waitUntil(lambda:process._detail_job is None and bool(socket.packets),timeout=10000)
    messages=[json.loads(packet) for packet in socket.packets]
    assert [m['value']['id'] for m in messages]==['newest']


def test_stale_snapshot_and_unavailable_variant_never_start_a_job(qtbot):
    process,socket,request=setup_process(qtbot)
    process._cut_snapshot_current=lambda:False
    process._request_detail(request)
    assert process._detail_job is None and json.loads(socket.packets[-1])['type']=='detail_error'
    process._cut_snapshot_current=lambda:True
    process._request_detail({**request,'id':'other','layer':'PROCESSED'})
    assert process._detail_job is None and json.loads(socket.packets[-1])['value']['id']=='other'


def test_close_during_noninterruptible_work_never_sends_a_late_tile(qtbot,monkeypatch):
    import echodzpro.scene3d.detail_tiles as details
    from echodzpro.scene3d.launch import _DETACHED_DETAIL_JOBS
    started=threading.Event();release=threading.Event()
    def slow(entry,track,request,*,scale,check):
        started.set();release.wait(5.);check()
    monkeypatch.setattr(details,'prepare_detail_tile',slow)
    process,socket,request=setup_process(qtbot)
    process._request_detail(request);qtbot.waitUntil(started.is_set,timeout=5000)
    process._cleanup()
    assert process._detail_job is None and process.socket is None and _DETACHED_DETAIL_JOBS
    release.set()
    qtbot.waitUntil(lambda:not _DETACHED_DETAIL_JOBS,timeout=5000)
    assert not socket.packets
