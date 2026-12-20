"""Create clean projects using published Studio versions and open directly with this checkout."""
from pathlib import Path
import argparse, sqlite3, sys, tempfile, subprocess, hashlib
ROOT=Path(__file__).resolve().parents[1]
releases={"0.5.0":"dd7f53b709b4358841e7315e7dca87f8057becdb",
          "0.2.0":"b27dbbf552f094d3095bbfd9f719d07d8d63cd27",
          "0.3.0":"58e5fa4821e10c400241002682ef8c6ecd94ee3e",
          "0.4.0":"4323efaff97153da3a69640ff1c76a7324a7590e"}


def run_tests():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        for version,commit in releases.items():
            old=Path(tmp)/version
            path=old/"Data"
            old.mkdir()
            zipfile=old/"src.zip"
            subprocess.run(["git","archive","--format=zip","-o",str(zipfile),commit,"studio-alpha"],cwd=ROOT,check=True)
            from zipfile import ZipFile
            with ZipFile(zipfile) as z: z.extractall(old)
            subprocess.run([sys.executable,"-I","-X","utf8",__file__,str(old),version],check=True)
            sys.path.insert(0,str(ROOT/"studio-alpha"))
            sys.argv.append("--self-test")
            import IWEELEES_Studio as studio
            app=studio.QApplication.instance() or studio.QApplication([])
            s=studio.Store(path)
            s.snapshot()
            w=studio.Studio(s)
            k=w.tid
            assert k and w.title.text()=="Пример "+version
            assert w.bpm.value()==132 and w.lyrics.toPlainText()=="Сохранённый текст"
            assert s.get("fl")==r"C:\FL\FL64.exe"
            assert s.one("SELECT path FROM audio WHERE tid=?",k)[0]=="mix.wav"
            assert s.one("SELECT body FROM event WHERE tid=?",k)[0]=="Анонс"
            assert s.one("SELECT plays FROM report WHERE title=?","Тест")[0]==42
            if version!="0.2.0": assert s.band.url(k,"VK")=="https://band.link/upgrade"
            w.goto(10)
            w.mix.controls["gain"][1].setValue(-4)
            w.close()
            assert s.one("PRAGMA integrity_check")[0]=="ok"
            s.db.close()
            s=studio.Store(path)
            w=studio.Studio(s)
            assert w.mix.params["Vocal"]["gain"]==-4 and w.song()["bpm"]==132
            w.close()
            s.db.close()
            print("Upgrade",version,"->",studio.VERSION,"data, links and saved mix OK",flush=True)


def create(old,version):
    sys.path.insert(0,str(old/"studio-alpha"))
    sys.argv.append("--self-test")
    import IWEELEES_Studio as legacy
    assert legacy.VERSION==version
    s=legacy.Store(old/"Data")
    k=s.add("Пример "+version)
    s.setting("fl",r"C:\FL\FL64.exe")
    s.put("UPDATE track SET bpm=?,lyrics=? WHERE id=?",132,"Сохранённый текст",k)
    s.put("INSERT INTO audio(tid,path) VALUES(?,?)",k,"mix.wav")
    s.put("INSERT INTO event(tid,due,channel,body) VALUES(?,?,?,?)",k,"2027-03-01 18:00","VK","Анонс")
    s.put("INSERT INTO report(title,plays) VALUES(?,?)","Тест",42)
    if version!="0.2.0": s.band.save(k,"band.link/upgrade","",False,{})
    s.db.close()


if __name__=="__main__":
    if len(sys.argv)==3: create(Path(sys.argv[1]),sys.argv[2])
    else: run_tests()
