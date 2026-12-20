"""Exercise real Qt layouts against synthetic data on a Windows runner."""
import base64
from pathlib import Path
import sys
import tempfile
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "studio-alpha"))
sys.argv.append("--self-test")
import IWEELEES_Studio as studio
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt, QPoint, QBuffer, QIODevice
from PySide6.QtWidgets import QApplication, QPushButton

def settle():
    for _ in range(4):
        QApplication.processEvents()


def preview(win, name, width=1050):
    if "--preview" not in sys.argv:
        return
    settle()
    img = win.grab()
    out = QBuffer()
    out.open(QIODevice.OpenModeFlag.WriteOnly)
    assert img.scaledToWidth(width,Qt.TransformationMode.SmoothTransformation).save(out,"JPG",85)
    encoded = base64.b64encode(bytes(out.data())).decode()
    for i in range(0,len(encoded),2400):
        print(f"IWUI-{name}-{i} {encoded[i:i+2400]}",flush=True)


def inspect(win, width, height):
    win.resize(width,height)
    settle()
    problems = []
    for i in range(win.stack.count()):
        win.goto(i)
        settle()
        assert win.stack.currentIndex()==i and win.nav[i].isChecked()
        view=win.stack.currentWidget()
        x=view.horizontalScrollBar().maximum()
        y=view.verticalScrollBar().maximum()
        if x or y:
            problems.append((i,x,y))
        assert win.nav[9].geometry().bottom()<win.side.height()
        for b in win.findChildren(QPushButton):
            if b.isVisible() and b.text() and b.width()+4<b.fontMetrics().horizontalAdvance(b.text().replace("&&","&")):
                print("layout clipped button",width,i,b.text()[:35],b.width())
    print("size",width,height,"actual",win.width(),win.height(),"scrolling",problems)
    assert (width,height)==(win.width(),win.height())
    assert not any(x for _,x,y in problems), problems
    if width>=1440:
        assert not problems, problems


def exercise(home):
    s=studio.Store(home)
    win=studio.Studio(s)
    win.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen,True)
    win.show()
    settle()
    assert win.welcome.isVisible() and not win.library.isVisible()
    preview(win,"welcome")
    for name in ("Violet Rain","Night Drive","Эхо","Overtone","Волна"):
        key=s.add(name)
        s.put("UPDATE track SET stage=?,bpm=?,ton=?,genre=? WHERE id=?",key%5+1,112+key*4,"F#m","Alternative",key)
    win.load_track(key)
    s.put("INSERT INTO event(tid,due,channel,body) VALUES(?,?,?,?)",key,"2027-02-06 18:30","VK","Анонс трека")
    win.pub.setText("2027-02-12")
    win.lyrics.setPlainText("Куплет 1\n\nГород гасит фонари,\nТихий свет в окне напротив.")
    win.notes.setPlainText("Проверить баланс вокала и бита.\nЗаписать второй дубль припева.")
    assert win.save()
    for i in range(1,4):
        s.put("INSERT INTO audio(tid,path) VALUES(?,?)",key,"demo-"+str(i)+".wav")
    win.goto(0)
    settle()
    assert win.library.rowCount()==5
    preview(win,"home",1440)
    win.library.selectRow(3)
    pinned=studio.selected(win.library)
    win.pin.click()
    assert studio.selected(win.library)==pinned and win.library.currentRow()==0
    win.pin.click()
    assert studio.selected(win.library)==pinned and not win._pins
    win.library.selectRow(0)
    win.mix_btn.click()
    assert win.stack.currentIndex()==10 and win.tid==key
    win.goto(0)
    win.search.setText("Эхо")
    assert win.library.rowCount()==1
    win.search.setFocus()
    QTest.keyClick(win.search,Qt.Key.Key_Return)
    settle()
    assert win.song()["title"]=="Эхо" and win.stack.currentIndex()==1
    win.switch_project()
    win.library.selectRow(0)
    win.quick.click()
    settle()
    assert win.tid==key
    preview(win,"track",1440)
    win.focus_btn.click()
    settle()
    assert not win.meta.isVisible() and win.lyrics.isVisible()
    win.focus_btn.click()
    win.goto(0)
    win.library.selectRow(2)
    win.archive_project.click()
    assert win.library.rowCount()==4
    win.archive.click()
    win.library.selectRow(0)
    win.archive_project.click()
    win.archive.click()
    assert win.library.rowCount()==5
    win.search.setText("missing song")
    assert win.nothing.isVisible() and not win.open_project.isEnabled()
    win.clear_filter()
    assert win.library.rowCount()==5
    win.goto(5)
    win.body.setPlainText("Текст новой записи")
    win.events.selectRow(0)
    win.body.setPlainText("Исправленный анонс")
    win.goto(7)
    win.goto(5)
    assert win.body.toPlainText()=="Исправленный анонс"
    win.save_active()
    assert win.body.toPlainText()=="Текст новой записи"
    win.save_post.click()
    assert not win.drafts and win.events.rowCount()==2
    win.events.selectRow(0)
    preview(win,"plan",1180)
    win.goto(4)
    assert not win.make_btn.isEnabled()
    preview(win,"video")
    win.goto(9)
    win.palette_choice.setCurrentText("Мята")
    assert s.get("accent")=="Мята"
    win.goto(3)
    preview(win,"cover")
    assert not win.zoom.isEnabled()
    win.goto(11)
    win.resize(1440,900)
    for i in range(4):
        win.live.tabs.setCurrentIndex(i)
        settle()
        view=win.live.tabs.currentWidget()
        print("layout FL page",i,view.horizontalScrollBar().maximum(),view.verticalScrollBar().maximum())
        assert not view.horizontalScrollBar().maximum()
        if i==3:
            win.live.name.setText("Aurora")
            win.live.phrase.setText("Тёплый голос")
            win.live.add()
            win.live.source.setCurrentIndex(1)
            win.live.phrase.setText("Широкое эхо")
            win.live.add()
            assert len(win.live.stages)==2 and win.live.stages[0][1]["drive"]==21
        assert not view.verticalScrollBar().maximum(), i
        preview(win,"fx"+str(i),1250)
        win.resize(920,620)
        settle()
        assert not view.horizontalScrollBar().maximum(), (i,view.horizontalScrollBar().maximum())
        win.resize(1440,900)
        settle()
    win.live.tabs.setCurrentIndex(0)
    win.goto(9)
    logo=home/"test.png"
    assert studio.ui.sleeve(1).save(str(logo),"PNG")
    original=logo.read_bytes()
    win.store_logo(logo)
    assert win.logo_file.exists() and logo.read_bytes()==original
    dest=home/"backup.zip"
    s.backup(dest)
    with ZipFile(dest) as z:
        assert "studio-logo.png" in z.namelist() and z.testzip() is None
    win.volume_btn.click()
    assert win.output.isMuted()
    QTest.mouseClick(win.vol,Qt.MouseButton.LeftButton,pos=QPoint(24,win.vol.height()//2))
    assert not win.output.isMuted() and 5<win.vol.value()<35
    win.palette_choice.setCurrentIndex(0)
    win.goto(1)
    win.title.setText("Очень длинное название трека из нескольких слов и символов & текста "*2)
    assert win.save()
    win.export_cover()
    s.band.save(key,"band.link/studio-test","",False,{})
    inspect(win,920,620)
    win.goto(7)
    preview(win,"narrow",920)
    inspect(win,1100,720)
    inspect(win,1440,900)
    win.goto(0)
    preview(win,"art",1130)
    win.goto(8)
    preview(win,"nova",1130)
    win.goto(10)
    settle()
    for i in range(5):
        win.mix.tabs.setCurrentIndex(i)
        settle()
        view=win.mix.tabs.currentWidget()
        print("layout mix page",i,view.horizontalScrollBar().maximum(),view.verticalScrollBar().maximum())
        assert not view.horizontalScrollBar().maximum()
        if i in (0,2,4):
            preview(win,"rack"+str(i),1080)
    win.mix.tabs.setCurrentIndex(0)
    studio.check_commands(win,key)
    print("IWTEST Nova: navigation, local chat, undo, hints and confirmation passed")
    inspect(win,1920,1080)
    win.close()
    s.db.close()
    s=studio.Store(home)
    win=studio.Studio(s)
    assert win.logo_file.exists() and win.library.rowCount()==5
    assert s.one("PRAGMA integrity_check")[0]=="ok"
    win.close()
    s.db.close()
    installer=studio.Installer()
    installer.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen,True)
    installer.show()
    installer.short.click()
    assert not installer.short.isChecked()
    preview(installer,"setup",570)
    installer.close()
    print("Windows UI checks passed")



def music_preview(home):
    # A separate, generated session for documentation. No user files or live devices.
    import numpy as np
    import rack_core as rc
    s=studio.Store(home)
    key=s.add("Северное сияние")
    s.put("UPDATE track SET bpm=120 WHERE id=?",key)
    t=np.arange(rc.RATE*40)/rc.RATE
    files=[]
    for j,name in enumerate(["Vocal · dry 04","Beat · 120"]):
        if j:
            amp=.28*np.exp(-7*(t%.5))+.17*np.exp(-16*(t%.25))+.04
            y=amp*(np.sin(t*2*np.pi*98)+.16*np.cos(t*2*np.pi*4000))
        else:
            amp=(.06+.07*np.cos(t*10))*(np.sin(t*15)*.5+.7)*((t%8)<6)*((t%16)>1)
            y=amp*(np.sin(t*2*np.pi*330)+.31*np.sin(t*2*np.pi*1300))
        path=s.home/(name+".wav")
        rc.wav(path,np.stack([y,y*.93],axis=1),lambda:None)
        files.append(str(path))
        s.put("INSERT INTO audio(tid,path) VALUES(?,?)",key,str(path))
    win=studio.Studio(s)
    win.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen,True)
    win.resize(1440,900)
    win.show()
    win.goto(10)
    m=win.mix
    m.refill(files)
    m.style.setCurrentIndex(2)
    m.run("analyze")
    studio.wait_until(lambda:m.job is None,45000)
    assert m.proposal is not None,m.status.toolTip()
    m.start.setValue(8)
    m.end.setValue(16)
    settle()
    preview(win,"studio-mix",1350)
    m.accept_all()
    m.tabs.setCurrentIndex(2)
    m.controls["cut"][0].click()
    m.controls["tune"][0].click()
    settle()
    preview(win,"studio-rack",1350)
    win.close()
    s.db.close()


if __name__=="__main__":
    app=QApplication(["Studio", "-platform", "windows"])
    from PySide6.QtGui import QFontDatabase
    assert "Segoe UI" in QFontDatabase.families()
    app.setStyle("Fusion")
    app.setStyleSheet(studio.STYLE)
    sys.excepthook=studio.error_window
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        exercise(Path(folder))
        music_preview(Path(folder)/"Preview")
