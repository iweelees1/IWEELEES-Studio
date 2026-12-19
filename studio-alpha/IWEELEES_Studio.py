# -*- coding: utf-8 -*-
"""IWEELEES STUDIO 0.1.0 • локальная сборка и настольная студия.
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

VERSION = "0.1.0"
ARTIST = "IWEELEES"
PRODUCT = "IWEELEES STUDIO"
SETUP = "IWEELEES_STUDIO_Setup.exe"
APP = "IWEELEES_STUDIO.exe"
FROZEN = bool(getattr(sys, "frozen", False))
LOCAL = Path(os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "share"))
INSTALL = LOCAL / "Programs" / "IWEELEES Studio"
DATA = LOCAL / "IWEELEES Studio" / "Data"
REQ = ("PySide6==6.8.3", "pyinstaller==6.13.0", "imageio-ffmpeg==0.6.0")
TEST = "--self-test" in sys.argv
flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)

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
        print("2/4  Проверка исходников", flush=True)
        call(py, "-I", appfile, "--self-test")
        print("3/4  Упаковка приложения", flush=True)
        call(py, "-I", "-m", "PyInstaller", "--onefile", "--windowed", "--noupx", "--noconfirm",
             "--name", Path(SETUP).stem, "--collect-all", "imageio_ffmpeg", "--exclude-module", "tkinter",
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
    QProcess, QStandardPaths, QTimer, QBuffer, QByteArray, QRect, QThread, Signal)
from PySide6.QtGui import (QColor, QPainter, QLinearGradient, QPen, QFont, QFontMetrics, QPixmap,
    QImage, QImageReader, QIcon, QDesktopServices, QKeySequence, QShortcut, QTextCursor)
from PySide6.QtWidgets import (QApplication, QWidget, QMainWindow, QDialog, QLabel, QPushButton, QFrame,
    QHBoxLayout, QVBoxLayout, QGridLayout, QFormLayout, QStackedWidget, QLineEdit, QPlainTextEdit,
    QComboBox, QSpinBox, QSlider, QCheckBox, QFileDialog, QInputDialog, QMessageBox, QListWidget,
    QListWidgetItem, QProgressBar, QScrollArea, QDateEdit, QDateTimeEdit, QSplitter, QSizePolicy,
    QAbstractItemView, QTableWidget, QTableWidgetItem, QHeaderView)
from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest, QNetworkProxy, QNetworkReply
import imageio_ffmpeg

STAGES = ["Идея","Аранжировка","Запись","Сведение","Мастеринг","Готов к релизу","На модерации","Выпущен"]
CHANNELS = ["Задача","Релиз","Telegram","VK","YouTube Shorts","Instagram Reels"]
AUDIO = {".mp3",".wav",".flac",".m4a",".ogg",".aac",".aiff"}
PALETTES = [
    ("Полярная ночь", "#161035","#7341cb","#93ebff"),
    ("Плёнка", "#2a0e1a","#cb432e","#ffd4a3"),
    ("Индиго", "#080f29","#2342ae","#d6d6ff"),
    ("Графит", "#07070a","#43434a","#e8ebf2")]
STYLE = """
QWidget { background:#101018; color:#f1eff8; font:10pt 'Segoe UI'; }
QFrame#side {background:#171624; border-right:1px solid #2b293b;}
QFrame#player {background:#1b1929; border-top:1px solid #39344b;}
QFrame#panel {background:#1c1b2a; border:1px solid #302e43; border-radius:14px;}
QLabel, QCheckBox { background:transparent; }
QLabel#h1 {font:700 19pt 'Segoe UI';}
QLabel#h2 {font:600 12pt 'Segoe UI';}
QLabel#brand {font:800 15pt 'Segoe UI'; color:#cdb6ff; letter-spacing:2px;}
QLabel#muted {color:#ada9c6; font:9pt 'Segoe UI';}
QLabel#hint {color:#c5b4ff; font:600 10pt 'Segoe UI';}
QPushButton {background:#29263c; color:#efebff; padding:9px 13px; border:1px solid #383450; border-radius:8px;}
QPushButton:hover {background:#403657; border-color:#8165bf;}
QPushButton:pressed {background:#4d3783;}
QPushButton:disabled {color:#9893a7; background:#24222e;}
QPushButton#main {background:#7750d7; color:white; border:1px solid #926cea; font-weight:600;}
QPushButton#main:hover {background:#8965e8;}
QPushButton#nav {background:transparent; border:none; text-align:left; padding:12px; color:#bab6ce;}
QPushButton#nav:hover {background:#242037;}
QPushButton#nav:checked {background:#392863; color:#f3edff; font-weight:600;}
QPushButton:focus, QPlainTextEdit:focus, QLineEdit:focus, QComboBox:focus {border:1px solid #ae8bff;}
QLineEdit,QPlainTextEdit,QSpinBox,QDateEdit,QDateTimeEdit,QComboBox {
    background:#1e1d2d; padding:8px; border-radius:7px; border:1px solid #38354e; selection-background-color:#614695;}
QComboBox QAbstractItemView {background:#241f37; selection-background-color:#584188;}
QListWidget,QTableWidget {background:#181723; border:1px solid #302d43; border-radius:10px; outline:0; padding:4px;}
QListWidget::item,QTableWidget::item {padding:8px; border-radius:6px;}
QListWidget::item:selected,QTableWidget::item:selected {background:#3a2d5d;color:white;}
QHeaderView::section {background:#242138; color:#cac1e4; padding:9px; border:0;}
QSlider::groove:horizontal {background:#413b5c; height:5px; border-radius:2px;}
QSlider::sub-page:horizontal {background:#a080f9; border-radius:2px;}
QSlider::handle:horizontal {width:13px; margin:-4px 0; border-radius:6px; background:#e5dcff;}
QProgressBar {border:none; background:#37314c; border-radius:3px; max-height:6px;}
QProgressBar::chunk {background:#a787ff;border-radius:3px;}
QScrollArea {border:0;}
QSplitter::handle {background:#282639;}
QToolTip {background:#312b4a; padding:6px; border:1px solid #8474b2;}
"""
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

def button(name, fn, style=""):
    b=QPushButton(name)
    b.setObjectName(style)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.clicked.connect(lambda checked=False: fn())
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
    t.verticalHeader().hide()
    t.verticalHeader().setDefaultSectionSize(42)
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
                    for p in (self.home/"Covers").glob("*.jpg"):
                        if p.is_file():
                            z.write(p,"Covers/"+p.name)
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
        self.nova_reply=None
        self.setWindowTitle(PRODUCT+"   /   "+VERSION)
        self.resize(1400,850)
        self.setMinimumSize(920,620)
        root=QWidget()
        self.setCentralWidget(root)
        base=column(root,0)
        ui=QHBoxLayout()
        ui.setSpacing(0)
        base.addLayout(ui,1)
        side=QFrame()
        side.setObjectName("side")
        side.setFixedWidth(192)
        ui.addWidget(side)
        rail=column(side,5,14)
        rail.addSpacing(9)
        rail.addWidget(label("IWEELEES","brand"))
        rail.addWidget(label("S T U D I O    /    "+VERSION,"muted"))
        rail.addSpacing(21)
        body=QWidget()
        ui.addWidget(body,1)
        work=column(body,14,19)
        self.head=label("","h1")
        self.current=label("","hint")
        self.current.setMaximumWidth(265)
        self.status=label("Локально","muted")
        work.addLayout(uirow(self.head,None,self.current,self.status,button("+  Проект",self.new_track,"main")))
        self.stack=QStackedWidget()
        work.addWidget(self.stack,1)
        self.nav=[]
        self.names=["Студия","Проект","Аудио","Обложка","Сниппет","План","FreshTunes","Nova AI","Настройки"]
        builders=[self.home_ui,self.track_ui,self.music_ui,self.cover_ui,self.video_ui,self.plan_ui,
                  self.report_ui,self.nova_ui,self.options_ui]
        for i,fn in enumerate(builders):
            if i==5:
                rail.addSpacing(14)
            if i==8:
                rail.addStretch()
            nav=button(self.names[i],lambda k=i:self.goto(k),"nav")
            nav.setCheckable(True)
            rail.addWidget(nav)
            self.nav.append(nav)
            page=QWidget()
            v=column(page)
            fn(v)
            viewport=QScrollArea()
            viewport.setWidgetResizable(True)
            viewport.setWidget(page)
            self.stack.addWidget(viewport)
        self.player_ui(base)
        self.auto=QTimer(self)
        self.auto.setInterval(700)
        self.auto.setSingleShot(True)
        self.auto.timeout.connect(self.save)
        self.reminder=QTimer(self)
        self.reminder.setInterval(60000)
        self.reminder.timeout.connect(self.due_check)
        self.reminder.start()
        self.shortcut=QShortcut(QKeySequence("Ctrl+S"),self)
        self.shortcut.activated.connect(self.save)
        self.findshortcut=QShortcut(QKeySequence("Ctrl+F"),self)
        self.findshortcut.activated.connect(self.find)
        self.search.textChanged.connect(self.refresh_home)
        self.archive.toggled.connect(self.refresh_home)
        latest=self.s.one("SELECT id FROM track WHERE archived=0 ORDER BY updated DESC,id DESC LIMIT 1")
        self.load_track(latest[0] if latest else None)
        self.goto(0)
        self.due_check()

    def goto(self,i):
        self.nav[self.stack.currentIndex()].setChecked(True)
        if i in (1,3,4) and self.tid is None:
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
        self.head.setText(self.names[i])
        self.stack.setCurrentIndex(i)
        for j,b in enumerate(self.nav):
            b.setChecked(i==j)

    def find(self):
        self.goto(0)
        self.search.setFocus()
        self.search.selectAll()

    def home_ui(self,v):
        hero=QFrame()
        hero.setObjectName("panel")
        h=column(hero,9,16)
        self.main_art=label("")
        self.main_art.setFixedSize(126,126)
        main=QVBoxLayout()
        self.main_title=label("","h1")
        self.main_title.setWordWrap(True)
        self.main_info=label("","muted",True)
        self.progress=QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setRange(0,len(STAGES)-1)
        main.addWidget(self.main_title)
        main.addWidget(self.main_info)
        main.addWidget(self.progress)
        self.quick=button("Продолжить",lambda:self.goto(1),"main")
        main.addLayout(uirow(self.quick,button("Добавить FLP",self.attach_new),button("Импорт папки",self.scan),None))
        h.addLayout(uirow(self.main_art,main))
        v.addWidget(hero)
        self.search=edit("Название, текст, жанр или заметка     Ctrl+F")
        self.archive=QCheckBox("Архив")
        v.addLayout(uirow(self.search,self.archive,button("Из моих песен",self.seed)))
        self.library=table(["Проект","Этап","BPM","Версии аудио","Дата релиза"])
        self.library.cellDoubleClicked.connect(lambda r,c:self.pick_project())
        v.addWidget(self.library,1)
        self.count=label("","muted")
        v.addLayout(uirow(self.count,None,button("Открыть",self.pick_project),button("В архив / вернуть",self.toggle_archive)))
        self.due=label("","hint",True)
        v.addWidget(self.due)

    def refresh_home(self,*args):
        text=self.search.text().strip().casefold()
        rows=self.s.rows("""SELECT t.*,(SELECT count(*) FROM audio WHERE tid=t.id) as n
                       FROM track t WHERE archived=? ORDER BY updated DESC,id DESC""",int(self.archive.isChecked()))
        rows=[r for r in rows if text in " ".join(r[k] for k in ("title","genre","lyrics","notes","flp","isrc")).casefold()]
        fill(self.library,[(r["id"],[r["title"],STAGES[r["stage"]],r["bpm"] or "—",r["n"],r["pub"] or "—"]) for r in rows])
        self.count.setText(f"Проектов в списке  ·  {len(rows)}")
        row=self.song()
        art=QImage(row["cover"]) if row and row["cover"] else QImage()
        if art.isNull():
            art=cover_art(200,"",show=False)
        self.main_art.setPixmap(QPixmap.fromImage(art.scaled(126,126,Qt.AspectRatioMode.KeepAspectRatio,
                                             Qt.TransformationMode.SmoothTransformation)))
        self.main_title.setText(row["title"][:45] if row else "Начни новый трек")
        self.main_info.setText(("   /   ".join([STAGES[row["stage"]],row["genre"] or "Без жанра",row["ton"] or "Тональность не указана"]))
                 if row else "Создай проект, выбери файл FL Studio или добавь названия своих песен.")
        self.progress.setValue(row["stage"] if row else 0)
        self.quick.setText("Продолжить" if row else "Создать")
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
        if k==self.tid:
            self.load_track(None)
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
        self.flname=label("","muted",True)
        self.notes=QPlainTextEdit()
        self.notes.setPlaceholderText("Идеи, задачи по сведению, заметки по записи…")
        self.lyrics=QPlainTextEdit()
        self.lyrics.setPlaceholderText("Текст трека…")
        v.addLayout(uirow(self.title,self.stage,label("BPM","muted"),self.bpm))
        v.addLayout(uirow(self.ton,self.genre,self.isrc,self.pub))
        v.addLayout(uirow(self.flname,None,button("Привязать FLP",self.attach),button("Открыть в FL Studio",self.open_fl)))
        grid=QGridLayout()
        grid.addWidget(label("Текст","h2"),0,0)
        grid.addWidget(label("Заметки","h2"),0,1)
        grid.addWidget(self.lyrics,1,0)
        grid.addWidget(self.notes,1,1)
        grid.setColumnStretch(0,3)
        grid.setColumnStretch(1,2)
        v.addLayout(grid,1)
        v.addLayout(uirow(button("История",self.history),button("Добавить аудио",self.add_audio),
                          button("Экспорт ZIP",lambda:self.backup(True)),None,button("Сохранить",self.save,"main")))
        for obj in (self.title,self.ton,self.genre,self.isrc,self.pub,self.lyrics,self.notes):
            obj.textChanged.connect(self.mark)
        self.bpm.valueChanged.connect(self.mark)
        self.stage.currentIndexChanged.connect(self.mark)

    def mark(self,*_):
        if self.loading or not self.tid:
            return
        self.dirty=True
        self.status.setText("Изменения…")
        self.auto.start()

    def load_track(self,tid):
        self.auto.stop()
        self.loading=True
        self.tid=tid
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
        self.lyrics.setPlainText(r["lyrics"] if r else "")
        self.notes.setPlainText(r["notes"] if r else "")
        self.flname.setText(Path(r["flp"]).name if r and r["flp"] else "FLP не привязан")
        self.flname.setToolTip(r["flp"] if r else "")
        self.current.setText(self.title.text()[:28])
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
            self.status.setText("Не сохранено")
            if self.sender() is not self.auto and not TEST:
                warn(self,exc)
            return False
        self.dirty=False
        self.current.setText(d["title"][:28])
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
            self.flname.setText(Path(path).name)
            self.flname.setToolTip(path)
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
        box=column(bar,6,13)
        self.playname=label("Выбери аудио","h2")
        self.playname.setFixedWidth(190)
        self.playbtn=button("▶",self.play_pause,"main")
        self.seek=slide(0,0,0)
        self.seek.setMinimumWidth(100)
        self.vol=slide(0,100,65)
        self.vol.setFixedWidth(106)
        self.clock=label("0:00 / 0:00","muted")
        self.vol.valueChanged.connect(lambda v:self.output.setVolume(v/100))
        self.seek.sliderMoved.connect(self.player.setPosition)
        self.seek.sliderReleased.connect(lambda:self.player.setPosition(self.seek.value()))
        self.player.durationChanged.connect(lambda d:self.seek.setRange(0,int(d)))
        self.player.positionChanged.connect(self.tick)
        self.player.playbackStateChanged.connect(lambda st:self.playbtn.setText("Ⅱ" if st==QMediaPlayer.PlaybackState.PlayingState else "▶"))
        self.player.errorOccurred.connect(lambda *a:self.status.setText("Ошибка аудио"))
        box.addLayout(uirow(self.playname,self.playbtn,button("■",self.player.stop),self.seek,self.clock,
                            label("Звук","muted"),self.vol))
        base.addWidget(bar)

    def tick(self,pos):
        if not self.seek.isSliderDown():
            self.seek.setValue(int(pos))
        self.clock.setText(clock(pos)+" / "+clock(self.player.duration()))

    def music_ui(self,v):
        self.only=QCheckBox("Только текущий проект")
        self.only.toggled.connect(self.refresh_music)
        v.addLayout(uirow(self.only,None,button("+  Добавить версии",self.add_audio,"main")))
        self.music=table(["Проект","Аудиофайл","Формат","Размер"])
        self.music.cellDoubleClicked.connect(lambda r,c:self.listen())
        v.addWidget(self.music,1)
        v.addLayout(uirow(button("▶  Слушать",self.listen,"main"),button("К проекту",self.jump_music),
                          button("Папка файла",self.open_music_folder),None,button("Отвязать",self.remove_audio)))
        v.addWidget(label("Библиотека хранит ссылки. При перемещении файла привяжи его заново.","muted",True))

    def add_audio(self):
        if not self.tid:
            return warn(self,"Сначала открой или создай проект.")
        if not self.save():
            return
        paths,_=QFileDialog.getOpenFileNames(self,"Аудио для «"+self.song()["title"]+"»","",
                                      "Музыка (*.mp3 *.wav *.flac *.ogg *.m4a *.aac *.aiff)")
        if paths:
            with self.s.db:
                self.s.db.executemany("INSERT OR IGNORE INTO audio(tid,path) VALUES(?,?)",[(self.tid,p) for p in paths])
            self.goto(2)
    def refresh_music(self,*args):
        sql="SELECT a.*,t.title FROM audio a JOIN track t ON a.tid=t.id"
        args=()
        if self.only.isChecked():
            sql+=" WHERE a.tid=?"
            args=(self.tid,)
        values=[]
        for r in self.s.rows(sql+" ORDER BY a.id DESC",*args):
            p=Path(r["path"])
            try:
                size=f"{p.stat().st_size/1048576:.1f} МБ"
            except OSError:
                size="Нет файла"
            values.append((r["id"],[r["title"],p.name,p.suffix[1:].upper(),size]))
        fill(self.music,values)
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
        self.playname.setText(p.stem[:22])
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
        self.photo_name=label("Авторский фон","muted",True)
        self.tint=combo([p[0] for p in PALETTES])
        self.zoom=slide(100,300,100)
        self.panx=slide(-100,100,0)
        self.pany=slide(-100,100,0)
        self.shade=slide(0,95,22)
        self.typography=QCheckBox("Артист и название")
        self.typography.setChecked(True)
        self.typography.toggled.connect(self.preview_cover)
        self.tint.currentIndexChanged.connect(self.preview_cover)
        layout=QVBoxLayout()
        layout.addWidget(self.photo_name)
        layout.addLayout(uirow(button("Моё фото",self.set_photo),button("Новый фон",self.art_next)))
        layout.addWidget(self.tint)
        for name,s in [("Масштаб фото",self.zoom),("По горизонтали",self.panx),("По вертикали",self.pany),("Оттенок фото",self.shade)]:
            layout.addWidget(label(name,"muted"))
            layout.addWidget(s)
            s.valueChanged.connect(self.preview_cover)
        layout.addWidget(self.typography)
        v.addLayout(uirow(self.art,layout))
        self.active_art=label("","muted",True)
        v.addWidget(self.active_art)
        v.addLayout(uirow(button("Открыть папку обложек",self.cover_folder),None,
                          button("Сохранить в проект  ·  3000 × 3000",self.export_cover,"main")))
        v.addWidget(label("Каждое сохранение создаёт новый JPEG. При смене проекта настройки кадра сбрасываются.","muted",True))
        v.addStretch()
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
        self.status.setText("JPEG сохранён")

    def video_ui(self,v):
        self.clip_art=label("")
        self.clip_art.setFixedSize(180,320)
        self.clip_art.setStyleSheet("background:#101018;border:1px solid #49405f;")
        self.clip_art.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.track_audio=QComboBox()
        self.track_audio.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.offset=QSpinBox()
        self.offset.setRange(0,7200)
        self.length=QSpinBox()
        self.length.setRange(1,90)
        self.length.setValue(15)
        self.make_btn=button("Экспорт MP4",self.render_video,"main")
        f=QFormLayout()
        f.addRow("Аудиоверсия",self.track_audio)
        f.addRow("Старт, сек.",self.offset)
        f.addRow("Длина, сек.",self.length)
        opts=QVBoxLayout()
        opts.addWidget(label("Вертикальное видео   /   9:16","h2"))
        opts.addWidget(label("Сохранённая обложка и фрагмент записи. Длительность ограничена остатком аудио.","muted",True))
        opts.addLayout(f)
        opts.addLayout(uirow(button("Обложка",lambda:self.goto(3)),button("Аудио",self.add_audio),self.make_btn))
        v.addLayout(uirow(self.clip_art,opts))
        self.video_status=label("1080 × 1920  ·  H.264  ·  AAC","hint",True)
        v.addWidget(self.video_status)
        v.addWidget(button("Запланировать пост",lambda:self.goto(5)))
        v.addStretch()
    def refresh_clip(self):
        self.track_audio.clear()
        for r in self.s.rows("SELECT * FROM audio WHERE tid=? ORDER BY id DESC",self.tid):
            self.track_audio.addItem(Path(r["path"]).name,r["path"])
        cov=self.song()["cover"]
        if cov and Path(cov).is_file():
            self.clip_art.setPixmap(QPixmap(cov).scaledToWidth(178,Qt.TransformationMode.SmoothTransformation))
        else:
            self.clip_art.setText("Нужна обложка")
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


    def plan_ui(self,v):
        self.events=table(["Когда","Трек","Площадка","Текст","Статус"])
        self.events.setMinimumHeight(130)
        self.events.itemSelectionChanged.connect(self.read_event)
        self.when=QDateTimeEdit(QDateTime.currentDateTime().addSecs(3600))
        self.when.setDisplayFormat("dd.MM.yyyy HH:mm")
        self.when.setCalendarPopup(True)
        self.where=combo(CHANNELS)
        self.dest=edit("Канал или группа")
        self.body=QPlainTextEdit()
        self.body.setPlaceholderText("Черновик поста или задача для открытого трека")
        self.body.setMaximumHeight(120)
        v.addWidget(label("Сроки по местному времени. Напоминания видны в открытой студии. Публикация вручную.","muted",True))
        v.addWidget(self.events,1)
        v.addLayout(uirow(self.when,self.where,self.dest))
        v.addWidget(self.body)
        v.addLayout(uirow(button("Новый",self.blank_event),button("Скопировать",self.copy_body),
                          button("Выполнено / вернуть",self.done_event),None,button("Сохранить",self.save_event,"main")))

    def blank_event(self):
        self.events.clearSelection()
        self.events.setCurrentCell(-1,-1)
        self.event_id=None
        self.when.setDateTime(QDateTime.currentDateTime().addSecs(3600))
        self.body.clear()
        self.dest.clear()
        self.where.setCurrentIndex(0)
    def refresh_plan(self):
        rows=self.s.rows("SELECT e.*,t.title FROM event e JOIN track t ON t.id=e.tid ORDER BY e.done,e.due")
        self.events.blockSignals(True)
        fill(self.events,[(e["id"],[e["due"],e["title"],e["channel"]+" "+e["target"],
              e["body"].splitlines()[0],"Готово" if e["done"] else "В плане"]) for e in rows])
        self.events.blockSignals(False)
        self.blank_event()
        self.due_check()
    def due_check(self):
        date=dt.datetime.now().strftime("%Y-%m-%d %H:%M")
        n=self.s.one("SELECT count(*) FROM event WHERE done=0 AND due<=?",date)[0]
        e=self.s.one("SELECT e.*,t.title FROM event e JOIN track t ON e.tid=t.id WHERE e.done=0 ORDER BY due LIMIT 1")
        self.nav[5].setText("План"+(f"   ·   {n}" if n else ""))
        self.due.setText(("Ближайшее   /   "+e["due"]+"   ·   "+e["title"][:32]+"   ·   "+e["body"][:52]) if e else "В плане пока нет открытых задач.")
    def read_event(self):
        e=self.s.one("SELECT * FROM event WHERE id=?",selected(self.events))
        if e:
            self.event_id=e["id"]
            self.when.setDateTime(QDateTime.fromString(e["due"],"yyyy-MM-dd HH:mm"))
            self.where.setCurrentText(e["channel"])
            self.dest.setText(e["target"])
            self.body.setPlainText(e["body"])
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
        self.refresh_plan()
    def copy_body(self):
        if self.body.toPlainText():
            QApplication.clipboard().setText(self.body.toPlainText())
            self.status.setText("Скопировано")
    def done_event(self):
        if self.event_id:
            self.s.put("UPDATE event SET done=1-done WHERE id=?",self.event_id)
            self.refresh_plan()

    def report_ui(self,v):
        v.addLayout(uirow(button("Открыть кабинет",lambda:QDesktopServices.openUrl(QUrl("https://freshtunes.ru/ft/account/login"))),
                          None,button("Шаблон",self.csv_template),button("Импорт CSV",self.csv_file,"main")))
        v.addWidget(label("Учёт по локальным отчётам. Валюты считаются отдельно. Синхронизации с аккаунтом нет.","muted",True))
        self.total=label("","h2",True)
        v.addWidget(self.total)
        self.report=table(["Период","Трек","Площадка","Прослушивания","Роялти"])
        v.addWidget(self.report,1)
        v.addLayout(uirow(button("Отменить выбранный импорт",self.rollback_import),None))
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

    def nova_ui(self,v):
        self.net=QNetworkAccessManager(self)
        self.net.setProxy(QNetworkProxy(QNetworkProxy.ProxyType.NoProxy))
        self.models=QComboBox()
        self.models.setEditable(True)
        self.models.addItem(self.s.get("model","qwen3"))
        self.models.setMinimumWidth(160)
        v.addLayout(uirow(label("Ollama  ·  127.0.0.1","hint"),None,self.models,button("Найти модели",lambda:self.nova(False))))
        self.answer=QPlainTextEdit()
        self.answer.setReadOnly(True)
        self.answer.setPlaceholderText("Запусти Ollama с локальной моделью. Нажми «Найти модели» и задай вопрос.")
        self.ask=QPlainTextEdit()
        self.ask.setPlaceholderText("Например, предложи три варианта припева без глагольных рифм.")
        self.ask.setMaximumHeight(116)
        self.context=QCheckBox("Добавить название и текст открытого трека")
        self.na=button("Спросить Nova",lambda:self.nova(True),"main")
        v.addWidget(self.answer,1)
        v.addWidget(self.ask)
        v.addLayout(uirow(self.context,None,button("Стоп",self.cancel_nova),self.na))
        v.addWidget(label("Каждый запрос отдельный. Nova не управляет ПК и не публикует материалы.","muted",True))
    def cancel_nova(self):
        if self.nova_reply is not None:
            self.nova_reply.abort()
    def nova(self,generate):
        if self.nova_reply is not None:
            return
        prompt=self.ask.toPlainText().strip()
        model=self.models.currentText().strip()
        if generate and (not prompt or not model):
            return warn(self,"Укажи модель и задай вопрос.")
        if generate and ("cloud" in model.lower() or "/" in model and "://" in model):
            return warn(self,"Выбери локальную модель.")
        req=QNetworkRequest(QUrl("http://127.0.0.1:11434/api/"+("generate" if generate else "tags")))
        req.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute,QNetworkRequest.RedirectPolicy.ManualRedirectPolicy)
        req.setTransferTimeout(180000 if generate else 7000)
        if generate:
            self.s.setting("model",model)
            if self.context.isChecked() and self.tid:
                prompt+="\nНазвание и исходный текст песни\n"+self.title.text()+"\n"+self.lyrics.toPlainText()
            body={"model":model,"stream":False,"system":"Ты Nova, помощник музыканта IWEELEES. Отвечай по-русски, кратко. Не утверждай, что выполнила действия в программах.","prompt":prompt}
            req.setRawHeader(b"Content-Type",b"application/json")
            reply=self.net.post(req,QByteArray(json.dumps(body,ensure_ascii=False).encode()))
        else:
            reply=self.net.get(req)
        self.nova_reply=reply
        self.na.setEnabled(False)
        self.answer.setPlainText("Ожидаю ответ Ollama…")
        def finished():
            self.na.setEnabled(True)
            self.nova_reply=None
            try:
                raw=bytes(reply.readAll())
                if reply.error()!=QNetworkReply.NetworkError.NoError:
                    raise ValueError(reply.errorString()+"\nУбедись, что Ollama запущена и модель загружена.")
                result=json.loads(raw)
                if generate:
                    self.answer.setPlainText(result.get("response") or result.get("error") or "Нет ответа.")
                else:
                    names=[m["name"] for m in result["models"] if "cloud" not in m["name"].lower() and not m.get("remote_host")]
                    self.models.clear()
                    self.models.addItems(names)
                    if model in names:
                        self.models.setCurrentText(model)
                    self.answer.setPlainText("Выбери модель для запроса." if names else "Локальные модели не найдены.")
            except Exception as exc:
                self.answer.setPlainText(str(exc))
            finally:
                reply.deleteLater()
        reply.finished.connect(finished)

    def options_ui(self,v):
        v.addWidget(label("FL Studio","h2"))
        self.fl=label(self.s.get("fl") or fl_candidates() or "Используется ассоциация Windows для .flp","muted",True)
        v.addWidget(self.fl)
        v.addLayout(uirow(button("Выбрать FL64.exe",self.set_fl),button("Автопоиск",self.reset_fl),None))
        v.addSpacing(8)
        v.addWidget(label("Хранилище","h2"))
        v.addWidget(label(str(self.s.home),"muted",True))
        v.addLayout(uirow(button("Данные",lambda:openfile(self.s.home)),button("Резервная копия ZIP",lambda:self.backup(False),"main"),None))
        v.addWidget(label("При первом запуске за день создаётся снимок SQLite в Backup. Общий ZIP включает базу и обложки. Для архива с аудио и FLP открой проект и нажми «Экспорт ZIP». Для восстановления закрой студию и верни базу и папку Covers из своего архива.","muted",True))
        v.addSpacing(8)
        v.addWidget(label("Приложение","h2"))
        v.addWidget(label("Версия "+VERSION+"   /   IWEELEES   /   Python + PySide6, SQLite, FFmpeg","muted",True))
        if FROZEN:
            v.addWidget(button("Папка программы",lambda:openfile(Path(sys.executable).parent)))
        v.addStretch()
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
        self.player.stop()
        self.cancel_nova()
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
        self.setMinimumWidth(515)
        v=column(self,14,24)
        v.addWidget(label("IWEELEES","brand"))
        v.addWidget(label("Установка студии   /   "+VERSION,"h1"))
        v.addWidget(label("Для текущего пользователя Windows. Закрой предыдущую версию перед обновлением.","muted",True))
        v.addWidget(label(str(INSTALL),"hint",True))
        self.short=QCheckBox("Создать ярлык на рабочем столе")
        self.short.setChecked(True)
        self.open_after=QCheckBox("Открыть студию после установки")
        self.open_after.setChecked(True)
        v.addWidget(self.short)
        v.addWidget(self.open_after)
        v.addWidget(label("При обновлении файл приложения будет заменён. Проекты и резервные копии хранятся отдельно.","muted",True))
        v.addLayout(uirow(button("Отмена",self.reject),None,button("Установить",self.install,"main")))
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

def checks(app):
    with tempfile.TemporaryDirectory(prefix="iw-test-",ignore_cleanup_errors=True) as temp:
        folder=Path(temp)
        s=Store(folder/"Тест музыки")
        win=Studio(s)
        require(win.stack.count()==9 and win.tid is None,"Первый запуск")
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
        for i in range(9):
            win.goto(i)
            require(win.stack.currentIndex()==i,"Раздел "+str(i))
        win.goto(5)
        win.body.setPlainText("Тестовый анонс")
        win.save_event()
        require(win.events.rowCount()==1,"Календарь")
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
        s.put("INSERT INTO audio(tid,path) VALUES(?,?)",k,str(song))
        win.refresh_music()
        require(win.music.rowCount()==1,"Импорт WAV")
        movie=folder/"preview.mp4"
        cmd=clip_args(imageio_ffmpeg.get_ffmpeg_exe(),cov,song,movie,0,1)
        result=subprocess.run(cmd,capture_output=True,timeout=100,creationflags=flags)
        require(result.returncode==0 and movie.exists() and movie.stat().st_size>1500,
                "Экспорт MP4 "+result.stderr.decode(errors="replace")[-360:])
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
    app.setWindowIcon(QIcon(QPixmap.fromImage(cover_art(128,"",show=False))))
    sys.excepthook=error_window
    if TEST:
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
