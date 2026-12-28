from pathlib import Path
import pytest
from PySide6.QtCore import QMimeData,QPoint,QPointF,QUrl,Qt
from PySide6.QtGui import QDragEnterEvent,QDropEvent
from PySide6.QtWidgets import QApplication
from test_qt_main import window


def send_drop(target, urls):
    data=QMimeData();data.setUrls(urls)
    enter=QDragEnterEvent(QPoint(20,20),Qt.DropAction.CopyAction,data,Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(target,enter)
    if not enter.isAccepted():return False
    drop=QDropEvent(QPointF(20,20),Qt.DropAction.CopyAction,data,Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(target,drop)
    return drop.isAccepted()


def test_drop_real_rsd_and_append_transaction(window,tmp_path,monkeypatch):
    from test_rsd_index import write,record
    from test_rsd_decode import header,metadata
    one=write(tmp_path,header()+record(extra=metadata())+record(21,1,extra=metadata()))
    assert send_drop(window.plot.viewport(),[QUrl.fromLocalFile(str(one))])
    assert window.session.active is not None and len(window.session.entries)==2
    seen=[];monkeypatch.setattr(window,'_import_transaction',lambda p,op:seen.append((p,op)))
    second=tmp_path/'second.txt';second.write_text('data')
    third=tmp_path/'third.txt';third.write_text('data')
    assert send_drop(window.plot.viewport(),[QUrl.fromLocalFile(str(second)),QUrl.fromLocalFile(str(third))])
    assert seen==[([str(second),str(third)],'append')]


def test_drop_multiple_and_project_and_cancel(window,tmp_path,monkeypatch):
    a=tmp_path/'a.rsd';b=tmp_path/'b.txt';project=tmp_path/'my.echo'
    for p in (a,b,project):p.write_text('fixture')
    seen=[];monkeypatch.setattr(window,'_import_transaction',lambda p,op:seen.append((p,op)))
    assert send_drop(window.centralWidget(),[QUrl.fromLocalFile(str(a)),QUrl.fromLocalFile(str(b))])
    assert seen==[([str(a),str(b)],'many')]
    seen.clear();assert send_drop(window.centralWidget(),[QUrl.fromLocalFile(str(project))])
    assert seen==[(str(project),'reopen')]
    seen.clear();monkeypatch.setattr(window,'_confirm_discard',lambda:False)
    assert send_drop(window.centralWidget(),[QUrl.fromLocalFile(str(project))]) and not seen
    assert send_drop(window.centralWidget(),[QUrl.fromLocalFile(str(project)),QUrl.fromLocalFile(str(a))]) and not seen


def test_drop_ignores_network_urls_directories_and_missing(window,tmp_path,monkeypatch):
    seen=[];monkeypatch.setattr(window,'_import_transaction',lambda *args:seen.append(args))
    assert not send_drop(window.plot.viewport(),[QUrl('https://example.com/example.rsd')])
    assert not send_drop(window.plot.viewport(),[QUrl.fromLocalFile(str(tmp_path))])
    assert not send_drop(window.plot.viewport(),[QUrl.fromLocalFile(str(tmp_path/'missing.rsd'))])
    assert not seen
