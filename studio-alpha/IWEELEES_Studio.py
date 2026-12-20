# -*- coding: utf-8 -*-
"""IWEELEES STUDIO 0.6.0 • локальная сборка и настольная студия.
Без аргументов исходник собирает Windows-установщик. --run запускает из исходников.
--self-test проверяет интерфейс и данные во временной папке.
"""
from __future__ import annotations
import csv
import hashlib
import datetime as dt
import io
import json
import math
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import traceback
import uuid
import wave
import zipfile
from contextlib import closing
from decimal import Decimal, InvalidOperation
from pathlib import Path

VERSION = "0.6.0"
ARTIST = "IWEELEES"
PRODUCT = "IWEELEES STUDIO"
SETUP = "IWEELEES_STUDIO_Setup.exe"
APP = "IWEELEES_STUDIO.exe"
FROZEN = bool(getattr(sys, "frozen", False))
LOCAL = Path(os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "share"))
INSTALL = LOCAL / "Programs" / "IWEELEES Studio"
DATA = LOCAL / "IWEELEES Studio" / "Data"
REQ = ("PySide6==6.8.3", "pyinstaller==6.13.0", "imageio-ffmpeg==0.6.0", "segno==1.6.6", "numpy==2.2.6")
TEST = "--self-test" in sys.argv
flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)

if __name__=="__main__" and FROZEN and sys.argv[1:]==["--vst-preflight"]:
    from vst_export import probe_child
    sys.exit(probe_child())


def build():
    import struct
    import venv
    if sys.platform != "win32" or struct.calcsize("P") != 8 or not (3,10) <= sys.version_info[:2] <= (3,13):
        raise RuntimeError("Для сборки нужен обычный Python 3.10–3.13 x64 под Windows. Рекомендуется 3.12.")
    src = Path(__file__).resolve()
    target = src.parent / SETUP
    if "--ci" not in sys.argv:
        print("Сборка для Windows x64. Пакеты из PyPI будут установлены во временную папку.")
        print("Файл сборки", target)
        if target.exists():
            print("После проверки он заменит предыдущую сборку с этим именем.")
        if input("Начать сборку и открыть мастер установки? [Y/N] ").strip().lower() not in ("y","д","yes","да"):
            return
    with tempfile.TemporaryDirectory(prefix="iw-build-", ignore_cleanup_errors=True) as root:
        root = Path(root)
        # Отдельное окружение. Установленный Python и библиотеки артиста не меняются.
        venv.EnvBuilder(with_pip=True).create(root / "env")
        py = str(root / "env" / "Scripts" / "python.exe")
        appfile = root / "studio.py"
        shutil.copyfile(src, appfile)
        for name in ("studio_logic.py", "nova_panel.py", "bandlink_core.py", "bandlink_panel.py", "studio_ui.py",
                     "rack_core.py","mix_panel.py","fl_inventory.py","offline_voice.py","studio_link.py","vst_export.py","live_panel.py","command_deck.py"):
            shutil.copyfile(src.with_name(name), root / name)
        def call(*args):
            try:
                subprocess.run(list(map(str, args)), cwd=root, check=True,timeout=840)
            except subprocess.CalledProcessError:
                log=root/"selftest-error.log"
                if log.is_file():
                    print(log.read_text(encoding="utf-8",errors="replace"))
                raise
        print("1/4  Подготовка зависимостей", flush=True)
        call(py, "-I", "-m", "pip", "--isolated", "install", "--index-url", "https://pypi.org/simple",
             "--only-binary=:all:", "--disable-pip-version-check", *REQ)
        call(sys.executable,"-I","-X","utf8","-u",src.parent.parent/"engine"/"build.py",root)
        call(sys.executable,"-I","-X","utf8","-u",src.parent.parent/"vst"/"build_vst.py",root)
        print("2/4  Проверка исходников", flush=True)
        call(py, "-I", appfile, "--self-test", "--build-icon")
        print("3/4  Упаковка приложения", flush=True)
        call(py, "-I", "-m", "PyInstaller", "--paths", root, "--onefile", "--windowed", "--noupx", "--noconfirm",
             "--add-data",str(root/"native")+";native", "--icon", root / "studio.ico", "--name", Path(SETUP).stem, "--collect-all", "imageio_ffmpeg", "--copy-metadata", "segno", "--exclude-module", "tkinter",
             "--exclude-module", "PySide6.QtWebEngineCore", "--exclude-module", "PySide6.QtWebEngineWidgets",
             appfile)
        built = root / "dist" / SETUP
        print("4/4  Проверка установщика", flush=True)
        call(built, "--self-test")
        with tempfile.NamedTemporaryFile(dir=src.parent, prefix=".iw-", suffix=".tmp", delete=False) as out:
            temp = Path(out.name)
            with built.open("rb") as data:
                shutil.copyfileobj(data, out)
        try:
            temp.replace(target)
        finally:
            temp.unlink(missing_ok=True)
    print("Готово", target, flush=True)
    if "--ci" not in sys.argv:
        subprocess.Popen([str(target)], cwd=target.parent)

if __name__ == "__main__" and not FROZEN and not TEST and "--run" not in sys.argv:
    try:
        build()
    except Exception as exc:
        traceback.print_exc()
        print("Сборка прервана. Проверь формат Python, доступ к PyPI и место на диске.", exc)
        if "--ci" not in sys.argv and sys.stdin and sys.stdin.isatty():
            input("Enter — закрыть ")
        sys.exit(1)
    sys.exit(0)

if TEST:
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PySide6.QtCore import (Qt, QUrl, QDate, QDateTime, QFile, QIODevice, QSaveFile, QLockFile,
    QProcess, QStandardPaths, QTimer, QBuffer, QByteArray, QRect, QThread, Signal, QSize)
from PySide6.QtGui import (QColor, QPainter, QLinearGradient, QPen, QFont, QFontMetrics, QPixmap,
    QImage, QImageReader, QIcon, QDesktopServices, QKeySequence, QShortcut, QTextCursor)
from PySide6.QtWidgets import (QApplication, QWidget, QMainWindow, QDialog, QLabel, QPushButton, QFrame,
    QHBoxLayout, QVBoxLayout, QGridLayout, QFormLayout, QStackedWidget, QLineEdit, QPlainTextEdit,
    QComboBox, QSpinBox, QSlider, QFileDialog, QInputDialog, QMessageBox, QListWidget,
    QListWidgetItem, QProgressBar, QScrollArea, QDateEdit, QDateTimeEdit, QSplitter, QSizePolicy,
    QAbstractItemView, QTableWidget, QTableWidgetItem, QHeaderView, QMenu)
from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput
import imageio_ffmpeg

if not FROZEN:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import studio_logic as core
from nova_panel import NovaPanel
import bandlink_core as bl
from bandlink_panel import BandPanel
import studio_ui as ui
from mix_panel import MixPanel
from command_deck import CommandDeck
from live_panel import LivePanel

STAGES = ["Идея","Аранжировка","Запись","Сведение","Мастеринг","Готов к релизу","На модерации","Выпущен"]
CHANNELS = ["Задача","Релиз",*bl.CHANNELS]
AUDIO = core.AUDIO
PALETTES = [
    ("Полярная ночь", "#161035","#7341cb","#93ebff"),
    ("Плёнка", "#2a0e1a","#cb432e","#ffd4a3"),
    ("Индиго", "#080f29","#2342ae","#d6d6ff"),
    ("Графит", "#07070a","#43434a","#e8ebf2")]
STYLE = ui.stylesheet()


def panel(gap=10,pad=16):
    w=QFrame()
    w.setObjectName("panel")
    return w,column(w,gap,pad)


def field_box(name,widget):
    layout=QVBoxLayout()
    layout.setSpacing(5)
    layout.addWidget(label(name,"field"))
    layout.addWidget(widget)
    widget.setAccessibleName(name)
    return layout


def brand():
    layout=QVBoxLayout()
    layout.setSpacing(0)
    layout.addWidget(label("IWEELEES","brand"))
    layout.addWidget(label("STUDIO","caption"))
    return layout


def uirow(*items):
    box=QHBoxLayout()
    box.setSpacing(9)
    for item in items:
        if item is None:
            box.addStretch()
        elif isinstance(item, QWidget):
            box.addWidget(item)
        else:
            box.addLayout(item)
    return box

def column(parent, gap=12, pad=0):
    box=QVBoxLayout(parent)
    box.setContentsMargins(pad,pad,pad,pad)
    box.setSpacing(gap)
    return box

def label(s, name="", wrap=False):
    w=QLabel()
    w.setTextFormat(Qt.TextFormat.PlainText)
    w.setText(s)
    w.setObjectName(name)
    w.setWordWrap(wrap)
    return w

def button(name, fn, style="", symbol="", tip=""):
    b=QPushButton(name)
    b.setObjectName(style)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.clicked.connect(lambda checked=False: fn())
    if symbol:
        ui.decorate(b,symbol,tip,19 if style=="nav" else 16)
    elif tip:
        b.setToolTip(tip)
    return b

def edit(placeholder=""):
    e=QLineEdit()
    e.setPlaceholderText(placeholder)
    e.setClearButtonEnabled(True)
    return e

def combo(seq):
    c=QComboBox()
    c.addItems(list(seq))
    return c

def slide(a,b,v):
    s=QSlider(Qt.Orientation.Horizontal)
    s.setRange(a,b)
    s.setValue(v)
    return s

def warn(w,msg):
    if TEST:
        raise AssertionError(str(msg))
    QMessageBox.warning(w,PRODUCT,str(msg))
def yes(w,msg):
    return QMessageBox.question(w,PRODUCT,str(msg),QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,
        QMessageBox.StandardButton.No)==QMessageBox.StandardButton.Yes

def openfile(path):
    if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
        raise OSError("Не удалось открыть файл или папку.")

def table(names):
    t=QTableWidget(0,len(names))
    t.setHorizontalHeaderLabels(names)
    t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    t.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    t.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    t.setShowGrid(False)
    t.setWordWrap(False)
    t.verticalHeader().hide()
    t.verticalHeader().setDefaultSectionSize(46)
    t.setMinimumHeight(106)
    t.setMouseTracking(True)
    t.setTabKeyNavigation(False)
    t.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    return t

def fill(t, rows):
    t.setRowCount(0)
    for pk,values in rows:
        r=t.rowCount()
        t.insertRow(r)
        for col,val in enumerate(values):
            item=QTableWidgetItem(str(val))
            item.setData(Qt.ItemDataRole.UserRole,pk)
            item.setToolTip(str(val))
            t.setItem(r,col,item)

def selected(t):
    return t.item(t.currentRow(),0).data(Qt.ItemDataRole.UserRole) if t.currentRow()>=0 else None

def read_photo(path):
    r=QImageReader(str(path))
    r.setAutoTransform(True)
    size=r.size()
    if size.isValid() and max(size.width(),size.height())>5000:
        r.setScaledSize(size.scaled(5000,5000,Qt.AspectRatioMode.KeepAspectRatio))
    img=r.read()
    if img.isNull():
        raise ValueError("Не удалось прочитать фото. Попробуй JPEG или PNG.")
    return img

def image_save(img,path,fmt="JPG"):
    dest=QSaveFile(str(path))
    if not dest.open(QIODevice.OpenModeFlag.WriteOnly) or not img.save(dest,fmt,96) or not dest.commit():
        raise OSError("Изображение не записано. Проверь папку и место на диске.")

def cover_art(n,title,index=0,img=None,zoom=100,dx=0,dy=0,shade=22,show=True,variant=0):
    canvas=QImage(n,n,QImage.Format.Format_RGB32)
    canvas.fill(QColor("#161035"))
    painter=QPainter(canvas)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    try:
        _,a,b,c=PALETTES[index]
        if img is None or img.isNull():
            grad=QLinearGradient(0,0,n,n)
            grad.setColorAt(0,QColor(b))
            grad.setColorAt(.64,QColor(a))
            grad.setColorAt(1,QColor(b))
            painter.fillRect(canvas.rect(),grad)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(c))
            painter.drawEllipse(int(.60*n),int(.13*n),int(.26*n),int(.26*n))
            for j in range(64):
                color=QColor(c)
                color.setAlpha(60+int(j*2.5))
                painter.setPen(QPen(color,max(.75,n/950)))
                pts=[]
                for i in range(161):
                    x=i/160
                    y=.26+j*.0071+.132*math.sin(x*6+j*.05+variant*.42)+.047*math.sin(x*13+j*.018+variant)
                    pts.append((int(x*n),int(y*n)))
                for p,q in zip(pts,pts[1:]):
                    painter.drawLine(*p,*q)
        else:
            size=max(1,int(min(img.width(),img.height())*100/zoom))
            x=int((img.width()-size)*(dx+100)/200)
            y=int((img.height()-size)*(dy+100)/200)
            painter.drawImage(canvas.rect(),img,QRect(x,y,size,size))
            tint=QColor(b)
            tint.setAlpha(round(shade*2.55))
            painter.fillRect(canvas.rect(),tint)
        if show:
            grad=QLinearGradient(0,n*.48,0,n)
            grad.setColorAt(0,QColor(3,2,14,0))
            grad.setColorAt(1,QColor(3,2,14,198))
            painter.fillRect(canvas.rect(),grad)
            painter.setPen(QColor("#fcfbff"))
            font=QFont("Segoe UI")
            font.setBold(True)
            font.setPixelSize(max(1,int(n*.032)))
            painter.setFont(font)
            painter.drawText(int(n*.07),int(n*.775),"I W E E L E E S")
            s=title.strip() or ARTIST
            font.setPixelSize(max(1,int(n*.114)))
            w=QFontMetrics(font).horizontalAdvance(s)
            if w>n*.86:
                font.setPixelSize(max(1,int(font.pixelSize()*.855*n/w)))
            painter.setFont(font)
            painter.drawText(int(n*.063),int(n*.912),s)
    finally:
        painter.end()
    return canvas

def clock(ms):
    seconds=max(0,ms//1000)
    return f"{seconds//60}:{seconds%60:02d}"

def fl_candidates():
    for key in ("ProgramW6432","ProgramFiles","ProgramFiles(x86)"):
        if os.environ.get(key):
            root=Path(os.environ[key])/"Image-Line"
            for p in sorted(root.glob("FL Studio*/FL64.exe"),reverse=True):
                if p.is_file():
                    return str(p)
    return ""

class Store:
    def __init__(self,home):
        self.home=Path(home)
        self.home.mkdir(parents=True,exist_ok=True)
        self.file=self.home/"studio.sqlite3"
        self.db=sqlite3.connect(self.file,timeout=5)
        self.db.row_factory=sqlite3.Row
        self.db.executescript("""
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
        """)
        self.band=bl.BandLinks(self.db)
    def rows(self,sql,*args):
        return self.db.execute(sql,args).fetchall()
    def one(self,sql,*args):
        return self.db.execute(sql,args).fetchone()
    def put(self,sql,*args):
        with self.db:
            return self.db.execute(sql,args).lastrowid
    def get(self,key,default=""):
        row=self.one("SELECT v FROM setting WHERE k=?",key)
        return row[0] if row else default
    def setting(self,key,value):
        self.put("INSERT OR REPLACE INTO setting(k,v) VALUES (?,?)",key,value)
    def add(self,title,flp=""):
        if not title.strip():
            raise ValueError("Укажи название проекта.")
        return self.put("INSERT INTO track(title,flp) VALUES(?,?)",title.strip(),flp)
    def snapshot(self):
        folder=self.home/"Backup"
        folder.mkdir(exist_ok=True)
        date=dt.date.today().isoformat()
        dest=folder/(date+".sqlite3")
        if not dest.exists():
            temp=folder/(date+".part")
            with closing(sqlite3.connect(temp)) as snap:
                self.db.backup(snap)
                if snap.execute("PRAGMA quick_check").fetchone()[0]!="ok":
                    raise ValueError("Не прошла проверка резервной копии.")
            temp.replace(dest)
        return dest
    def save_track(self,tid,d):
        old=self.one("SELECT lyrics,notes FROM track WHERE id=?",tid)
        if not old or not d["title"].strip():
            raise ValueError("Укажи название трека.")
        with self.db:
            if tuple(old)!=(d["lyrics"],d["notes"]) and any(old):
                last=self.one("SELECT id FROM revision WHERE tid=? AND saved>=datetime('now','-4 minutes')",tid)
                if not last:
                    self.db.execute("INSERT INTO revision(tid,lyrics,notes) VALUES(?,?,?)",(tid,*old))
            self.db.execute("""UPDATE track SET title=:title,stage=:stage,bpm=:bpm,ton=:ton,genre=:genre,
                 lyrics=:lyrics,notes=:notes,isrc=:isrc,pub=:pub,updated=CURRENT_TIMESTAMP WHERE id=:id""",
                 dict(d,id=tid))
    def backup(self,dest,tid=None):
        files={}
        skipped=[]
        if tid:
            track=self.one("SELECT * FROM track WHERE id=?",tid)
            for k in ("flp","cover"):
                if track[k]:
                    files[k+"/"+Path(track[k]).name]=Path(track[k])
            for r in self.rows("SELECT * FROM audio WHERE tid=?",tid):
                files["audio/"+str(r["id"])+"_"+Path(r["path"]).name]=Path(r["path"])
        with tempfile.TemporaryDirectory() as temp:
            with zipfile.ZipFile(dest,"x",allowZip64=True) as z:
                if tid:
                    z.writestr("track.json",json.dumps(dict(track),ensure_ascii=False,indent=2))
                    z.writestr("lyrics.txt",track["lyrics"])
                    mix=self.get(f"mix.5.{tid}")
                    if mix:
                        z.writestr("mix/settings.json",mix)
                        for j,file in enumerate(json.loads(mix).get("sources",[])):
                            if file: files["mix/"+str(j)+"_"+Path(file).name]=Path(file)
                    z.writestr("bandlink.json",json.dumps(self.band.archive(tid),ensure_ascii=False,indent=2))
                    for name,p in files.items():
                        if p.is_file() and p.resolve()!=Path(dest).resolve():
                            z.write(p,name)
                        else:
                            skipped.append(name)
                else:
                    bak=Path(temp)/"studio.sqlite3"
                    with closing(sqlite3.connect(bak)) as copy:
                        self.db.backup(copy)
                    z.write(bak,bak.name)
                    logo=self.home/"studio-logo.png"
                    if logo.is_file():
                        z.write(logo,logo.name)
                    for p in (self.home/"Covers").glob("*.jpg"):
                        if p.is_file():
                            z.write(p,"Covers/"+p.name)
                root=self.home/"Mixes"
                for p in ((root/str(tid)) if tid else root).glob("*/**/*"):
                    if p.is_file() and not p.is_symlink() and p.suffix.lower() in (".wav",".nvr") and not p.name.startswith(("Listen-","Difference-","Source.")):
                        z.write(p,"Mixes/"+p.relative_to(root).as_posix())
                z.writestr("README.txt","IWEELEES STUDIO "+VERSION+"\n"+
                    ("Проект без внешних сэмплов FL Studio. Пропущено " + str(skipped) if tid else
                     "База и обложки. Аудио и FLP хранятся по исходным путям. Закрой программу перед восстановлением."))
        return skipped

def parse_csv(data):
    try:
        s=data.decode("utf-8-sig")
    except UnicodeDecodeError:
        s=data.decode("cp1251")
    if not s.strip():
        raise ValueError("Пустой отчёт.")
    header=s.splitlines()[0]
    sep=max([";","\t",","],key=header.count)
    r=csv.DictReader(io.StringIO(s),delimiter=sep)
    aliases=[("период","месяц","period","month"),("трек","название","track","title","track title"),
             ("площадка","магазин","store","platform","service"),("прослушивания","plays","streams","quantity"),
             ("сумма","доход","amount","royalty","royalties","revenue"),("валюта","currency")]
    cols=[next((k for k in (r.fieldnames or []) if k.strip().lower() in names),None) for names in aliases]
    if not all(cols) or len(set(r.fieldnames))!=len(r.fieldnames):
        raise ValueError("Не распознаны столбцы. Скачай шаблон и перенеси данные в него.")
    values={}
    for i,row in enumerate(r,2):
        if not any(row.values()):
            continue
        try:
            if None in row:
                raise ValueError
            period,title,platform,plays,money,curr=[(row[k] or "").strip() for k in cols]
            curr=curr.upper()
            money=Decimal(money.replace(" ","").replace("\xa0","").replace(",","."))
            plays=int(plays.replace(" ","").replace("\xa0",""))
            if not all((period,title,platform)) or not curr.isalpha() or len(curr)!=3 or not money.is_finite():
                raise ValueError
            if not (0<=plays<10**15) or abs(money)>10**15 or not -15 <= money.as_tuple().exponent <= 15:
                raise ValueError
        except (ValueError,InvalidOperation,TypeError):
            raise ValueError("Ошибка в строке "+str(i)+". Укажи целые прослушивания, сумму и код валюты из трёх букв.")
        key=(period,title,platform,curr)
        n,cost=values.get(key,(0,Decimal(0)))
        values[key]=(n+plays,cost+money)
    if not values:
        raise ValueError("В отчёте нет данных.")
    return sorted((p,t,f,n,str(c.normalize()),k) for (p,t,f,k),(n,c) in values.items())

def import_csv(store,rows):
    batch=hashlib.sha256(json.dumps(rows,ensure_ascii=False).encode("utf-8")).hexdigest()
    if store.one("SELECT id FROM report WHERE batch=?",batch):
        return False
    with store.db:
        store.db.executemany("INSERT INTO report(batch,period,title,platform,plays,amount,currency) VALUES(?,?,?,?,?,?,?)",
                             [(batch,*row) for row in rows])
    return True

def clip_args(exe,cover,audio,out,start,length):
    return [str(exe),"-hide_banner","-nostdin","-loglevel","error","-n","-loop","1","-framerate","25",
            "-i",str(cover),"-ss",str(start),"-t",str(length),"-i",str(audio),
            "-map","0:v:0","-map","1:a:0","-t",str(length),"-vf",
            "scale=1080:1080,pad=1080:1920:0:420:color=0x101018,setsar=1,format=yuv420p",
            "-c:v","libx264","-tune","stillimage","-preset","veryfast","-crf","19","-c:a","aac",
            "-b:a","192k","-movflags","+faststart","-shortest",str(out)]

class Finder(QThread):
    ready=Signal(list)
    failed=Signal(str)
    def __init__(self,path,parent):
        super().__init__(parent)
        self.path=Path(path)
    def run(self):
        try:
            found=[]
            for root,dirs,files in os.walk(self.path,followlinks=False):
                if self.isInterruptionRequested():
                    return
                dirs[:]=[d for d in dirs if d.lower() not in {"backup",".git","__pycache__"} and not Path(root,d).is_symlink()]
                found.extend(str(Path(root,s)) for s in files if s.lower().endswith(".flp"))
                if len(found)>5000:
                    raise RuntimeError("Слишком большая папка. Выбери отдельный каталог проектов.")
            self.ready.emit(sorted(found))
        except Exception as err:
            self.failed.emit(str(err))

class ExportFinder(QThread):
    def __init__(self,tid,flp,linked,folder,parent):
        super().__init__(parent)
        self.tid,self.flp,self.linked,self.folder=tid,flp,linked,folder
        self.results=[]
        self.failure=""

    def run(self):
        try:
            self.results=core.exports(self.flp,self.linked,self.folder)
        except (OSError,ValueError) as exc:
            self.failure=str(exc)


class Studio(QMainWindow):
    def __init__(self,store):
        super().__init__()
        self.s=store
        self.tid=None
        self.loading=False
        self.dirty=False
        self.photo=None
        self.variant=0
        self.finder=None
        self.video=None
        self.export_scan=None
        self.meter=None
        self.meter_cache={}
        self.setWindowTitle(PRODUCT+"   /   "+VERSION)
        self.resize(1440,900)
        self.setMinimumSize(920,620)
        self.theme=self.s.get("accent")
        if self.theme not in ui.THEMES:
            self.theme=next(iter(ui.THEMES))
        self.logo_file=self.s.home/"studio-logo.png"
        root=QWidget()
        self.setCentralWidget(root)
        base=column(root,0)
        shell=QHBoxLayout()
        shell.setSpacing(0)
        base.addLayout(shell,1)
        self.side=QFrame()
        self.side.setObjectName("side")
        shell.addWidget(self.side)
        self.rail=column(self.side,4,15)
        self.logo=label("")
        self.logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.logo.setFixedSize(44,44)
        self.rail.addLayout(uirow(self.logo,brand(),None))
        body=QWidget()
        shell.addWidget(body,1)
        self.work=column(body,18,26)
        self.head=label("","h1")
        self.current=button("",self.switch_project,"flat","track","Выбрать другой проект  ·  Ctrl+F")
        self.current.setMaximumWidth(252)
        self.status=label("Локально","muted")
        self.status.setToolTip("Проекты и заметки хранятся на компьютере")
        self.create_btn=button("Новый проект",self.new_track,"main","plus","Создать проект  ·  Ctrl+N")
        self.work.addLayout(uirow(self.head,None,self.current,self.status,self.create_btn))
        self.stack=QStackedWidget()
        self.work.addWidget(self.stack,1)
        self.nav=[]
        self.groups=[]
        self.names=["Пульт студии","Проект","Аудио","Обложка","Сниппет","План","FreshTunes","BandLink","Nova AI","Настройки","Сведение","FL Studio"]
        builders=[self.home_ui,self.track_ui,self.music_ui,self.cover_ui,self.video_ui,self.plan_ui,
                  self.report_ui,self.band_ui,self.nova_ui,self.options_ui,self.mix_ui,self.live_ui]
        for i,fn in enumerate(builders):
            if i in (0,5,8):
                self.rail.addSpacing(8)
                item=label({0:"СТУДИЯ",5:"РЕЛИЗ",8:"ПОМОЩНИК"}[i],"section")
                self.groups.append(item)
                self.rail.addWidget(item)
            if i==9:
                self.rail.addStretch()
            nav=button(self.names[i],lambda k=i:self.goto(k),"nav",ui.NAV[i])
            nav.setCheckable(True)
            self.rail.addWidget(nav)
            self.nav.append(nav)
            page=QWidget()
            v=column(page,14)
            fn(v)
            viewport=QScrollArea()
            viewport.setWidgetResizable(True)
            viewport.setWidget(page)
            viewport.setFrameShape(QFrame.Shape.NoFrame)
            self.stack.addWidget(viewport)
        self.rail.removeWidget(self.nav[10])
        self.rail.insertWidget(self.rail.indexOf(self.nav[2])+1,self.nav[10])
        self.rail.removeWidget(self.nav[11])
        self.rail.insertWidget(self.rail.indexOf(self.nav[10])+1,self.nav[11])
        self.player_ui(base)
        self.deck=CommandDeck(self,sys.modules[__name__])
        self.nova_panel.commands=self.deck.receive
        self.sync_logo()
        self.set_accent(self.theme)
        self.adapt()
        self.newshortcut=QShortcut(QKeySequence("Ctrl+N"),self)
        self.newshortcut.activated.connect(self.new_track)
        self.auto=QTimer(self)
        self.auto.setInterval(700)
        self.auto.setSingleShot(True)
        self.auto.timeout.connect(self.save)
        self.reminder=QTimer(self)
        self.reminder.setInterval(60000)
        self.reminder.timeout.connect(self.due_check)
        self.reminder.start()
        self.shortcut=QShortcut(QKeySequence("Ctrl+S"),self)
        self.shortcut.activated.connect(self.save_active)
        self.findshortcut=QShortcut(QKeySequence("Ctrl+F"),self)
        self.findshortcut.activated.connect(self.find)
        self.search.textChanged.connect(self.refresh_home)
        self.archive.toggled.connect(self.refresh_home)
        latest=self.s.one("SELECT id FROM track WHERE archived=0 ORDER BY updated DESC,id DESC LIMIT 1")
        self.load_track(latest[0] if latest else None)
        self.goto(0)
        self.due_check()

    def adapt(self):
        narrow=self.width()<1140
        low=self.height()<785
        self.side.setFixedWidth(178 if narrow else 214)
        if self.logo.width()!=(35 if narrow else 44):
            self.logo.setFixedSize(35 if narrow else 44,35 if narrow else 44)
            self.sync_logo()
        pad=10 if narrow or low else 16
        self.rail.setContentsMargins(pad,pad+3,pad,pad)
        self.rail.setSpacing(1 if low else 4)
        for item in self.nav:
            item.setFixedHeight(32 if low else 38)
            item.setStyleSheet("padding:5px 9px" if low else "")
        for g in self.groups:
            g.setVisible(not low)
        margin=15 if narrow or low else 28
        self.work.setContentsMargins(margin,margin-4,margin,margin-4)
        self.work.setSpacing(12 if low else 18)
        self.current.setMaximumWidth(155 if narrow else 252)
        self.show_current(self.title.text())
        self.current.setVisible(bool(self.tid) and self.stack.currentIndex()!=0)
        self.playname.setFixedWidth(146 if narrow else 215)
        self.hero.layout().setContentsMargins(18 if low else 24,14 if low else 23,20,14 if low else 23)
        self.hero.layout().setSpacing(6 if low else 9)
        self.hero.setMinimumHeight(171 if low else 208)
        self.hero.setMaximumHeight(183 if low else 242)
        self.library.verticalHeader().setDefaultSectionSize(47 if low else 59)
        self.session_size()
        self.main_info.setMaximumWidth(round(self.width()*.4))
        self.writing.setHandleWidth(16 if narrow else 22)
        self.main_title.setMaximumWidth(round(self.width()*.418))
        self.project_hint.setVisible(not narrow)
        self.create_btn.setVisible(self.stack.currentIndex()!=0 or self.welcome.isHidden())

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,"playname"):
            self.adapt()

    def switch_project(self):
        self.find()
        if self.stack.currentIndex()==0:
            self.search.clear()
            self.archive.setChecked(False)

    def show_current(self,name):
        self.current.setText(self.current.fontMetrics().elidedText(name,Qt.TextElideMode.ElideRight,
            self.current.maximumWidth()-46).replace("&","&&"))
        self.current.setToolTip(name+"  ·  Выбрать другой проект  ·  Ctrl+F")

    def live_ui(self,v):
        self.live=LivePanel(self,sys.modules[__name__])
        v.addWidget(self.live)

    def mix_ui(self,v):
        self.mix=MixPanel(self,sys.modules[__name__])
        v.addWidget(self.mix)

    def goto(self,i):
        self.nav[self.stack.currentIndex()].setChecked(True)
        if i in (1,3,4,10) and self.tid is None:
            if not self.new_track():
                return
        if not self.save():
            return
        if i==0:
            self.refresh_home()
        elif i==2:
            self.refresh_music()
        elif i==3:
            self.preview_cover()
        elif i==4:
            self.refresh_clip()
        elif i==5:
            self.refresh_plan()
        elif i==6:
            self.refresh_report()
        elif i==7:
            self.band_panel.bind(self.tid)
        elif i==10:
            self.mix.refill()
        elif i==11:
            self.live.sync()
        if i==8 and not TEST:
            self.nova_panel.probe()
        self.head.setText(self.names[i])
        self.stack.setCurrentIndex(i)
        self.create_btn.setVisible(i!=0 or self.welcome.isHidden())
        self.current.setVisible(bool(self.tid) and i!=0)
        if not self.dirty:
            self.status.setText("Локально")
        for j,b in enumerate(self.nav):
            b.setChecked(i==j)

    def find(self):
        self.goto(0)
        if self.stack.currentIndex()!=0:
            return
        self.toolbar.show()
        self.search.setFocus()
        self.search.selectAll()

    def home_ui(self,v):
        self.hero=ui.Banner()
        h=column(self.hero,8,24)
        self.hero_tag=label("","kicker")
        self.main_title=ui.ShortLabel("display")
        self.main_info=ui.ShortLabel("sub")
        self.quick=button("Открыть проект",lambda:self.open_selection(1),"main","arrow")
        self.listen_btn=button("Аудио",lambda:self.open_selection(2),"","audio")
        self.mix_btn=button("Свести",lambda:self.open_selection(10),"","mix")
        self.new_flp=button("Выбрать FLP",self.attach_new,"","folder")
        h.addStretch()
        h.addWidget(self.hero_tag)
        h.addWidget(self.main_title)
        h.addWidget(self.main_info)
        h.addSpacing(9)
        h.addLayout(uirow(self.quick,self.listen_btn,self.mix_btn,self.new_flp,None))
        h.addStretch()
        v.addWidget(self.hero)
        self.toolbar=QWidget()
        actions=column(self.toolbar,0)
        self.search=edit("Трек, текст или заметка     Ctrl+F")
        self.search.setObjectName("search")
        self.search.setToolTip("Название, жанр, текст, заметки, ISRC или путь к FLP")
        self.search.addAction(ui.icon("search"),QLineEdit.ActionPosition.LeadingPosition)
        self.search.returnPressed.connect(self.open_search_result)
        self.search.setAccessibleName("Поиск по проектам")
        self.search.setMaximumWidth(445)
        self.archive=button("Архив",lambda:None,"","archive","Показать только архивные проекты")
        self.archive.setCheckable(True)
        self.count=label("0","count")
        self.project_heading=label("Проекты","h2")
        imports=button("Импорт",lambda:None,"menu","import")
        menu=QMenu(imports)
        for sym,title,fn in (("track","Файл FL Studio (.flp)",self.attach_new),
                             ("folder","Папка проектов FL Studio",self.scan),
                             ("list","Список названий",self.seed)):
            menu.addAction(ui.icon(sym),title).triggered.connect(lambda checked=False,f=fn:f())
        imports.setMenu(menu)
        actions.addLayout(uirow(self.project_heading,self.count,None,self.search,self.archive,imports))
        v.addWidget(self.toolbar)
        self.deck_area=QWidget()
        desk=QHBoxLayout(self.deck_area)
        desk.setSpacing(16)
        desk.setContentsMargins(0,0,0,0)
        v.addWidget(self.deck_area,1)
        left=QVBoxLayout()
        left.setSpacing(10)
        desk.addLayout(left,1)
        self.library=table(["Трек","Этап","BPM","Аудио","Релиз"])
        self.library.setObjectName("records")
        self.library.setIconSize(QSize(38,38))
        self.stage_marks=[ui.dot(i) for i in range(len(STAGES))]
        for col,width in [(1,164),(2,76),(3,77),(4,122)]:
            self.library.horizontalHeader().setSectionResizeMode(col,QHeaderView.ResizeMode.Fixed)
            self.library.setColumnWidth(col,width)
        self.library.verticalHeader().setDefaultSectionSize(59)
        self.library.itemActivated.connect(lambda item:self.pick_project())
        self.library.itemSelectionChanged.connect(self.selection_changed)
        left.addWidget(self.library,1)
        self.nothing,empty=panel(12,24)
        empty.addStretch()
        self.empty_title=label("","h2")
        self.empty_hint=label("","muted",True)
        self.empty_action=button("Сбросить поиск",self.clear_filter,"","search")
        for w in (self.empty_title,self.empty_hint,self.empty_action):
            empty.addWidget(w,0,Qt.AlignmentFlag.AlignHCenter)
        empty.addStretch()
        left.addWidget(self.nothing,1)
        self.welcome=QWidget()
        first=column(self.welcome,15)
        first.addWidget(label("С чего начнём","h2"))
        starts=QHBoxLayout()
        starts.setSpacing(14)
        for title,desc,sym,command,fn in (
            ("Из FL Studio","Подключи папку с проектами FLP и выбери, что добавить.","folder","Выбрать папку",self.scan),
            ("Из списка треков","Вставь названия песен. У каждого трека будет свой проект.","list","Вставить список",self.seed),
            ("С помощью Nova","Разбери текст песни или попробуй голосовые команды по F8.","nova","Открыть Nova",lambda:self.goto(8))):
            card,p=panel(11,18)
            pic=label("")
            pic.setPixmap(ui.icon(sym,"#c6adff").pixmap(29,29))
            p.addWidget(pic)
            p.addSpacing(4)
            p.addWidget(label(title,"h2",True))
            p.addWidget(label(desc,"sub",True))
            p.addWidget(ui.IntroArt(sym),1)
            p.addWidget(button(command,fn,"pill","arrow"))
            starts.addWidget(card,1)
        first.addLayout(starts,1)
        left.addWidget(self.welcome,1)
        self.project_footer=QWidget()
        self.project_hint=label("Enter  ·  открыть","muted")
        self.open_project=button("Открыть",self.pick_project,"ghost","arrow")
        self.archive_project=button("В архив",self.toggle_archive,"ghost","archive")
        self.pin=button("Закрепить",self.toggle_pin,"ghost","pin")
        column(self.project_footer).addLayout(uirow(self.project_hint,None,self.pin,self.archive_project,self.open_project))
        left.addWidget(self.project_footer)
        self.session,side=panel(9,16)
        self.session.setFixedWidth(282)
        self.session_name=ui.ShortLabel("h2")
        side.addWidget(label("РАБОТА НАД ТРЕКОМ","kicker"))
        side.addWidget(self.session_name)
        self.progress_line=ui.SessionProgress()
        self.readiness=ui.ShortLabel()
        side.addWidget(self.progress_line)
        side.addWidget(self.readiness)
        self.steps=[]
        for title,sym,page in (("Проект FL Studio","live",11),("Версии аудио","audio",2),
                               ("Обложка","art",3),("Страница релиза","link",7)):
            jump=button(title,lambda n=page:self.open_selection(n),"pill",sym)
            self.steps.append((jump,title))
            side.addWidget(jump)
        side.addStretch()
        side.addWidget(label("ДАЛЬШЕ ПО ПЛАНУ","kicker"))
        self.plan_card=button("Создать задачу",self.open_next,"planCard","plan")
        self.next_task=ui.ShortLabel("sub")
        side.addWidget(self.next_task)
        side.addWidget(self.plan_card)
        desk.addWidget(self.session)
        self.due=ui.ShortLabel()
        self.due_line=QWidget()
        line=uirow(button("План",lambda:self.goto(5),"flat","plan"),self.due)
        line.setContentsMargins(0,0,0,0)
        line.setStretch(1,1)
        self.due_line.setLayout(line)
        v.addWidget(self.due_line)
        self._covers={}
        self._art_path=None
        self._pins=set(json.loads(self.s.get("pinned_tracks","[]")))

    def toggle_pin(self):
        key=selected(self.library)
        if not key: return
        self._pins.symmetric_difference_update({key})
        self.s.setting("pinned_tracks",json.dumps(sorted(self._pins)))
        self.refresh_home()
        for i in range(self.library.rowCount()):
            if self.library.item(i,0).data(Qt.ItemDataRole.UserRole)==key:
                self.library.selectRow(i)
                break

    def open_next(self):
        e=self.s.one("SELECT * FROM event WHERE done=0 ORDER BY due,id LIMIT 1")
        if not self.save(): return
        if e and self.tid!=e["tid"]: self.load_track(e["tid"])
        self.goto(5)
        if e:
            for i in range(self.events.rowCount()):
                if self.events.item(i,0).data(Qt.ItemDataRole.UserRole)==e["id"]:
                    self.events.selectRow(i)
                    return
        else: self.new_event()

    def session_size(self):
        show=self.width()>=1190 and self.height()>=810 and self.welcome.isHidden()
        self.session.setVisible(show)
        self.due_line.setVisible(not show)

    def clear_filter(self):
        if self.search.text():
            self.search.clear()
        else:
            self.archive.toggle()
        self.search.setFocus()

    def open_search_result(self):
        if self.library.rowCount():
            if not selected(self.library):
                self.library.selectRow(0)
            self.pick_project()

    def open_selection(self,page):
        key=selected(self.library) or self.tid
        if key and key!=self.tid:
            if not self.save():
                return
            self.load_track(key)
        if page==2:
            self.only.setChecked(True)
        if page==11: self.live.tabs.setCurrentIndex(0)
        self.goto(page)

    def selection_changed(self):
        key=selected(self.library)
        row=self.home_rows.get(key) if key else self.song()
        for b in (self.open_project,self.pin,self.archive_project): b.setEnabled(bool(key))
        self.pin.setText("Открепить" if key in self._pins else "Закрепить")
        self.hero_tag.setText(("АРХИВ" if row["archived"] else "ТЕКУЩИЙ ТРЕК" if row["id"]==self.tid
                               else "ВЫБРАННЫЙ ТРЕК") if row else "IWEELEES    /    STUDIO")
        self.main_title.setText(row["title"] if row else "Твой первый трек")
        if row:
            parts=[STAGES[row["stage"]],row["genre"],str(row["bpm"])+" BPM" if row["bpm"] else "",row["ton"]]
            self.main_info.setText("   ·   ".join(filter(None,parts)))
            n=self.s.one("SELECT count(*) FROM audio WHERE tid=?",row["id"])[0]
            marks=[row["flp"],n,row["cover"],self.s.band.url(row["id"],"VK")]
            self.session_name.setText(row["title"])
            self.progress_line.set_steps(marks)
            done=sum(bool(x) for x in marks)
            self.readiness.setText(f"Заполнено {done} из 4"+("   ·   "+row["pub"] if row["pub"] else ""))
            for (jump,title),value in zip(self.steps,marks):
                jump.setText(title+("    "+str(n) if title=="Версии аудио" else ("    ✓" if value else "    +")))
                jump.setToolTip(str(value or "Добавить")+"  ·  "+title)
                jump.show()
        else:
            self.main_info.setText("Создай проект или открой файл FL Studio.")
            self.session_name.setText("Проект не выбран")
            self.progress_line.set_steps((False,)*4)
            self.readiness.setText("")
            for jump,_ in self.steps: jump.hide()
        self.quick.setText(("Продолжить" if row["id"]==self.tid else "Открыть проект") if row else "Создать трек")
        self.listen_btn.setVisible(bool(row))
        self.mix_btn.setVisible(bool(row))
        self.new_flp.setVisible(not row)
        path=row["cover"] if row else ""
        if self._art_path!=path:
            self._art_path=path
            self.hero.set_cover(path)

    def refresh_home(self,*args):
        text=self.search.text().strip().casefold()
        archived=self.archive.isChecked()
        rows=self.s.rows("""SELECT t.*,(SELECT count(*) FROM audio WHERE tid=t.id) as n
                       FROM track t WHERE archived=? ORDER BY updated DESC,id DESC""",int(archived))
        first=not rows and not archived and not self.s.one("SELECT 1 FROM track LIMIT 1")
        rows=[r for r in rows if text in " ".join(r[k] for k in ("title","genre","lyrics","notes","flp","isrc")).casefold()]
        rows.sort(key=lambda r:r["id"] not in self._pins)
        self.home_rows={r["id"]:r for r in rows}
        self.library.blockSignals(True)
        fill(self.library,[(r["id"],[r["title"],STAGES[r["stage"]],r["bpm"] or "—",r["n"] or "—",r["pub"] or "—"]) for r in rows])
        covers={}
        for i,row in enumerate(rows):
            shade=row["id"]%6
            if shade not in covers:
                covers[shade]=QIcon(ui.sleeve(shade))
            item=self.library.item(i,0)
            if row["id"] in self._pins: item.setText("★   "+row["title"])
            icon=covers[shade]
            if row["cover"] and i<100:
                path=row["cover"]
                if path not in self._covers:
                    read=QImageReader(path)
                    if read.canRead():
                        read.setScaledSize(QSize(84,84))
                        self._covers[path]=QIcon(QPixmap.fromImage(read.read()))
                icon=self._covers.get(path,icon)
            item.setIcon(icon)
            font=item.font()
            font.setWeight(QFont.Weight.DemiBold)
            item.setFont(font)
            self.library.item(i,1).setIcon(self.stage_marks[row["stage"]])
            if row["id"]==self.tid:
                self.library.selectRow(i)
        if rows and selected(self.library) is None: self.library.selectRow(0)
        self.library.blockSignals(False)
        self.count.setText(str(len(rows)))
        self.project_heading.setText("Архив" if archived else "Проекты")
        self.archive.setText("К проектам" if archived else "Архив")
        self.archive.setToolTip("Вернуться к активным проектам" if archived else "Показать архивные проекты")
        self.archive_project.setText("Восстановить" if archived else "В архив")
        self.toolbar.setVisible(not first or self.search.hasFocus() or bool(text))
        self.welcome.setVisible(first)
        self.session_size()
        self.create_btn.setVisible(self.stack.currentIndex()!=0 or not first)
        self.nothing.setVisible(not first and not rows)
        self.library.setVisible(bool(rows))
        self.project_footer.setVisible(bool(rows))
        if not rows:
            self.empty_title.setText("Совпадений нет" if text else "Архив пуст" if archived else "Все проекты в архиве")
            self.empty_hint.setText("Попробуй другое название или фразу из текста." if text else
                                    "Здесь будут храниться отложенные треки." if archived else "Открой архив, чтобы вернуть трек.")
            self.empty_action.setText("Очистить поиск" if text else "К проектам" if archived else "Показать архив")
        self.selection_changed()
        self.due_check()

    def song(self):
        return self.s.one("SELECT * FROM track WHERE id=?",self.tid)
    def new_track(self,flp=""):
        if not self.save():
            return False
        name,ok=QInputDialog.getText(self,"Новый проект","Название трека",text=Path(flp).stem if flp else "")
        if not ok or not name.strip():
            return False
        self.archive.setChecked(False)
        self.search.clear()
        self.load_track(self.s.add(name,flp))
        self.goto(1)
        return True
    def seed(self):
        raw,ok=QInputDialog.getMultiLineText(self,"Из моих песен","Вставь названия, каждое с новой строки.")
        if not ok:
            return
        known={r[0].casefold() for r in self.s.rows("SELECT title FROM track")}
        names=[]
        for line in raw.splitlines():
            name=line.strip()
            if len(name)>180:
                return warn(self,"Название трека может содержать до 180 символов.")
            if name and name.casefold() not in known:
                known.add(name.casefold())
                names.append((name,))
        if not names:
            return warn(self,"В списке нет новых названий.")
        if yes(self,f"Добавить новые проекты ({len(names)}) без аудио и текста?"):
            with self.s.db:
                self.s.db.executemany("INSERT INTO track(title) VALUES(?)",names)
            self.archive.setChecked(False)
            self.search.clear()
            if not self.tid:
                self.load_track(self.s.one("SELECT MAX(id) FROM track")[0])
            self.goto(0)
    def pick_project(self):
        k=selected(self.library)
        if not k:
            return warn(self,"Выбери проект в списке.")
        if self.save():
            self.load_track(k)
            self.goto(1)
    def toggle_archive(self):
        k=selected(self.library)
        if not k or not self.save():
            return
        self.s.put("UPDATE track SET archived=1-archived WHERE id=?",k)
        if k==self.tid or not self.tid:
            active=self.s.one("SELECT id FROM track WHERE archived=0 ORDER BY updated DESC,id DESC LIMIT 1")
            self.load_track(active[0] if active else None)
        self.refresh_home()

    def track_ui(self,v):
        self.title=edit("Название")
        self.title.setMaxLength(180)
        self.stage=combo(STAGES)
        self.bpm=QSpinBox()
        self.bpm.setRange(0,400)
        self.bpm.setSpecialValueText("—")
        self.ton=edit("Тональность")
        self.genre=edit("Жанр")
        self.isrc=edit("ISRC")
        self.pub=edit("Дата ГГГГ-ММ-ДД")
        self.pub.setMaxLength(10)
        self.flname=ui.ShortLabel()
        self.notes=QPlainTextEdit()
        self.notes.setPlaceholderText("Идеи, задачи по сведению, заметки по записи…")
        self.lyrics=QPlainTextEdit()
        self.lyrics.setPlaceholderText("Текст трека…")
        self.lyrics.setObjectName("lyrics")
        self.lyrics.setAccessibleName("Текст песни")
        self.notes.setAccessibleName("Заметки")
        self.lyrics.setTabChangesFocus(True)
        self.notes.setTabChangesFocus(True)
        self.meta,top=panel(12,16)
        line=QHBoxLayout()
        line.setSpacing(10)
        line.addLayout(field_box("Название трека",self.title),5)
        line.addLayout(field_box("Этап",self.stage),3)
        line.addLayout(field_box("BPM",self.bpm),1)
        self.bpm.setMinimumWidth(84)
        top.addLayout(line)
        self.pub.setPlaceholderText("ГГГГ-ММ-ДД")
        self.pub.setToolTip("Дата в формате ГГГГ-ММ-ДД. Например, 2027-01-31")
        self.ton.setPlaceholderText("Например, Am")
        self.isrc.setPlaceholderText("Код записи")
        self.genre.setPlaceholderText("Стиль трека")
        top.addLayout(uirow(field_box("Жанр",self.genre),field_box("Тональность",self.ton),
                            field_box("ISRC",self.isrc),field_box("Дата релиза",self.pub)))
        self.link_flp=button("Привязать FLP",self.attach,"","link")
        self.look_flp=button("Найти экспорты",self.search_exports,"","search")
        self.launch_flp=button("Открыть в FL Studio",self.open_fl,"","external")
        top.addLayout(uirow(self.flname,self.link_flp,self.look_flp,self.launch_flp))
        v.addWidget(self.meta)
        self.focus_btn=button("Только текст",self.focus_lyrics,"flat","expand","Развернуть текст песни  ·  F6")
        self.focus_btn.setCheckable(True)
        self.focus_key=QShortcut(QKeySequence("F6"),self)
        self.focus_key.activated.connect(lambda:self.focus_btn.click() if self.stack.currentIndex()==1 else None)
        words=QWidget()
        left=column(words,8)
        self.lyric_count=label("","muted")
        self.lyrics.textChanged.connect(self.count_lines)
        left.addLayout(uirow(label("Текст песни","h2"),self.lyric_count,None,self.focus_btn))
        left.addWidget(self.lyrics,1)
        self.note_area=QWidget()
        right=column(self.note_area,8)
        right.addLayout(uirow(label("Заметки","h2"),None,button("Nova AI",lambda:self.goto(8),"flat","nova")))
        right.addWidget(self.notes,1)
        self.writing=QSplitter(Qt.Orientation.Horizontal)
        self.writing.setChildrenCollapsible(False)
        self.writing.addWidget(words)
        self.writing.addWidget(self.note_area)
        self.writing.setSizes([640,390])
        self.writing.setMinimumHeight(158)
        v.addWidget(self.writing,1)
        v.addLayout(uirow(button("История",self.history,"","time"),button("Добавить аудио",self.add_audio,"","audio"),
                          button("Экспорт ZIP",lambda:self.backup(True),"","archive"),None,
                          button("BandLink",lambda:self.goto(7),"","link"),
                          button("Сохранить",self.save,"main","save","Сохранить проект  ·  Ctrl+S")))
        for obj in (self.title,self.ton,self.genre,self.isrc,self.pub,self.lyrics,self.notes):
            obj.textChanged.connect(self.mark)
        self.bpm.valueChanged.connect(self.mark)
        self.stage.currentIndexChanged.connect(self.mark)

    def count_lines(self):
        self.lyric_count.setText("Строк  ·  "+str(self.lyrics.blockCount()) if not self.lyrics.document().isEmpty() else "")

    def focus_lyrics(self):
        active=self.focus_btn.isChecked()
        self.meta.setVisible(not active)
        self.note_area.setVisible(not active)
        self.focus_btn.setText("Вернуть поля" if active else "Только текст")
        self.focus_btn.setToolTip(("Показать поля и заметки" if active else "Развернуть текст песни")+"  ·  F6")
        self.lyrics.setFocus()

    def fl_state(self,path):
        self.flname.setText(Path(path).name if path else "Файл FL Studio не выбран")
        self.flname.setToolTip(path or "Привяжи FLP, чтобы искать экспорты рядом с проектом")
        self.link_flp.setText("Сменить FLP" if path else "Привязать FLP")
        self.look_flp.setEnabled(bool(path))
        self.launch_flp.setEnabled(bool(path))

    def mark(self,*_):
        if self.loading or not self.tid:
            return
        self.dirty=True
        self.status.setText("Изменения…")
        self.auto.start()

    def load_track(self,tid):
        self.auto.stop()
        self.loading=True
        if self.tid!=tid and self.focus_btn.isChecked():
            self.focus_btn.click()
        self.tid=tid
        self.nova_panel.bind(tid)
        self.mix.bind(tid)
        self.live.bind(tid)
        r=self.song()
        self.photo=None
        self.photo_path=""
        self.photo_name.setText("Авторский фон")
        self.variant=0
        self.zoom.setValue(100)
        self.panx.setValue(0)
        self.pany.setValue(0)
        for w,k in [(self.title,"title"),(self.ton,"ton"),(self.genre,"genre"),(self.isrc,"isrc"),(self.pub,"pub")]:
            w.setText(r[k] if r else "")
        self.bpm.setValue(r["bpm"] if r else 0)
        self.stage.setCurrentIndex(r["stage"] if r else 0)
        for box in (self.title,self.genre,self.ton,self.isrc,self.pub):
            box.setCursorPosition(0)
        self.lyrics.setPlainText(r["lyrics"] if r else "")
        self.notes.setPlainText(r["notes"] if r else "")
        self.fl_state(r["flp"] if r else "")
        self.show_current(self.title.text())
        self.loading=False
        self.dirty=False
        self.status.setText("Локально")

    def save(self):
        if not self.dirty or not self.tid:
            return True
        d=dict(title=self.title.text().strip(),stage=self.stage.currentIndex(),bpm=self.bpm.value(),
               ton=self.ton.text().strip(),genre=self.genre.text().strip(),isrc=self.isrc.text().strip(),
               pub=self.pub.text().strip(),lyrics=self.lyrics.toPlainText(),notes=self.notes.toPlainText())
        try:
            self.s.save_track(self.tid,d)
        except (sqlite3.Error,ValueError) as exc:
            if self.focus_btn.isChecked():
                self.focus_btn.click()
            self.status.setText("Не сохранено")
            if self.sender() is not self.auto and not TEST:
                warn(self,exc)
            return False
        self.dirty=False
        self.show_current(d["title"])
        self.status.setText("Сохранено")
        return True

    def history(self):
        if not self.save():
            return
        revs=self.s.rows("SELECT * FROM revision WHERE tid=? ORDER BY id DESC LIMIT 100",self.tid)
        if not revs:
            return warn(self,"Снимки текста и заметок появятся при правке непустых записей.")
        dialog=QDialog(self)
        dialog.setWindowTitle("История текста и заметок")
        dialog.resize(680,510)
        v=column(dialog,10,16)
        dates=combo([r["saved"]+" UTC" for r in revs])
        view=QPlainTextEdit()
        view.setReadOnly(True)
        def load(i):
            view.setPlainText(revs[i]["lyrics"]+"\n\n—— Заметки ——\n"+revs[i]["notes"])
        dates.currentIndexChanged.connect(load)
        load(0)
        v.addWidget(dates)
        v.addWidget(view)
        v.addLayout(uirow(button("Отмена",dialog.reject),None,button("Восстановить обе записи",dialog.accept,"main")))
        if dialog.exec()==QDialog.DialogCode.Accepted:
            r=revs[dates.currentIndex()]
            self.s.put("INSERT INTO revision(tid,lyrics,notes) VALUES(?,?,?)",self.tid,self.lyrics.toPlainText(),self.notes.toPlainText())
            self.lyrics.setPlainText(r["lyrics"])
            self.notes.setPlainText(r["notes"])
            self.save()

    def attach_new(self):
        path,_=QFileDialog.getOpenFileName(self,"Проект FL Studio","","FL Studio (*.flp)")
        if path:
            self.new_track(path)
    def attach(self):
        path,_=QFileDialog.getOpenFileName(self,"Привязать проект","","FL Studio (*.flp)")
        if path and self.save():
            self.s.put("UPDATE track SET flp=? WHERE id=?",path,self.tid)
            self.fl_state(path)
    def scan(self):
        if self.finder and self.finder.isRunning():
            return
        folder=QFileDialog.getExistingDirectory(self,"Выбери папку с проектами FL Studio")
        if folder:
            self.status.setText("Поиск FLP…")
            self.finder=Finder(folder,self)
            self.finder.ready.connect(self.found)
            self.finder.failed.connect(lambda msg:warn(self,msg))
            self.finder.finished.connect(lambda:self.status.setText("Локально"))
            self.finder.start()
    def found(self,paths):
        known={os.path.normcase(os.path.abspath(r[0])) for r in self.s.rows("SELECT flp FROM track WHERE flp<>''")}
        fresh=[p for p in paths if os.path.normcase(os.path.abspath(p)) not in known]
        if not fresh:
            return warn(self,"Новых проектов FLP нет.")
        if yes(self,f"Добавить {len(fresh)} проектов по именам файлов? Исходники останутся на месте."):
            with self.s.db:
                self.s.db.executemany("INSERT INTO track(title,flp) VALUES(?,?)",[(Path(p).stem,p) for p in fresh])
            if not self.tid and self.save():
                self.load_track(self.s.one("SELECT MAX(id) FROM track")[0])
            self.refresh_home()
    def open_fl(self):
        if not self.save():
            return
        p=self.song()["flp"]
        if not p or Path(p).suffix.lower()!=".flp" or not Path(p).is_file():
            return warn(self,"Привяжи существующий проект FLP.")
        exe=self.s.get("fl","") or fl_candidates()
        if not exe:
            return openfile(p)
        if not Path(exe).is_file() or Path(exe).name.lower() not in ("fl64.exe","fl.exe"):
            return warn(self,"Укажи FL64.exe в настройках.")
        subprocess.Popen([exe,p],cwd=Path(exe).parent)

    def player_ui(self,base):
        self.player=QMediaPlayer(self)
        self.output=QAudioOutput(self)
        self.output.setVolume(.65)
        self.player.setAudioOutput(self.output)
        bar=QFrame()
        bar.setObjectName("player")
        box=column(bar,6,14)
        self.playname=ui.ShortLabel("field","Выбери аудио")
        self.playname.setFixedWidth(215)
        self.now_playing=ui.ShortLabel("muted","Библиотека аудио")
        self.title_btn=button("",lambda:self.goto(2),"ghost","audio","Открыть аудиотеку")
        self.title_btn.setFixedSize(43,43)
        self.title_btn.setIconSize(QSize(22,22))
        name=QVBoxLayout()
        name.setSpacing(2)
        name.addWidget(self.playname)
        name.addWidget(self.now_playing)
        self.playbtn=button("",self.play_pause,"play","play","Воспроизвести или выбрать аудио")
        self.playbtn.setFixedSize(40,40)
        self.stopbtn=button("",self.player.stop,"ghost","stop","Остановить")
        self.stopbtn.setFixedSize(36,36)
        self.seek=ui.PositionSlider(Qt.Orientation.Horizontal)
        self.seek.setRange(0,0)
        self.seek.setEnabled(False)
        self.seek.setAccessibleName("Позиция воспроизведения")
        self.seek.setMinimumWidth(85)
        self.volume_btn=button("",self.toggle_mute,"ghost","volume","Выключить звук")
        self.volume_btn.setFixedSize(36,36)
        self.vol=ui.PositionSlider(Qt.Orientation.Horizontal)
        self.vol.setRange(0,100)
        self.vol.setValue(65)
        self.vol.setAccessibleName("Громкость")
        self.vol.setFixedWidth(110)
        self.clock=label("0:00  /  0:00","muted")
        self.vol.valueChanged.connect(self.change_volume)
        self.seek.sliderMoved.connect(self.player.setPosition)
        self.seek.actionTriggered.connect(lambda _:self.player.setPosition(self.seek.sliderPosition())
                                          if not self.seek.isSliderDown() else None)
        self.seek.sliderReleased.connect(lambda:self.player.setPosition(self.seek.value()))
        self.player.durationChanged.connect(self.update_duration)
        self.player.positionChanged.connect(self.tick)
        self.player.playbackStateChanged.connect(self.player_state)
        self.player.errorOccurred.connect(lambda *a:self.status.setText("Ошибка аудио"))
        self.player_state(self.player.playbackState())
        self.nova_btn=button("Nova  F8",lambda:self.deck.open_deck(),"ghost","nova","Команды голосом и текстом")
        box.addLayout(uirow(self.title_btn,name,self.playbtn,self.stopbtn,self.seek,self.clock,self.volume_btn,self.vol,self.nova_btn))
        base.addWidget(bar)

    def update_duration(self,duration):
        self.seek.setRange(0,int(duration))
        self.seek.setEnabled(duration>0)
        self.tick(self.player.position())

    def player_state(self,state):
        running=state==QMediaPlayer.PlaybackState.PlayingState
        ui.decorate(self.playbtn,"pause" if running else "play","Пауза" if running else "Воспроизвести",17,"#ffffff")
        self.stopbtn.setEnabled(state!=QMediaPlayer.PlaybackState.StoppedState)

    def toggle_mute(self):
        self.output.setMuted(not self.output.isMuted())
        if not self.output.isMuted() and self.vol.value()==0:
            self.vol.setValue(30)
        self.volume_icon()

    def change_volume(self,value):
        self.output.setVolume(value/100)
        self.output.setMuted(value==0)
        self.vol.setToolTip(str(value)+" %")
        self.volume_icon()

    def volume_icon(self):
        muted=self.output.isMuted()
        ui.decorate(self.volume_btn,"mute" if muted else "volume","Включить звук" if muted else "Выключить звук",18)

    def tick(self,pos):
        if not self.seek.isSliderDown():
            self.seek.setValue(int(pos))
        self.clock.setText(clock(pos)+"  /  "+clock(self.player.duration()))

    def music_ui(self,v):
        self.only=ui.Check("Только текущий проект")
        self.only.toggled.connect(self.refresh_music)
        self.near=button("Рядом с FLP",self.search_exports,"","search","Найти аудиоверсии рядом с FLP")
        self.other_folder=button("Другая папка",lambda:self.search_exports(True),"","folder")
        self.add_version=button("Добавить аудио",self.add_audio,"main","plus")
        v.addLayout(uirow(self.only,None,self.near,self.other_folder,self.add_version))
        self.music=table(["Проект","Аудиофайл","Формат","Размер","Громкость"])
        self.music.itemSelectionChanged.connect(self.music_selected)
        self.music.itemActivated.connect(lambda item:self.listen())
        v.addWidget(self.music,1)
        self.no_music,empty=panel()
        empty.addStretch()
        self.music_prompt=label("","h2",True)
        self.audio_action=button("Добавить аудио",self.start_audio,"main","audio")
        empty.addWidget(self.music_prompt,0,Qt.AlignmentFlag.AlignCenter)
        empty.addWidget(self.audio_action,0,Qt.AlignmentFlag.AlignCenter)
        empty.addStretch()
        v.addWidget(self.no_music,1)
        self.song_actions=QWidget()
        controls=column(self.song_actions)
        self.track_buttons=[button("Слушать",self.listen,"main","play"),button("К проекту",self.jump_music,"","arrow"),
                            button("Папка файла",self.open_music_folder,"","folder"),button("Отвязать",self.remove_audio,"ghost")]
        controls.addLayout(uirow(*self.track_buttons[:3],None,self.track_buttons[3]))
        meter,box=panel()
        self.measure_btn=button("Измерить",self.measure,"","audio")
        self.stop_meter=button("Стоп",self.cancel_meter)
        self.stop_meter.setEnabled(False)
        self.measure_text=label("","sub",True)
        box.addLayout(uirow(self.measure_btn,self.stop_meter,self.measure_text))
        controls.addWidget(meter)
        v.addWidget(self.song_actions)
        v.addWidget(label("Аудио хранится в исходной папке. Если переместишь файл, добавь его заново.","muted",True))

    def start_audio(self):
        if self.tid:
            self.add_audio()
        else:
            self.new_track()

    def music_selected(self):
        active=bool(selected(self.music))
        for b in self.track_buttons:
            b.setEnabled(active)
        self.measure_btn.setEnabled(active and self.meter is None)
        self.show_meter()

    def add_audio(self):
        if not self.tid:
            return warn(self,"Сначала открой или создай проект.")
        if not self.save():
            return
        paths,_=QFileDialog.getOpenFileNames(self,"Аудио для «"+self.song()["title"]+"»","",
                                      "Музыка (*.mp3 *.wav *.flac *.ogg *.m4a *.aac *.aiff)")
        if paths:
            self.link_versions(self.tid,paths)
            if self.stack.currentIndex()==4:
                self.refresh_clip()
                choice=self.track_audio.findData(paths[0])
                if choice>=0:
                    self.track_audio.setCurrentIndex(choice)
                return
            self.only.setChecked(True)
            self.goto(2)
            if self.music.rowCount():
                self.music.selectRow(0)

    def search_exports(self,choose=False):
        if not self.tid:
            return warn(self,"Открой проект с привязанным FLP.")
        if self.export_scan is not None or not self.save():
            return
        tid=self.tid
        flp=self.song()["flp"]
        if not flp:
            return warn(self,"Сначала привяжи FLP в разделе «Проект».")
        folder=QFileDialog.getExistingDirectory(self,"Папка с версиями трека") if choose else None
        if choose and not folder:
            return
        linked=[r[0] for r in self.s.rows("SELECT path FROM audio WHERE tid=?",tid)]
        worker=ExportFinder(tid,flp,linked,folder,self)
        self.export_scan=worker
        self.status.setText("Поиск аудио…")
        worker.finished.connect(self.exports_found)
        worker.start()

    def exports_found(self):
        worker=self.sender()
        if worker is not self.export_scan:
            return
        self.export_scan=None
        try:
            if self.status.text()=="Поиск аудио…":
                self.status.setText("Локально")
            if worker.isInterruptionRequested() or worker.tid!=self.tid:
                return
            if worker.failure:
                return warn(self,worker.failure)
            self.choose_exports(worker.tid,worker.flp,worker.results)
        finally:
            worker.deleteLater()

    def choose_exports(self,tid,flp,rows):
        if tid!=self.tid or self.song()["flp"]!=flp:
            return
        if not rows:
            return warn(self,"Новых версий не найдено. Если экспорты лежат отдельно, нажми «Другая папка».")
        win=QDialog(self)
        win.setWindowTitle("Экспорты FL Studio")
        win.resize(720,505)
        layout=column(win,10,18)
        layout.addWidget(label("Аудио для «"+self.song()["title"]+"»","h2",True))
        layout.addWidget(label("Отмечены файлы с названием проекта FL Studio. Проверь выбор. "
                               "В студию добавятся только ссылки на файлы.","muted",True))
        choices=QListWidget()
        for matched,mtime,path,size in rows:
            p=Path(path)
            date=dt.datetime.fromtimestamp(mtime).strftime("%d.%m.%Y  %H:%M")
            item=QListWidgetItem(f"{date}     {p.parent.name} / {p.name}     {size/1048576:.1f} МБ")
            item.setData(Qt.ItemDataRole.UserRole,path)
            item.setToolTip(path)
            item.setCheckState(Qt.CheckState.Checked if matched else Qt.CheckState.Unchecked)
            choices.addItem(item)
        layout.addWidget(choices,1)
        def checked():
            return [choices.item(i).data(Qt.ItemDataRole.UserRole) for i in range(choices.count())
                    if choices.item(i).checkState()==Qt.CheckState.Checked]
        attach=button("Привязать",win.accept,"main")
        def changed(*args):
            n=len(checked())
            attach.setEnabled(n>0)
            attach.setText(f"Привязать  ·  {n}")
        choices.itemChanged.connect(changed)
        changed()
        layout.addLayout(uirow(button("Отмена",win.reject),None,attach))
        if win.exec()==QDialog.DialogCode.Accepted and tid==self.tid:
            added=self.link_versions(tid,checked())
            self.only.setChecked(True)
            self.goto(2)
            self.status.setText(f"Добавлено версий · {added}")

    def link_versions(self,tid,paths):
        existing={core.file_key(r[0]) for r in self.s.rows("SELECT path FROM audio WHERE tid=?",tid)}
        new=[]
        for path in paths:
            key=core.file_key(path)
            if key not in existing and Path(path).suffix.lower() in AUDIO and Path(path).is_file():
                new.append((tid,str(path)))
                existing.add(key)
        with self.s.db:
            self.s.db.executemany("INSERT OR IGNORE INTO audio(tid,path) VALUES(?,?)",new)
        return len(new)

    def measure(self):
        if self.meter is not None:
            return
        row=self.audio_row()
        if not row:
            return warn(self,"Выбери аудиоверсию для измерения.")
        p=Path(row["path"])
        if p.suffix.lower() not in AUDIO or not p.is_file():
            return warn(self,"Аудиофайл недоступен.")
        exe=imageio_ffmpeg.get_ffmpeg_exe()
        info=p.stat()
        stamp=(info.st_size,info.st_mtime_ns)
        proc=QProcess(self)
        self.meter=proc
        self.measure_btn.setEnabled(False)
        self.stop_meter.setEnabled(True)
        self.measure_text.setText("Измеряю громкость  ·  "+p.name)

        def finished(code,exit_status):
            if self.meter is not proc:
                return
            try:
                if code!=0:
                    raise ValueError("Не удалось декодировать аудио. Проверь формат записи.")
                current=p.stat()
                if stamp!=(current.st_size,current.st_mtime_ns):
                    raise ValueError("Файл изменился во время анализа. Повтори измерение.")
                log=bytes(proc.readAllStandardError()).decode("utf-8","replace")
                values=core.meter_values(log)
                alive=self.s.one("SELECT id FROM audio WHERE id=? AND path=? AND tid=?",
                                 row["id"],row["path"],row["tid"])
                if not alive:
                    raise ValueError("Связь с аудиоверсией уже удалена.")
                self.s.put("""INSERT OR REPLACE INTO audio_meter(aid,size,modified,lufs,peak,lra)
                              VALUES(?,?,?,?,?,?)""",row["id"],*stamp,*values)
                self.refresh_music()
                self.measure_text.setText(self.describe_meter(p.name,*values))
            except (ValueError,OSError,sqlite3.Error) as exc:
                self.measure_text.setText(str(exc))
            finally:
                self.release_meter(proc)

        def error(*args):
            if self.meter is proc:
                self.measure_text.setText("Ошибка FFmpeg · "+proc.errorString())
                self.release_meter(proc)

        proc.finished.connect(finished)
        proc.errorOccurred.connect(error)
        proc.start(exe,core.meter_args(p))

    def release_meter(self,proc):
        if self.meter is proc:
            self.meter=None
            self.measure_btn.setEnabled(True)
            self.stop_meter.setEnabled(False)
            proc.deleteLater()

    def cancel_meter(self):
        proc=self.meter
        if proc is None:
            return
        self.meter=None
        self.measure_btn.setEnabled(True)
        self.stop_meter.setEnabled(False)
        self.measure_text.setText("Измерение остановлено.")
        if proc.state()!=QProcess.ProcessState.NotRunning:
            proc.kill()
            proc.waitForFinished(1500)
        proc.deleteLater()

    @staticmethod
    def describe_meter(name,lufs,peak,lra):
        hint="   ·   Пик выше 0 dBTP. Проверь мастер." if peak>0 else ""
        return f"{name}   ·   {lufs:.1f} LUFS   ·   пик {peak:.2f} dBTP   ·   диапазон {lra:.1f} LU"+hint

    def show_meter(self):
        if self.meter is not None:
            return
        result=self.meter_cache.get(selected(self.music))
        if result:
            self.measure_text.setText(self.describe_meter(*result))
        else:
            self.measure_text.setText("Выбери версию и нажми «Измерить». FFmpeg анализирует запись без изменения файла.")

    def refresh_music(self,*args):
        previous=selected(self.music)
        sql="""SELECT a.*,t.title,m.size,m.modified,m.lufs,m.peak,m.lra FROM audio a
               JOIN track t ON a.tid=t.id LEFT JOIN audio_meter m ON a.id=m.aid"""
        args=()
        if self.only.isChecked():
            sql+=" WHERE a.tid=?"
            args=(self.tid,)
        values=[]
        self.meter_cache={}
        position=-1
        for r in self.s.rows(sql+" ORDER BY a.id DESC",*args):
            p=Path(r["path"])
            loud="—"
            try:
                info=p.stat()
                size=f"{info.st_size/1048576:.1f} МБ"
                if r["size"]==info.st_size and r["modified"]==info.st_mtime_ns:
                    loud=f'{r["lufs"]:.1f} LUFS'
                    self.meter_cache[r["id"]]=(p.name,r["lufs"],r["peak"],r["lra"])
            except OSError:
                size="Нет файла"
            if previous==r["id"]:
                position=len(values)
            values.append((r["id"],[r["title"],p.name,p.suffix[1:].upper(),size,loud]))
        self.music.blockSignals(True)
        fill(self.music,values)
        if position>=0:
            self.music.selectRow(position)
        self.music.blockSignals(False)
        available=bool(values)
        row=self.song()
        for b in (self.near,self.other_folder):
            b.setEnabled(bool(row and row["flp"]))
            b.setToolTip("Поиск экспортов FL Studio" if b.isEnabled() else "Сначала привяжи FLP в проекте")
        self.add_version.setVisible(available)
        self.add_version.setEnabled(bool(row))
        self.music.setVisible(available)
        self.no_music.setVisible(not available)
        self.song_actions.setVisible(available or self.meter is not None)
        self.audio_action.setText("Добавить аудио" if row else "Создать проект")
        self.music_prompt.setText("Добавь первую версию трека" if row else "Для аудио нужен проект")
        self.music_selected()

    def audio_row(self):
        return self.s.one("SELECT * FROM audio WHERE id=?",selected(self.music))
    def jump_music(self):
        r=self.audio_row()
        if r and self.save():
            self.load_track(r["tid"])
            self.goto(1)
    def open_music_folder(self):
        r=self.audio_row()
        if r:
            openfile(Path(r["path"]).parent)
    def listen(self):
        r=self.audio_row()
        if not r:
            return warn(self,"Выбери аудиофайл.")
        p=Path(r["path"])
        if not p.is_file() or p.suffix.lower() not in AUDIO:
            return warn(self,"Файл недоступен. Привяжи его снова.")
        self.player.setSource(QUrl.fromLocalFile(str(p)))
        self.playname.setText(p.stem)
        self.now_playing.setText(self.s.one("SELECT title FROM track WHERE id=?",r["tid"])[0]+"   ·   "+p.suffix[1:].upper())
        self.playname.setToolTip(str(p))
        self.player.play()
    def play_pause(self):
        if self.player.source().isEmpty():
            self.goto(2)
            if self.audio_row():
                self.listen()
        elif self.player.playbackState()==QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
        else:
            self.player.play()
    def remove_audio(self):
        r=self.audio_row()
        if r and yes(self,"Убрать ссылку из библиотеки? Файл останется на диске."):
            self.s.put("DELETE FROM audio WHERE id=?",r["id"])
            self.refresh_music()

    def cover_ui(self,v):
        self.art=label("")
        self.art.setFixedSize(330,330)
        self.photo_name=ui.ShortLabel("muted","Авторский фон")
        self.tint=combo([p[0] for p in PALETTES])
        self.zoom=slide(100,300,100)
        self.panx=slide(-100,100,0)
        self.pany=slide(-100,100,0)
        self.shade=slide(0,95,22)
        self.typography=ui.Check("Артист и название")
        self.typography.setChecked(True)
        self.typography.toggled.connect(self.preview_cover)
        self.tint.currentIndexChanged.connect(self.preview_cover)
        card,frame=panel(16,18)
        layout=QVBoxLayout()
        layout.setSpacing(10)
        layout.addLayout(uirow(label("Источник","h2"),None,button("Моё фото",self.set_photo,"","art"),
                               button("Новый фон",self.art_next)))
        layout.addWidget(self.photo_name)
        layout.addLayout(field_box("Палитра",self.tint))
        self.photo_controls=[]
        for name,s in [("Масштаб",self.zoom),("По горизонтали",self.panx),("По вертикали",self.pany),("Оттенок",self.shade)]:
            title=label(name,"field")
            value=label(str(s.value())+" %","hint")
            layout.addLayout(uirow(title,None,value))
            layout.addWidget(s)
            s.setAccessibleName(name)
            s.valueChanged.connect(lambda n,d=value:d.setText(str(n)+" %"))
            s.valueChanged.connect(self.preview_cover)
            self.photo_controls.extend((title,s,value))
        self.reset_photo=button("Сбросить кадр",self.reset_frame,"flat")
        layout.addLayout(uirow(self.typography,None,self.reset_photo))
        preview=QVBoxLayout()
        preview.addStretch()
        preview.addWidget(self.art,0,Qt.AlignmentFlag.AlignHCenter)
        preview.addWidget(label("JPEG    /    3000 × 3000","muted"),0,Qt.AlignmentFlag.AlignHCenter)
        preview.addStretch()
        editor=uirow(preview,layout)
        editor.setSpacing(24)
        frame.addLayout(editor)
        v.addWidget(card)
        self.active_art=ui.ShortLabel()
        v.addWidget(self.active_art)
        v.addLayout(uirow(button("Папка обложек",self.cover_folder,"","folder"),None,
                          button("К сниппету",lambda:self.goto(4),"","video"),
                          button("Сохранить в проект",self.export_cover,"main","save")))
        v.addWidget(label("Каждое сохранение создаёт отдельный JPEG. В сниппет попадёт последняя сохранённая обложка.","muted",True))
        v.addStretch()

    def reset_frame(self):
        for s,value in ((self.zoom,100),(self.panx,0),(self.pany,0),(self.shade,22)):
            s.setValue(value)

    def cover_folder(self):
        folder=self.s.home/"Covers"
        folder.mkdir(exist_ok=True)
        openfile(folder)
    def art_next(self):
        self.photo=None
        self.photo_path=""
        self.photo_name.setText("Авторский фон")
        self.variant+=1
        self.preview_cover()
    def set_photo(self):
        p,_=QFileDialog.getOpenFileName(self,"Фото для обложки","","Фото (*.jpg *.jpeg *.png *.webp *.bmp)")
        if p:
            self.photo=read_photo(p)
            self.photo_path=p
            self.photo_name.setText(Path(p).name)
            self.zoom.setValue(100)
            self.panx.setValue(0)
            self.pany.setValue(0)
            self.preview_cover()
    def render_art(self,n):
        return cover_art(n,self.title.text(),self.tint.currentIndex(),self.photo,self.zoom.value(),
                         self.panx.value(),self.pany.value(),self.shade.value(),self.typography.isChecked(),self.variant)
    def preview_cover(self,*args):
        if self.loading or not self.tid:
            return
        for widget in (*self.photo_controls,self.reset_photo):
            widget.setEnabled(self.photo is not None)
        self.art.setPixmap(QPixmap.fromImage(self.render_art(330)))
        current=self.song()["cover"]
        self.active_art.setText("В проекте  ·  "+Path(current).name if current else "В проекте ещё нет сохранённой обложки.")
    def export_cover(self):
        folder=self.s.home/"Covers"
        folder.mkdir(exist_ok=True)
        p=folder/f"{self.tid}-{uuid.uuid4().hex[:10]}.jpg"
        image_save(self.render_art(3000),p)
        self.s.put("UPDATE track SET cover=? WHERE id=?",str(p),self.tid)
        self.preview_cover()
        self._covers.clear()
        self._art_path=None
        self.status.setText("JPEG сохранён")

    def video_ui(self,v):
        self.clip_art=label("")
        self.clip_art.setFixedSize(180,320)
        self.clip_art.setStyleSheet("background:#0b0b11;border:1px solid #393847;border-radius:12px;")
        self.clip_art.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.track_audio=QComboBox()
        self.track_audio.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.offset=QSpinBox()
        self.offset.setRange(0,7200)
        self.length=QSpinBox()
        self.length.setRange(1,90)
        self.length.setValue(15)
        self.make_btn=button("Экспорт MP4",self.render_video,"main","video")
        self.track_audio.currentIndexChanged.connect(self.clip_state)
        self.track_audio.setPlaceholderText("Нет аудиоверсии")
        self.offset.setSuffix(" сек.")
        self.length.setSuffix(" сек.")
        f=QFormLayout()
        f.setSpacing(12)
        f.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        f.addRow("Аудиоверсия",self.track_audio)
        f.addRow("Начало",self.offset)
        f.addRow("Длительность",self.length)
        card,frame=panel(16,22)
        opts=QVBoxLayout()
        opts.setSpacing(14)
        opts.addStretch()
        opts.addWidget(label("Вертикальное видео   /   9:16","h2"))
        opts.addWidget(label("1080 × 1920    ·    H.264    ·    AAC","muted"))
        opts.addLayout(f)
        self.clip_info=label("","hint",True)
        opts.addWidget(self.clip_info)
        opts.addLayout(uirow(button("Обложка",lambda:self.goto(3),"","art"),button("Добавить аудио",self.add_audio,"","audio"),None,self.make_btn))
        opts.addStretch()
        row=uirow(self.clip_art,opts)
        row.setSpacing(24)
        frame.addLayout(row)
        v.addWidget(card)
        self.video_status=label("","sub",True)
        v.addWidget(self.video_status)
        v.addLayout(uirow(None,button("Запланировать пост",lambda:self.goto(5),"","plan")))
        v.addStretch()

    def clip_state(self,*args):
        if not self.tid:
            return
        missing=[]
        if not Path(self.song()["cover"]).is_file():
            missing.append("сохрани обложку")
        if not Path(self.track_audio.currentData() or "").is_file():
            missing.append("добавь аудио")
        self.clip_info.setText("Для экспорта "+ " и ".join(missing)+"." if missing else
                               "Длина ролика ограничена оставшейся частью аудио.")
        busy=self.video and self.video.state()!=QProcess.ProcessState.NotRunning
        self.make_btn.setEnabled(not missing and not busy)

    def refresh_clip(self):
        self.track_audio.clear()
        for r in self.s.rows("SELECT * FROM audio WHERE tid=? ORDER BY id DESC",self.tid):
            self.track_audio.addItem(Path(r["path"]).name,r["path"])
        cov=self.song()["cover"]
        if cov and Path(cov).is_file():
            self.clip_art.setPixmap(QPixmap(cov).scaledToWidth(178,Qt.TransformationMode.SmoothTransformation))
        else:
            self.clip_art.setText("Нужна обложка")
        self.clip_state()
    def render_video(self):
        if self.video and self.video.state()!=QProcess.ProcessState.NotRunning:
            return
        cover=self.song()["cover"]
        song=self.track_audio.currentData() or ""
        if not Path(cover).is_file() or not Path(song).is_file():
            return warn(self,"Нужны сохранённая обложка и доступное аудио.")
        path,_=QFileDialog.getSaveFileName(self,"Сохранить ролик","IWEELEES-clip.mp4","MP4 (*.mp4)")
        if not path:
            return
        path=str(Path(path).with_suffix(".mp4"))
        if Path(path).exists():
            return warn(self,"Выбери новое имя, чтобы сохранить предыдущую версию.")
        args=clip_args(imageio_ffmpeg.get_ffmpeg_exe(),cover,song,path,self.offset.value(),self.length.value())
        proc=QProcess(self)
        self.video=proc
        self.make_btn.setEnabled(False)
        self.video_status.setText("Экспорт видео…")
        def finish(code,exit_status):
            self.make_btn.setEnabled(True)
            if code==0 and Path(path).exists() and Path(path).stat().st_size>1500:
                self.video_status.setText("Сохранено  ·  "+path)
            else:
                err=bytes(proc.readAllStandardError()).decode("utf-8","replace")
                self.video_status.setText("Проверь длительность и формат записи. "+err[-300:])
        def error(_):
            self.make_btn.setEnabled(True)
            self.video_status.setText("Ошибка FFmpeg  ·  "+proc.errorString())
        proc.finished.connect(finish)
        proc.errorOccurred.connect(error)
        proc.start(args[0],args[1:])


    def save_active(self):
        if self.stack.currentIndex()==10:
            self.mix.save()
            self.mix.tell("Настройки микса сохранены")
            return
        if self.stack.currentIndex()==5:
            self.save_event()
        else:
            self.save()

    def plan_ui(self,v):
        self.events=table(["Когда","Трек","Площадка","Текст","Статус"])
        self.events.setMinimumHeight(130)
        self.events.itemSelectionChanged.connect(self.read_event)
        self.when=QDateTimeEdit(QDateTime.currentDateTime().addSecs(3600))
        self.when.setDisplayFormat("dd.MM.yyyy HH:mm")
        self.when.setAccessibleName("Дата и время по местному времени")
        self.when.setCalendarPopup(True)
        self.where=combo(CHANNELS)
        self.dest=edit("Канал или группа")
        self.body=QPlainTextEdit()
        self.body.setPlaceholderText("Черновик поста или задача для открытого трека")
        self.body.setMinimumHeight(94)
        self.body.setMaximumHeight(170)
        self.event_id=None
        self.drafts={}
        self.draft_key=None
        self.draft_loading=False
        self.draft_title=ui.ShortLabel("field")
        self.draft_status=label("","hint")
        self.complete=button("Выполнено",self.done_event)
        self.copy_post=button("Скопировать",self.copy_body,"","copy")
        self.save_post=button("Сохранить",self.save_event,"main","save","Сохранить в план  ·  Ctrl+S")
        self.add_url=button("BandLink",self.insert_bandlink,"","link","Вставить ссылку для выбранной площадки")
        self.body.textChanged.connect(self.mark_event)
        self.when.dateTimeChanged.connect(self.mark_event)
        self.where.currentIndexChanged.connect(self.mark_event)
        self.dest.textChanged.connect(self.mark_event)
        line=uirow(label("Местное время. Напоминания работают в открытой студии. Публикация вручную.","muted",True),
                   button("Новая запись",self.new_event,"","plus"))
        line.setStretch(0,1)
        v.addLayout(line)
        v.addWidget(self.events,1)
        editor,compose=panel(10,14)
        compose.addLayout(uirow(self.draft_title,self.draft_status))
        compose.addLayout(uirow(self.when,self.where,self.dest))
        compose.addWidget(self.body)
        compose.addLayout(uirow(self.add_url,self.copy_post,None,self.complete,self.save_post))
        v.addWidget(editor)

    def new_event(self):
        if self.draft_key==(self.tid,None) and self.draft_key in self.drafts:
            if not yes(self,"Очистить несохранённый текст новой записи?"):
                return
            self.drafts.pop(self.draft_key,None)
        self.blank_event()
        self.body.setFocus()

    def event_values(self):
        return (self.when.dateTime().toString("yyyy-MM-dd HH:mm"),self.where.currentText(),
                self.dest.text(),self.body.toPlainText())

    def mark_event(self,*_):
        if self.draft_loading or self.draft_key is None:
            return
        values=self.event_values()
        if values==self.original_event or (not self.event_id and not values[2].strip() and not values[3].strip()):
            self.drafts.pop(self.draft_key,None)
        else:
            self.drafts[self.draft_key]=values
        self.draft_status.setText("Не сохранено" if self.draft_key in self.drafts else "")
        self.copy_post.setEnabled(bool(values[3]))
        self.save_post.setEnabled(bool(self.draft_key[0] and values[3].strip()))
        self.add_url.setEnabled(bool(getattr(self,"event_linked",False)))
        self.add_url.setToolTip("Вставить ссылку для выбранной площадки" if self.add_url.isEnabled()
                                else "Сначала привяжи страницу трека в разделе BandLink")

    def load_event(self,e):
        self.draft_loading=True
        self.event_id=e["id"] if e else None
        track=e["tid"] if e else self.tid
        self.draft_key=(track,self.event_id)
        self.event_linked=bool(track and self.s.band.url(track))
        title=self.s.one("SELECT title FROM track WHERE id=?",track)
        self.draft_title.setText((("Запись" if e else "Новая запись")+"   /   "+title[0])
                                 if title else "Открой проект для новой записи")
        self.original_event=((e["due"],e["channel"],e["target"],e["body"]) if e else
                             (QDateTime.currentDateTime().addSecs(3600).toString("yyyy-MM-dd HH:mm"),CHANNELS[0],"",""))
        due,channel,target,body=self.drafts.get(self.draft_key,self.original_event)
        self.when.setDateTime(QDateTime.fromString(due,"yyyy-MM-dd HH:mm"))
        self.where.setCurrentText(channel)
        self.dest.setText(target)
        self.body.setPlainText(body)
        self.complete.setVisible(bool(e))
        self.complete.setText("Вернуть в план" if e and e["done"] else "Выполнено")
        for w in (self.when,self.where,self.dest,self.body):
            w.setEnabled(bool(track))
        self.draft_loading=False
        self.mark_event()

    def blank_event(self):
        self.events.clearSelection()
        self.events.setCurrentCell(-1,-1)
        self.load_event(None)

    def refresh_plan(self):
        rows=self.s.rows("SELECT e.*,t.title FROM event e JOIN track t ON t.id=e.tid ORDER BY e.done,e.due")
        self.events.blockSignals(True)
        fill(self.events,[(e["id"],[e["due"],e["title"],e["channel"]+" "+e["target"],
              e["body"].partition("\n")[0],"Готово" if e["done"] else "В плане"]) for e in rows])
        self.events.blockSignals(False)
        restore=next((i for i,e in enumerate(rows) if e["tid"]==self.tid and
                      (e["tid"],e["id"])==self.draft_key and self.draft_key in self.drafts),None)
        if restore is None:
            self.blank_event()
        else:
            self.events.selectRow(restore)
        self.due_check()
    def due_check(self):
        date=dt.datetime.now().strftime("%Y-%m-%d %H:%M")
        n=self.s.one("SELECT count(*) FROM event WHERE done=0 AND due<=?",date)[0]
        e=self.s.one("SELECT e.*,t.title FROM event e JOIN track t ON e.tid=t.id WHERE e.done=0 ORDER BY due LIMIT 1")
        self.nav[5].setText("План"+(f"   ·   {n}" if n else ""))
        title=(e["due"][:16]+"   ·   "+e["channel"]) if e else "Создать задачу"
        self.plan_card.setText(self.plan_card.fontMetrics().elidedText(title,Qt.TextElideMode.ElideRight,188))
        self.next_task.setText((e["title"]+"   ·   "+e["body"]) if e else "")
        self.next_task.setVisible(bool(e))
        self.plan_card.setToolTip(e["title"]+"   ·   "+e["body"] if e else title)
        self.due.setText(("Ближайшее   /   "+e["due"]+"   ·   "+e["title"][:32]+"   ·   "+e["body"][:52]) if e else "В плане пока нет открытых задач.")
    def read_event(self):
        e=self.s.one("SELECT * FROM event WHERE id=?",selected(self.events))
        if e:
            self.load_event(e)

    def save_event(self):
        if not self.body.toPlainText().strip():
            return warn(self,"Заполни текст.")
        values=(self.when.dateTime().toString("yyyy-MM-dd HH:mm"),self.where.currentText(),
                self.dest.text().strip(),self.body.toPlainText().strip())
        if self.event_id:
            self.s.put("UPDATE event SET due=?,channel=?,target=?,body=? WHERE id=?",*values,self.event_id)
        elif self.tid:
            self.s.put("INSERT INTO event(due,channel,target,body,tid) VALUES(?,?,?,?,?)",*values,self.tid)
        else:
            return warn(self,"Открой трек для новой задачи.")
        self.drafts.pop(self.draft_key,None)
        self.refresh_plan()
        self.status.setText("В плане")
    def insert_bandlink(self):
        tid=self.tid
        if self.event_id:
            event=self.s.one("SELECT tid FROM event WHERE id=?",self.event_id)
            if not event:
                return warn(self,"Событие уже недоступно.")
            tid=event["tid"]
        url=self.s.band.url(tid,self.where.currentText())
        if not url:
            return warn(self,"Сначала привяжи страницу BandLink к треку этого черновика.")
        body=self.body.toPlainText()
        if url in body.split():
            return
        self.body.moveCursor(QTextCursor.MoveOperation.End)
        self.body.insertPlainText(("\n" if body and not body.endswith("\n") else "")+url)
        self.status.setText("Ссылка добавлена")

    def copy_body(self):
        if self.body.toPlainText():
            QApplication.clipboard().setText(self.body.toPlainText())
            self.status.setText("Скопировано")
    def done_event(self):
        if self.event_id:
            self.s.put("UPDATE event SET done=1-done WHERE id=?",self.event_id)
            self.refresh_plan()

    def report_ui(self,v):
        card,top=panel()
        top.addLayout(uirow(button("Кабинет FreshTunes",self.fresh_url,"link","external","Открыть кабинет в браузере"),
                            button("BandLink",lambda:self.goto(7),"","link"),None,
                            button("Шаблон CSV",self.csv_template,"","import"),button("Импорт CSV",self.csv_file,"main","plus")))
        v.addWidget(card)
        v.addWidget(label("Учёт по локальным отчётам. Валюты считаются отдельно. Синхронизации с аккаунтом нет.","muted",True))
        self.total=label("","h2",True)
        v.addWidget(self.total)
        self.report=table(["Период","Трек","Площадка","Прослушивания","Роялти"])
        v.addWidget(self.report,1)
        self.rollback_button=button("Отменить выбранный импорт",self.rollback_import,"ghost")
        self.rollback_button.setEnabled(False)
        self.report.itemSelectionChanged.connect(lambda:self.rollback_button.setEnabled(bool(self.report.selectedItems())))
        v.addLayout(uirow(self.rollback_button,None))
    def fresh_url(self):
        if not QDesktopServices.openUrl(QUrl("https://freshtunes.ru/ft/account/login")):
            warn(self,"Не удалось открыть браузер. Адрес кабинета https://freshtunes.ru/ft/account/login")

    def csv_template(self):
        p,_=QFileDialog.getSaveFileName(self,"Пустой шаблон","royalties.csv","CSV (*.csv)")
        if p:
            Path(p).write_text("Период;Трек;Площадка;Прослушивания;Сумма;Валюта\n",encoding="utf-8-sig")
    def csv_file(self):
        p,_=QFileDialog.getOpenFileName(self,"Локальный отчёт","","CSV (*.csv *.tsv)")
        if not p:
            return
        if Path(p).stat().st_size>12*1024**2:
            return warn(self,"Выбери отчёт размером до 12 МБ.")
        rows=parse_csv(Path(p).read_bytes())
        overlaps={r[0] for r in self.s.rows("SELECT DISTINCT period FROM report")}&{r[0] for r in rows}
        hint="\nЕсть совпадения по периодам. Пересекающиеся отчёты могут удвоить суммы." if overlaps else ""
        if yes(self,f"Добавить строк после группировки — {len(rows)}.\nПервая строка — "+" / ".join(map(str,rows[0]))+hint):
            if not import_csv(self.s,rows):
                warn(self,"Этот отчёт уже добавлен.")
            self.refresh_report()
    def rollback_import(self):
        batch=selected(self.report)
        if batch and yes(self,"Убрать все строки выбранного импорта? Оригинал CSV не изменится."):
            self.s.put("DELETE FROM report WHERE batch=?",batch)
            self.refresh_report()
    def refresh_report(self):
        rows=self.s.rows("SELECT * FROM report ORDER BY period DESC,id DESC")
        amounts={}
        for r in rows:
            k=r["currency"]
            amounts[k]=amounts.get(k,Decimal(0))+Decimal(r["amount"])
        total=sum(r["plays"] for r in rows)
        self.total.setText((f"Прослушивания  {total:,}    /    ".replace(","," ")+
            "   ·   ".join(f"{a:f} {k}" for k,a in sorted(amounts.items()))) if rows else "Загрузи первый отчёт")
        fill(self.report,[(r["batch"],[r["period"],r["title"],r["platform"],r["plays"],
                    f'{Decimal(r["amount"]):f} {r["currency"]}']) for r in rows[:3000]])
        if len(rows)>3000:
            self.total.setText(self.total.text()+"  ·  Показаны 3000 строк")

    def band_ui(self,v):
        self.band_panel=BandPanel(self.s,ARTIST,self.due_check)
        v.addWidget(self.band_panel,1)

    def nova_ui(self,v):
        def track_source():
            return (self.title.text(),self.genre.text(),self.bpm.value(),self.ton.text(),self.lyrics.toPlainText())
        self.nova_panel=NovaPanel(self.s,track_source)
        v.addWidget(self.nova_panel,1)

    def options_ui(self,v):
        design,look=panel()
        self.brand_preview=label("")
        self.brand_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.brand_preview.setFixedSize(54,54)
        self.palette_choice=combo(ui.THEMES.keys())
        self.palette_choice.setAccessibleName("Цвет интерфейса")
        self.palette_choice.setCurrentText(self.theme)
        self.palette_choice.currentTextChanged.connect(self.set_accent)
        look.addLayout(uirow(label("Оформление","h2"),None,label("Акцент","field"),self.palette_choice))
        self.reset_brand=button("Вернуть W",self.clear_logo,"ghost")
        look.addLayout(uirow(self.brand_preview,brand(),None,self.reset_brand,
                             button("Выбрать логотип",self.pick_logo,"","art")))
        look.addWidget(label("PNG, JPEG или WebP  ·  Лучше всего подходит квадрат с прозрачным фоном. "
                             "Логотип виден в студии и хранится на этом ПК.","muted",True))
        v.addWidget(design)
        fl_box,fl=panel()
        self.fl=label(self.s.get("fl") or fl_candidates() or "Используется ассоциация Windows для .flp","muted",True)
        fl.addLayout(uirow(label("FL Studio","h2"),None,button("Автопоиск",self.reset_fl,"ghost","search"),
                           button("Выбрать FL64.exe",self.set_fl,"","folder")))
        fl.addWidget(self.fl)
        v.addWidget(fl_box)
        files,data=panel()
        data.addLayout(uirow(label("Хранилище","h2"),None,button("Данные",lambda:openfile(self.s.home),"","folder"),
                             button("Резервная копия ZIP",lambda:self.backup(False),"main","archive")))
        path=label(str(self.s.home),"hint",True)
        path.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        data.addWidget(path)
        data.addWidget(label("Общий ZIP содержит базу, обложки и логотип. Чтобы сохранить ещё аудио и FLP, "
                             "выбери «Экспорт ZIP» в проекте. Студия делает снимок базы при первом запуске за день.","muted",True))
        v.addWidget(files)
        shortcuts,keys=panel(8,16)
        keys.addWidget(label("Быстрые команды","h2"))
        keys.addWidget(label("Ctrl+N   Новый проект      ·      Ctrl+F   Поиск      ·      Ctrl+S   Сохранить      ·      F6   Только текст","sub",True))
        v.addWidget(shortcuts)
        line=uirow(label(PRODUCT+"   /   "+VERSION,"muted"),None)
        if FROZEN:
            line.addWidget(button("Папка программы",lambda:openfile(Path(sys.executable).parent),"flat","folder"))
        v.addLayout(line)
        v.addStretch()

    def set_accent(self,name):
        if name not in ui.THEMES:
            return
        if self.theme!=name:
            self.s.setting("accent",name)
        self.theme=self.hero.theme=name
        app=QApplication.instance()
        css=ui.stylesheet(name)
        if app.styleSheet()!=css:
            app.setStyleSheet(css)
        self.hero.update()

    def sync_logo(self):
        logo=QPixmap(str(self.logo_file)) if self.logo_file.is_file() else QPixmap()
        custom=not logo.isNull()
        if not custom:
            logo=ui.mark(256)
        for view in (self.logo,self.brand_preview):
            pix=logo.scaled(view.size()*2,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation)
            pix.setDevicePixelRatio(2)
            view.setPixmap(pix)
        self.setWindowIcon(QIcon(logo if custom else ui.mark(256,True)))
        self.reset_brand.setVisible(custom)

    def pick_logo(self):
        src,_=QFileDialog.getOpenFileName(self,"Логотип студии","","Логотип (*.png *.jpg *.jpeg *.webp)")
        if src:
            self.store_logo(src)

    def store_logo(self,path):
        try:
            reader=QImageReader(str(path))
            if bytes(reader.format()).lower() not in (b"png",b"jpeg",b"webp"):
                return warn(self,"Выбери файл PNG, JPEG или WebP.")
            img=read_photo(path)
            if max(img.width(),img.height())>512:
                img=img.scaled(512,512,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation)
            image_save(img,self.logo_file,"PNG")
        except (ValueError,OSError) as exc:
            return warn(self,exc)
        self.sync_logo()

    def clear_logo(self):
        if not yes(self,"Вернуть фиолетовую W? Исходный файл останется на месте."):
            return
        self.logo_file.unlink(missing_ok=True)
        self.sync_logo()

    def set_fl(self):
        path,_=QFileDialog.getOpenFileName(self,"Укажи FL Studio","","FL Studio (FL64.exe FL.exe)")
        if path and Path(path).name.lower() in ("fl64.exe","fl.exe"):
            self.s.setting("fl",path)
            self.fl.setText(path)
    def reset_fl(self):
        self.s.setting("fl","")
        self.fl.setText(fl_candidates() or "Используется ассоциация Windows для .flp")
    def backup(self,one=False):
        if not self.save():
            return
        name="IWEELEES-"+("track-" if one else "backup-")+dt.datetime.now().strftime("%Y%m%d-%H%M%S")+".zip"
        dest,_=QFileDialog.getSaveFileName(self,"Новый архив",name,"ZIP (*.zip)")
        if dest:
            if Path(dest).exists():
                return warn(self,"Выбери новое имя архива.")
            QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
            try:
                skipped=self.s.backup(dest,self.tid if one else None)
            finally:
                QApplication.restoreOverrideCursor()
            QMessageBox.information(self,PRODUCT,"Архив создан.\n"+dest+("\nПропущено\n"+"\n".join(skipped) if skipped else ""))
    def closeEvent(self,event):
        if not self.live.shutdown():
            self.status.setText("Завершаю операцию FL Studio…")
            return event.ignore()
        if self.mix.job is not None:
            self.mix.stop()
            self.status.setText("Останавливаю сведение…")
            return event.ignore()
        if not self.deck.shutdown():
            self.status.setText("Завершаю распознавание…")
            return event.ignore()
        self.mix.save()
        if self.video and self.video.state()!=QProcess.ProcessState.NotRunning:
            warn(self,"Дождись завершения экспорта видео.")
            return event.ignore()
        if self.finder and self.finder.isRunning():
            self.finder.requestInterruption()
            if not self.finder.wait(1500):
                warn(self,"Завершается поиск файлов. Попробуй закрыть окно ещё раз.")
                return event.ignore()
        if not self.save():
            return event.ignore()
        if self.export_scan is not None:
            self.export_scan.requestInterruption()
            if not self.export_scan.wait(1500):
                warn(self,"Поиск экспортов ещё идёт. Подожди несколько секунд.")
                return event.ignore()
            self.export_scan=None
        if self.nova_panel.client.op=="pull" and not yes(self,"Остановить ожидание загрузки модели и закрыть студию?"):
            return event.ignore()
        if self.drafts and not TEST and not yes(self,"В плане есть несохранённые черновики. Закрыть студию и потерять эти изменения?"):
            return event.ignore()
        self.player.stop()
        self.cancel_meter()
        self.nova_panel.cancel()
        event.accept()

def install_files(source,folder):
    folder.mkdir(parents=True,exist_ok=True)
    dest=folder/APP
    marker=folder/".iweelees-install"
    if dest.exists() and not marker.is_file():
        raise FileExistsError("В папке уже есть файл с этим именем. Установка остановлена во избежание перезаписи.")
    with tempfile.NamedTemporaryFile(dir=folder,suffix=".tmp",delete=False) as f:
        temp=Path(f.name)
    try:
        shutil.copy2(source,temp)
        if temp.stat().st_size!=source.stat().st_size:
            raise OSError("Неполная копия установщика.")
        temp.replace(dest)
        marker.write_text(VERSION,encoding="ascii")
    finally:
        temp.unlink(missing_ok=True)
    return dest

class Installer(QDialog):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Установка IWEELEES STUDIO")
        self.setFixedWidth(570)
        v=column(self,14,24)
        badge=label("")
        badge.setPixmap(ui.mark(52))
        v.addLayout(uirow(badge,brand(),None,label("Windows   /   x64","muted")))
        v.addWidget(label("Установка студии   ·   "+VERSION,"h1"))
        v.addWidget(label("Для текущего пользователя Windows. Закрой предыдущую версию перед обновлением.","muted",True))
        v.addWidget(label(str(INSTALL),"hint",True))
        self.short=ui.Check("Создать ярлык на рабочем столе")
        self.short.setChecked(True)
        self.open_after=ui.Check("Открыть студию после установки")
        self.open_after.setChecked(True)
        v.addWidget(self.short)
        v.addWidget(self.open_after)
        v.addWidget(label("При обновлении файл приложения будет заменён. Проекты и резервные копии хранятся отдельно.","muted",True))
        caption="Обновить" if (INSTALL/APP).is_file() else "Установить"
        v.addLayout(uirow(button("Отмена",self.reject),None,button(caption,self.install,"main","import")))
    def install(self):
        target=install_files(Path(sys.executable),INSTALL)
        if self.short.isChecked():
            desktop=Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DesktopLocation))
            link=desktop/"IWEELEES Studio.lnk"
            if link.exists() and QFile.symLinkTarget(str(link)) and Path(QFile.symLinkTarget(str(link)))==target:
                pass
            elif link.exists() or not QFile.link(str(target),str(link)):
                warn(self,"Студия установлена. Ярлык не изменён. Путь к программе\n"+str(target))
        if self.open_after.isChecked():
            env=dict(os.environ,PYINSTALLER_RESET_ENVIRONMENT="1")
            subprocess.Popen([str(target)],cwd=INSTALL,env=env)
        else:
            QMessageBox.information(self,PRODUCT,"Установлено\n"+str(target))
        self.accept()

def require(ok,message):
    if not ok:
        raise RuntimeError("Самопроверка · "+message)

def wait_until(condition,timeout=20000):
    import time
    until=time.monotonic()+timeout/1000
    while not condition() and time.monotonic()<until:
        QApplication.processEvents()
        QThread.msleep(8)
    require(condition(),"Тайм-аут фоновой операции")


def check_nova(win,k):
    panel=win.nova_panel
    require(panel.tid==k and not panel.send.isEnabled(),"Nova без модели")
    panel.scan_text()
    require("Строк — 1" in panel.view.toPlainText(),"Локальный разбор без Ollama")
    panel.ask.setPlainText("Мои слова\nМои слова")
    panel.scan_text()
    require("×2" in panel.view.toPlainText(),"Локальные повторы")
    panel.ask.clear()
    panel.remember.setChecked(True)
    panel.memory.append(k,"набросок","идея")
    panel.restore_history()
    require("набросок" in panel.view.toPlainText(),"Память Nova")
    panel.bind(None)
    require(not panel.view.toPlainText() and not panel.remember.isChecked(),"Изоляция памяти")
    panel.bind(k)
    require(panel.remember.isChecked() and "идея" in panel.view.toPlainText(),"Возврат к проекту")
    panel.memory.clear(k)
    panel.remember.setChecked(False)
    if os.environ.get("GITHUB_ACTIONS")=="true":
        check_nova_http(panel,k)


def check_nova_http(panel,k):
    # Only a loopback test double on the Windows runner. No model or customer service required.
    from http.server import BaseHTTPRequestHandler, HTTPServer
    import threading
    import nova_panel
    requests=[]
    config={"cloud":False,"empty":True}
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):
            pass

        def do_GET(self):
            requests.append((self.path,None))
            models=[] if config["empty"] else [{"name":core.MODEL},{"name":"ignore:cloud"}]
            self.respond([{"models":models}])

        def do_POST(self):
            payload=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            requests.append((self.path,payload))
            if self.path=="/api/show":
                meta={"details":{"format":"gguf"},"capabilities":["completion"]}
                if config["cloud"]:
                    meta["remote_host"]="remote.invalid"
                self.respond([meta])
            elif self.path=="/api/chat":
                self.respond([{"message":{"content":"При"}},{"message":{"content":"вет"},"done":True}])
            elif self.path=="/api/pull":
                config["empty"]=False
                self.respond([{"status":"pulling","completed":2,"total":3},{"status":"success"}])
            else:
                self.send_error(404)

        def respond(self,values):
            raw=b"\n".join(json.dumps(v,ensure_ascii=False).encode() for v in values)+b"\n"
            self.send_response(200)
            self.send_header("Content-Type","application/x-ndjson")
            self.send_header("Content-Length",str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

    with HTTPServer(("127.0.0.1",0),Handler) as server:
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        original=nova_panel.OLLAMA
        nova_panel.OLLAMA=f"http://127.0.0.1:{server.server_port}/api/"
        def complete():
            wait_until(lambda:panel.client.op is None)
        try:
            panel.probe()
            complete()
            require(panel.connected and not panel.names and not panel.send.isEnabled(),"Ollama без моделей")
            panel.client.request("pull",{"model":core.MODEL,"stream":True})
            complete()
            require(panel.names==[core.MODEL] and panel.send.isEnabled(),"Обновление после загрузки")
            panel.ask.setPlainText("Тестовый вопрос")
            config["cloud"]=True
            panel.submit()
            complete()
            require(requests[-1]==("/api/show",{"model":core.MODEL}) and not panel.pending,
                    "Блокировка облачной модели до отправки")
            config["cloud"]=False
            panel.submit()
            complete()
            require(requests[-1][0]=="/api/chat" and requests[-1][1]["messages"][-1]["content"]=="Тестовый вопрос",
                    "Вопрос без вложения")
            require(panel.last_answer=="Привет" and not panel.memory.history(k),"Потоковый ответ без записи")
            panel.remember.setChecked(True)
            panel.attach.setChecked(True)
            panel.ask.setPlainText("Мой запрос")
            panel.submit()
            complete()
            require("Вторая строка" in requests[-1][1]["messages"][-1]["content"] and not panel.attach.isChecked(),
                    "Разовое вложение")
            require(panel.memory.history(k)==[("Мой запрос","Привет")],"Текст вложения не пишется в вопрос")
            panel.ask.setPlainText("Продолжай")
            panel.submit()
            complete()
            require(len(requests[-1][1]["messages"])==4 and
                    "Вторая строка" not in str(requests[-1][1]["messages"]),"Контекст текущего проекта")
            panel.ask.setPlainText("Стоп")
            panel.submit()
            panel.cancel()
            require(panel.pending is None and panel.client.op is None and len(panel.memory.history(k))==2,
                    "Отмена не записывает фрагмент")
        finally:
            panel.cancel()
            nova_panel.OLLAMA=original
            server.shutdown()
            thread.join(3)


def check_exports(app,win,folder,k,song):
    import struct
    flp=folder/"Demo.flp"
    flp.write_bytes(b"fake project")
    win.s.put("UPDATE track SET flp=? WHERE id=?",str(flp),k)
    rows=core.exports(flp,[])
    require(len(rows)==1 and rows[0][0],"Версия рядом с FLP")
    require(win.link_versions(k,[song,song])==1 and win.link_versions(k,[song])==0,"Привязка без дублей")
    require(core.exports(flp,[song])==[],"Уже привязанная версия")
    with wave.open(str(song),"wb") as audio:
        audio.setparams((1,2,44100,0,"NONE","not compressed"))
        second=b"".join(struct.pack("<h",round(8000*math.sin(2*math.pi*440*i/44100))) for i in range(44100))
        audio.writeframes(second*4)
    original=song.read_bytes()
    win.refresh_music()
    win.music.selectRow(0)
    win.measure()
    wait_until(lambda:win.meter is None,30000)
    require(len(win.meter_cache)==1,"Измерение WAV · "+win.measure_text.text())
    name,lufs,peak,lra=next(iter(win.meter_cache.values()))
    require(-21<lufs<-11 and -14<peak<-11 and 0<=lra<3,"Тестовый сигнал")
    require(song.read_bytes()==original,"Оригинал не изменён")
    with wave.open(str(song),"wb") as audio:
        audio.setparams((1,2,44100,0,"NONE","not compressed"))
        audio.writeframes(second*2)
    win.refresh_music()
    require(not win.meter_cache,"Изменение аудио сбрасывает показания")
    require(flp.read_bytes()==b"fake project","Исходный FLP не изменён")


def check_bandlink(win,k,folder):
    from bandlink_panel import EditLinks, ReportDialog
    win.goto(7)
    p=win.band_panel
    require(p.tid==k and not p.plan.isEnabled() and not p.href,"BandLink без адреса")
    edit_links=EditLinks(p,win.s.band,k,"Тест")
    edit_links.url.setText(bl.CABINET)
    edit_links.save()
    require(not win.s.band.url(k),"Блокировка адреса кабинета")
    edit_links.url.setText("band.link/studio-test")
    edit_links.upc.setText("036000291452")
    edit_links.phase.setCurrentIndex(1)
    edit_links.aliases["VK"].setText("bnd.lc/test-vk")
    edit_links.save()
    p.reload()
    require(p.href=="https://band.link/studio-test" and p.plan.isEnabled(),"Основная ссылка")
    p.channel.setCurrentText("VK")
    require(p.href=="https://bnd.lc/test-vk" and "Сохрани" in p.body.toPlainText(),"Кампания и пресейв")
    qr=QImage.fromData(p.png,"PNG")
    require(qr.width()==qr.height() and qr.width()>=300 and not qr.isNull(),"QR для слушателей")
    require(p.png==bl.qr_png("https://bnd.lc/test-vk"),"Адрес кампании в QR")
    p.plan_post()
    p.plan_post()
    require(win.s.one("SELECT count(*) FROM event WHERE tid=? AND channel='VK'",k)[0]==1,"Черновик без дублей")
    require(win.s.one("SELECT body FROM event WHERE tid=? AND channel='VK'",k)[0].endswith(p.href),"План с кампанией")
    data="Дата;Просмотры;Клики;Пресейвы\nДень 1;12;4;1\nДень 2;6;2;0".encode("utf-8-sig")
    report=ReportDialog(p,win.s.band,k,"Тест",data)
    report.label.setText("Проверка")
    require(report.save_button.isEnabled(),"Сопоставление столбцов BandLink")
    report.store()
    p.refresh_reports()
    require(p.stats.rowCount()==1 and p.stats.item(0,1).text()=="18","Отчёт в интерфейсе")
    other=win.s.add("Тест разделения треков")
    win.load_track(other)
    win.goto(7)
    require(not p.href and not p.png and not p.stats.rowCount(),"Другой проект без данных BandLink")
    win.goto(5)
    for i in range(win.events.rowCount()):
        if win.events.item(i,2).text().strip()=="VK":
            win.events.selectRow(i)
            break
    win.body.setPlainText("Текст")
    win.insert_bandlink()
    win.insert_bandlink()
    require(win.body.toPlainText().count("https://bnd.lc/test-vk")==1,"Ссылка проекта выбранного события")
    win.load_track(k)
    win.goto(7)
    require(p.href=="https://band.link/studio-test" and p.stats.rowCount()==1,"Возврат к проекту")
    path=folder/"bandlink.zip"
    win.s.backup(path,k)
    with zipfile.ZipFile(path) as z:
        payload=json.loads(z.read("bandlink.json"))
        require(payload["aliases"]["VK"]=="https://bnd.lc/test-vk" and payload["reports"][0]["clicks"]==6,
                "Экспорт данных BandLink")
    path=folder/"bandlink-db.zip"
    win.s.backup(path)
    with zipfile.ZipFile(path) as z:
        db_path=z.extract("studio.sqlite3",folder/"reopen")
    reopened=Store(Path(db_path).parent)
    require(reopened.band.get(k)["upc"]=="036000291452" and reopened.band.url(k,"VK")==payload["aliases"]["VK"],
            "Повторное открытие данных BandLink")
    reopened.db.close()
    win.s.put("DELETE FROM track WHERE id=?",other)


def check_commands(win,k):
    d=win.deck
    d.mode.setCurrentIndex(2)
    win.goto(0)
    for i,cmd in enumerate(("главная","проект","аудио","обложка","сниппет","план","фреш тюнс",
                            "бенд линк","чат","настройки","сведение","фл студио")):
        d.receive("Нова, открой "+cmd)
        require(win.stack.currentIndex()==i,"Переход · "+cmd+" "+d.log.toPlainText()[-160:])
    d.receive("открой конструктор")
    require(win.stack.currentIndex()==11 and win.live.tabs.currentIndex()==3,"Конструктор")
    d.receive("открой нова лайв")
    require(win.live.tabs.currentIndex()==1,"Nova Live")
    win.goto(10)
    before=win.mix.params["Vocal"]["gain"]
    d.receive("вокал тише на два")
    require(win.mix.params["Vocal"]["gain"]==before-2,"Изменение входа")
    d.receive("отмени")
    require(win.mix.params["Vocal"]["gain"]==before,"Отмена регулировки")
    d.receive("открой обложку")
    d.receive("отмени")
    require(win.stack.currentIndex()==10,"Отмена перехода")
    d.mode.setCurrentIndex(1)
    d.receive("Открой аудио")
    require(d.pending and win.stack.currentIndex()==10,"Ожидание подтверждения")
    d.accept_btn.click()
    require(win.stack.currentIndex()==2,"Подтверждение команды")
    d.mode.setCurrentIndex(0)
    d.receive("Открой сниппет")
    require(win.stack.currentIndex()==2 and not d.pending,"Подсказка без выполнения")
    d.mode.setCurrentIndex(2)
    win.nova_panel.ask.setPlainText("/открой сведение")
    win.nova_panel.submit()
    require(win.stack.currentIndex()==10,"Команда без Ollama")
    d.receive("нажми анализ")
    require(d.pending is not None and win.mix.job is None,"Защита произвольных нажатий")
    d.receive("Стоп")
    require(not d.pending,"Стоп")
    d.reject()


def check_mix(win,folder,k):
    import rack_core as rc
    import numpy as np
    from offline_voice import Recognizer
    win.goto(10)
    m=win.mix
    require(m.tid==k,"Сведение · проект")
    files=[]
    for i,f in enumerate((220,97)):
        t=np.arange(96000)/48000
        x=.21*np.sin(t*2*math.pi*f)*(.6+.4*np.sin(t*24))
        file=folder/("Сигнал"+str(i)+".wav")
        rc.wav(file,np.stack((x,.86*x),axis=1),lambda:None)
        files.append(str(file))
    m.refill(files)
    m.set_ref(0,files[1])
    m.run("three")
    wait_until(lambda:m.job is None,90000)
    require(len(m.result.get("versions",[]))==3,"Сведение · "+m.status.toolTip())
    m.blind.click()
    m.choose(1)
    require(m.style.currentIndex()==2 and not m.blind.isChecked(),"Слепой выбор")
    value=m.params["Vocal"]["pan"]
    m.controls["pan"][1].setValue(11)
    m.controls["pan"][0].click()
    m.run("analyze")
    wait_until(lambda:m.job is None,30000)
    m.accept_all()
    require(m.params["Vocal"]["pan"]==11 and m.proposal is not None,"Защищённая панорама")
    m.description.setText("Эффект телефона")
    m.create_fx()
    require(m.params["Vocal"]["cut"]==380,"Сборка эффекта")
    m.undo()
    require(m.params["Vocal"]["cut"]!=380,"Отмена эффекта")
    m.style.setCurrentIndex(1)
    m.start.setValue(.6)
    m.end.setValue(.9)
    m.run("one")
    wait_until(lambda:m.job is None,60000)
    require(len(m.result["versions"])==1,"Ручное сведение · "+m.status.toolTip())
    m.bind(None)
    m.bind(k)
    require(len(m.runs)==2,"История рендеров")
    m.past(1)
    require(len(m.result["versions"])==3,"Возврат к трём мастерам")
    m.past(0)
    require(m.params["Vocal"]["pan"]==11 and Path(m.current()["path"]).exists(),"Сохранение микса")
    rec=Recognizer()
    try:
        require(not rec.command(bytes(32000),lambda:None)[0],"Проверка Vosk")
        require(not rec.recognize(bytes(32000),lambda:None,True),"Грамматика Vosk")
    finally: rec.close()
    print("IWTEST Qt: three mix modes, blind choice, restore, plugin and local Vosk",flush=True) if sys.stdout else None


def check_vst(folder):
    import vst_export as vst
    designs=[("Voice",[vst.factory("Voice")],0xbd87ff),
             ("Echo Room",[vst.factory(k) for k in ("Bass","Color","Space")],0xd99256)]
    result=vst.export(folder,designs,lambda:None,lambda _:None)
    for name,rows,color in designs:
        title,payload=vst.compile_data(name,rows,color)
        target=folder/(title+".vst3")/"Contents"
        require((target/"Resources"/"rack.iw").read_bytes()==payload and title in result,"Пресет VST3")
        require((target/"x86_64-win"/(title+".vst3")).stat().st_size>10000,"Бинарный модуль VST3")
    try: vst.export(folder,designs,lambda:None,lambda _:None)
    except FileExistsError: pass
    else: raise AssertionError("VST3 overwrite")
    if sys.stdout: print("IWTEST VST3 two isolated previews, recipe integrity and overwrite protection",flush=True)


def checks(app):
    with tempfile.TemporaryDirectory(prefix="iw-test-",ignore_cleanup_errors=True) as temp:
        folder=Path(temp)
        s=Store(folder/"Тест музыки")
        win=Studio(s)
        require(win.stack.count()==12 and win.tid is None,"Первый запуск")
        k=s.add("Демо")
        win.load_track(k)
        win.lyrics.setPlainText("Первая строка")
        win.bpm.setValue(128)
        require(win.save() and win.song()["bpm"]==128,"Сохранение карточки")
        win.lyrics.setPlainText("Вторая строка")
        win.save()
        require(s.one("SELECT lyrics FROM revision WHERE tid=?",k)[0]=="Первая строка","История версий")
        win.search.setText("ВТОРАЯ")
        require(win.library.rowCount()==1,"Поиск по кириллице")
        for i in range(12):
            win.goto(i)
            require(win.stack.currentIndex()==i,"Раздел "+str(i))
        check_nova(win,k)
        win.goto(5)
        win.body.setPlainText("Тестовый анонс")
        win.save_event()
        require(win.events.rowCount()==1,"Календарь")
        check_bandlink(win,k,folder)
        csvdata="Период;Трек;Площадка;Прослушивания;Сумма;Валюта\n2026-01;Демо;A;20;3,25;RUB\n2026-01;Демо;A;5;1;RUB\n"
        data=parse_csv(csvdata.encode("utf-8-sig"))
        require(data[0][3:5]==(25,"4.25"),"Расчёт роялти")
        require(import_csv(s,data) and not import_csv(s,data),"Повтор отчёта")
        require(parse_csv(csvdata.encode("cp1251"))==data,"Кодировка CSV")
        win.refresh_report()
        require(win.report.rowCount()==1,"Таблица роялти")
        win.export_cover()
        cov=Path(win.song()["cover"])
        img=read_photo(cov)
        require(img.width()==3000 and img.height()==3000,"Обложка JPEG")
        win.photo=img
        require(win.render_art(220).width()==220,"Кадрирование")
        song=folder/"demo.wav"
        with wave.open(str(song),"wb") as audio:
            audio.setparams((1,2,44100,0,"NONE","not compressed"))
            audio.writeframes(b"\x00\x00"*44100)
        check_exports(app,win,folder,k,song)
        win.refresh_music()
        require(win.music.rowCount()==1,"Импорт WAV")
        movie=folder/"preview.mp4"
        cmd=clip_args(imageio_ffmpeg.get_ffmpeg_exe(),cov,song,movie,0,1)
        result=subprocess.run(cmd,capture_output=True,timeout=100,creationflags=flags)
        require(result.returncode==0 and movie.exists() and movie.stat().st_size>1500,
                "Экспорт MP4 "+result.stderr.decode(errors="replace")[-360:])
        check_commands(win,k)
        check_mix(win,folder,k)
        check_vst(folder)
        for tid,name in ((None,"db.zip"),(k,"track.zip")):
            zip_path=folder/name
            s.backup(zip_path,tid)
            with zipfile.ZipFile(zip_path) as f:
                require(f.testzip() is None and ("lyrics.txt" if tid else "studio.sqlite3") in f.namelist(),"Архив")
        with closing(sqlite3.connect(s.snapshot())) as snap:
            require(snap.execute("SELECT title FROM track").fetchone()[0]=="Демо","Копия SQLite")
        win.close()
        s.db.close()
        example=folder/"source.txt"
        example.write_text("IWEELEES",encoding="ascii")
        dest=install_files(example,folder/"Install")
        require(dest.read_bytes()==example.read_bytes(),"Копирование")
        require(install_files(example,folder/"Install")==dest,"Обновление в тестовой папке")
        demo=Installer()
        demo.close()
        app.processEvents()

def error_window(kind,exc,tb):
    if sys.stderr:
        traceback.print_exception(kind,exc,tb)
    if TEST:
        if not sys.stderr:
            Path.cwd().joinpath("selftest-error.log").write_text("".join(traceback.format_exception(kind,exc,tb)),encoding="utf-8")
        os._exit(1)
    try:
        DATA.mkdir(parents=True,exist_ok=True)
        with (DATA/"errors.log").open("a",encoding="utf8") as log:
            log.write(dt.datetime.now().isoformat()+"\n")
            traceback.print_exception(kind,exc,tb,file=log)
    except OSError:
        pass
    QMessageBox.critical(None,PRODUCT,str(exc)[:500] or "Не удалось выполнить действие.")

def main():
    app=QApplication(sys.argv[:1])
    app.setApplicationName(PRODUCT)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    app.setWindowIcon(QIcon(ui.mark(256,True)))
    sys.excepthook=error_window
    if TEST:
        if "--build-icon" in sys.argv and not FROZEN:
            ui.write_icon("studio.ico")
        checks(app)
        return 0
    if FROZEN and Path(sys.executable).resolve()!=(INSTALL/APP).resolve():
        dialog=Installer()
        dialog.exec()
        return 0
    DATA.mkdir(parents=True,exist_ok=True)
    lock=QLockFile(str(DATA/"studio.lock"))
    lock.setStaleLockTime(0)
    if not lock.tryLock(200):
        warn(None,"Студия уже открыта или нет доступа к папке данных.")
        return 1
    s=Store(DATA)
    try:
        s.snapshot()
        window=Studio(s)
        bounds=app.primaryScreen().availableGeometry()
        if bounds.width()<1420 or bounds.height()<910:
            window.showMaximized()
        else:
            window.show()
        return app.exec()
    finally:
        s.db.close()
        lock.unlock()

if __name__=="__main__":
    try:
        result=main()
    except Exception:
        if TEST:
            if sys.stderr:
                traceback.print_exc()
            else:
                Path.cwd().joinpath("selftest-error.log").write_text(traceback.format_exc(),encoding="utf8")
        else:
            if sys.platform=="win32":
                import ctypes
                ctypes.windll.user32.MessageBoxW(None,traceback.format_exc()[-1100:],PRODUCT,16)
            else:
                traceback.print_exc()
        sys.exit(1)
    sys.exit(result)
