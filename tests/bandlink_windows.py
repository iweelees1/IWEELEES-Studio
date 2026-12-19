"""Offline UI integration. Use a synthetic 0.2.0 library and an independent QR reader."""
from pathlib import Path
import io
import sqlite3
import sys
import tempfile

from PIL import Image
import zxingcpp

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"studio-alpha"))
sys.argv.append("--self-test")
import IWEELEES_Studio as studio
import bandlink_core as bl

V020 = """
PRAGMA foreign_keys=ON;
        CREATE TABLE IF NOT EXISTS track(
          id INTEGER PRIMARY KEY, title TEXT NOT NULL, stage INTEGER NOT NULL DEFAULT 0,
          bpm INTEGER DEFAULT 0, ton TEXT DEFAULT '', genre TEXT DEFAULT '', flp TEXT DEFAULT '',
          cover TEXT DEFAULT '', lyrics TEXT DEFAULT '', notes TEXT DEFAULT '', isrc TEXT DEFAULT '',
          pub TEXT DEFAULT '', archived INTEGER DEFAULT 0, updated TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS audio(
          id INTEGER PRIMARY KEY, tid INTEGER NOT NULL REFERENCES track(id), path TEXT NOT NULL, UNIQUE(tid,path));
        CREATE TABLE IF NOT EXISTS audio_meter(
          aid INTEGER PRIMARY KEY REFERENCES audio(id) ON DELETE CASCADE, size INTEGER NOT NULL,
          modified INTEGER NOT NULL, lufs REAL NOT NULL, peak REAL NOT NULL, lra REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS event(
          id INTEGER PRIMARY KEY, tid INTEGER NOT NULL REFERENCES track(id), due TEXT NOT NULL,
          channel TEXT NOT NULL, target TEXT DEFAULT '', body TEXT NOT NULL, done INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS report(
          id INTEGER PRIMARY KEY, batch TEXT, period TEXT, title TEXT, platform TEXT, plays INTEGER,
          amount TEXT, currency TEXT, UNIQUE(batch,period,title,platform,currency));
        CREATE TABLE IF NOT EXISTS setting(k TEXT PRIMARY KEY,v TEXT);
        CREATE TABLE IF NOT EXISTS revision(
          id INTEGER PRIMARY KEY, tid INTEGER REFERENCES track(id), saved TEXT DEFAULT CURRENT_TIMESTAMP,
          lyrics TEXT, notes TEXT);
        PRAGMA user_version=1;
CREATE TABLE nova_turn(id INTEGER PRIMARY KEY, tid INTEGER NOT NULL REFERENCES track(id)
ON DELETE CASCADE, question TEXT NOT NULL, answer TEXT NOT NULL);
INSERT INTO track(id,title,lyrics,bpm,flp,pub) VALUES(1,'Demo','Строка',120,'demo.flp','2029-12-05');
INSERT INTO audio(id,tid,path) VALUES(1,1,'demo.wav');
INSERT INTO audio_meter(aid,size,modified,lufs,peak,lra) VALUES(1,12,0,-14.3,-1.0,3.0);
INSERT INTO setting VALUES('nova.memory.1','1');
INSERT INTO nova_turn(tid,question,answer) VALUES(1,'вопрос','ответ');
INSERT INTO event(tid,due,channel,body) VALUES(1,'2029-12-05 10:00','VK','черновик');
INSERT INTO report(period,title,platform,plays,amount,currency) VALUES('2026','Demo','Demo',100,'9.00','RUB');
"""


def check():
    app=studio.QApplication([])
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        home=Path(d)
        db=sqlite3.connect(home/"studio.sqlite3")
        db.executescript(V020)
        db.close()
        store=studio.Store(home)
        window=studio.Studio(store)
        window.setStyleSheet(studio.STYLE)
        window.resize(1100,720)
        window.show()
        try:
            window.goto(7)
            app.processEvents()
            panel=window.band_panel
            assert panel.isVisible() and panel.tid==1
            assert window.song()["lyrics"]=="Строка"
            assert store.one("SELECT plays FROM report")[0]==100
            assert store.one("SELECT lufs FROM audio_meter")[0]==-14.3
            assert window.nova_panel.memory.history(1)==[("вопрос","ответ")]
            assert store.one("SELECT body FROM event")[0]=="черновик"
            assert store.one("PRAGMA integrity_check")[0]=="ok" and not store.rows("PRAGMA foreign_key_check")
            print("Upgrade from 0.2.0 preserved lyrics, audio, drafts, Nova history and FreshTunes data")
            aliases={"Telegram":"https://bnd.lc/demo-tg","VK":"https://artist.muz.lc/demo",
                     "YouTube Shorts":"https://band.link/demo?utm_source=youtube"}
            main="https://band.link/studio-demo"
            store.band.save(1,main,"036000291452",True,aliases)
            panel.reload()
            for channel in bl.CHANNELS:
                panel.channel.setCurrentText(channel)
                app.processEvents()
                url=aliases.get(channel,main)
                img=Image.open(io.BytesIO(panel.png)).convert("L")
                codes=zxingcpp.read_barcodes(img)
                assert len(codes)==1 and codes[0].text==url
                assert panel.body.toPlainText().endswith(url)
                assert "05.12.2029" in panel.body.toPlainText()
                print(channel, "QR decoded successfully")
            panel.plan_post()
            assert store.one("SELECT count(*) FROM event")[0]==2
        finally:
            window.close()
            store.db.close()
        restored=studio.Store(home)
        assert restored.band.url(1,"VK")==aliases["VK"]
        assert restored.one("SELECT body FROM event WHERE channel='VK'")[0]=="черновик"
        restored.db.close()


if __name__=="__main__":
    check()
