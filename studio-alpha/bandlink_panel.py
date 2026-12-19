"""Release links, channel campaigns, QR and local report previews for BandLink."""
from __future__ import annotations

from pathlib import Path
import sqlite3

from PySide6.QtCore import Qt, QUrl, QDate, QDateTime, QSaveFile, QIODevice
from PySide6.QtGui import QDesktopServices, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QComboBox,
    QDateTimeEdit, QDialog, QFileDialog, QFormLayout, QFrame, QGridLayout, QHBoxLayout,
    QHeaderView, QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QSpinBox,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

import bandlink_core as bl
import studio_ui as ui


def note(text="", style="muted"):
    w = QLabel()
    w.setObjectName(style)
    w.setTextFormat(Qt.TextFormat.PlainText)
    w.setWordWrap(True)
    w.setText(text)
    return w


def button(title, fn, primary=False):
    w = QPushButton(title)
    if primary:
        w.setObjectName("main")
    w.setCursor(Qt.CursorShape.PointingHandCursor)
    if title in ("Открыть","Кабинет BandLink"):
        w.setObjectName("link")
        ui.decorate(w,"external","Открыть в браузере")
    elif title.startswith("Копировать"):
        ui.decorate(w,"copy")
    elif title=="В план":
        ui.decorate(w,"plan")
    elif title=="Привязать страницу":
        ui.decorate(w,"link")
    w.clicked.connect(lambda checked=False: fn())
    return w


def row(layout, *widgets):
    box = QHBoxLayout()
    for item in widgets:
        if item is None:
            box.addStretch()
        else:
            box.addWidget(item)
    layout.addLayout(box)


def field(value="", placeholder=""):
    w = QLineEdit()
    w.setText(value)
    w.setPlaceholderText(placeholder)
    w.setClearButtonEnabled(True)
    return w


def visit(parent, url):
    if not QDesktopServices.openUrl(QUrl(url)):
        QMessageBox.warning(parent, "BandLink", "Открой в браузере " + url)


def display(values):
    return ["—" if v is None else f"{v:,}".replace(",", " ") for v in values]


class EditLinks(QDialog):
    def __init__(self, parent, links, tid, title):
        super().__init__(parent)
        self.links, self.tid = links, tid
        self.setWindowTitle("BandLink  /  " + title[:60])
        self.resize(685, 580)
        data = links.get(tid)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(10)
        layout.addWidget(note("Страница релиза", "h2"))
        layout.addWidget(note("В кабинете выбери «Создать BandLink» → «Страница» → «Релиз». "
                               "Возьми ссылку для слушателей через «Поделиться»."))
        self.url = field(data["url"], "https://band.link/…")
        self.upc = field(data["upc"], "Код из FreshTunes, если уже выдан")
        self.phase = QComboBox()
        self.phase.addItems(["Релиз  ·  слушать", "Пресейв  ·  сохранить до премьеры"])
        self.phase.setCurrentIndex(int(data["presave"]))
        form = QFormLayout()
        form.addRow("Ссылка", self.url)
        form.addRow("UPC / EAN", self.upc)
        form.addRow("Текст анонса", self.phase)
        layout.addLayout(form)
        layout.addWidget(note("Кампании по каналам", "h2"))
        layout.addWidget(note("Вставь ссылки из раздела «Продвижение» → «Кампании». "
                               "Для пустых полей студия возьмёт основную ссылку."))
        self.aliases = {}
        form = QFormLayout()
        for channel in bl.CHANNELS:
            self.aliases[channel] = field(data["aliases"].get(channel, ""), "Основная ссылка")
            form.addRow(channel, self.aliases[channel])
        layout.addLayout(form)
        self.hint = note("Ссылки и UPC хранятся на этом компьютере. Этап анонса не меняет страницу в BandLink.")
        layout.addWidget(self.hint)
        row(layout, button("Кабинет BandLink",lambda:visit(self,bl.CABINET)), None,
            button("Отмена",self.reject),button("Сохранить",self.save,True))

    def save(self):
        try:
            self.links.save(self.tid,self.url.text(),self.upc.text(),self.phase.currentIndex()==1,
                            {c:w.text() for c,w in self.aliases.items()})
        except (ValueError,sqlite3.Error) as exc:
            self.hint.setText("Проверь данные. " + str(exc))
            return
        self.accept()


class ReportDialog(QDialog):
    """Select a single table within a CSV. Store counts only, never raw rows or contacts."""
    def __init__(self,parent,links,tid,title,data):
        super().__init__(parent)
        self.links,self.tid,self.data = links,tid,data
        self.rows = bl.csv_rows(data)
        self.setWindowTitle("Статистика BandLink  /  " + title[:60])
        self.resize(800,570)
        v=QVBoxLayout(self)
        v.addWidget(note("Выбери одну таблицу по этому релизу. Укажи строку заголовков и строки данных. "
                         "Для готового итога укажи один и тот же номер в обоих полях. "
                         "Сохраняются только название отчёта и суммы."))
        self.label=field("", "Период или название кампании")
        self.label.setMaxLength(100)
        v.addWidget(self.label)
        self.head=QSpinBox()
        self.first=QSpinBox()
        self.last=QSpinBox()
        self.head.setRange(1,len(self.rows)-1)
        for w in (self.first,self.last):
            w.setRange(2,len(self.rows))
        self.last.setValue(len(self.rows))
        row(v,note("Заголовки"),self.head,None,note("Данные со строки"),self.first,note("по"),self.last)
        self.sample=QPlainTextEdit()
        self.sample.setReadOnly(True)
        self.sample.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        v.addWidget(self.sample,1)
        mapping=QGridLayout()
        self.fields=[]
        for i,name in enumerate(bl.METRICS):
            w=QComboBox()
            w.setMinimumContentsLength(10)
            w.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            w.currentIndexChanged.connect(self.preview)
            self.fields.append(w)
            mapping.addWidget(note(name),0,i)
            mapping.addWidget(w,1,i)
        v.addLayout(mapping)
        self.total=note("","hint")
        v.addWidget(self.total)
        self.save_button=button("Добавить отчёт",self.store,True)
        row(v,None,button("Отмена",self.reject),self.save_button)
        self.head.valueChanged.connect(self.map_fields)
        self.first.valueChanged.connect(self.preview)
        self.last.valueChanged.connect(self.preview)
        idx=max(range(min(len(self.rows)-1,40)),key=lambda i:sum(c>=0 for c in bl.guess_columns(self.rows[i])))
        self.head.setValue(idx+1)
        self.map_fields()

    def map_fields(self,*_):
        n=self.head.value()
        headers=self.rows[n-1]
        for w,c in zip(self.fields,bl.guess_columns(headers)):
            w.blockSignals(True)
            w.clear()
            w.addItem("Пропустить")
            w.addItems([f"{i+1} · {name[:55]}" for i,name in enumerate(headers)])
            w.setCurrentIndex(c+1)
            w.blockSignals(False)
        self.first.setMinimum(n+1)
        self.last.setMinimum(n+1)
        self.first.setValue(n+1)
        self.preview()

    def selection(self):
        return (tuple(w.currentIndex()-1 for w in self.fields),self.first.value()-1,self.last.value()-1)

    def preview(self,*_):
        cols,a,b=self.selection()
        idx=sorted({self.head.value()-1, *range(a,min(len(self.rows),a+6)), b, max(0,b-1)})
        self.sample.setPlainText("\n".join(f"{i+1}   |  "+"  |  ".join(v[:80] for v in self.rows[i]) for i in idx))
        try:
            counts=bl.summary(self.rows,cols,a,b)
            self.total.setText("     ".join(n+"  "+v for n,v in zip(bl.METRICS,display(counts))))
            self.save_button.setEnabled(True)
        except ValueError as exc:
            self.total.setText(str(exc))
            self.save_button.setEnabled(False)

    def store(self):
        try:
            self.links.add_report(self.tid,self.label.text(),self.data,self.rows,*self.selection())
        except (ValueError,sqlite3.Error) as exc:
            self.total.setText(str(exc))
            return
        self.accept()


class BandPanel(QWidget):
    def __init__(self,store,artist,due_check):
        super().__init__()
        self.store,self.artist,self.due_check=store,artist,due_check
        self.links=store.band
        self.tid=None
        self.png=b""
        self.href=""
        v=QVBoxLayout(self)
        v.setContentsMargins(0,0,0,0)
        v.setSpacing(10)
        self.ident=note("","h2")
        self.edit_button=button("Привязать страницу",self.edit,True)
        row(v,self.ident,None,button("Кабинет BandLink",lambda:visit(self,bl.CABINET)),self.edit_button)
        self.guide=note()
        v.addWidget(self.guide)
        self.card=QFrame()
        self.card.setObjectName("panel")
        block=QVBoxLayout(self.card)
        block.setContentsMargins(15,14,15,14)
        self.address=field()
        self.address.setReadOnly(True)
        self.address.setObjectName("address")
        self.address.setAccessibleName("Ссылка для слушателей")
        self.address.setPlaceholderText("https://band.link/…")
        self.channel=QComboBox()
        self.channel.addItems(bl.CHANNELS)
        self.channel.currentIndexChanged.connect(self.render)
        self.kind=note("","hint")
        self.copy_upc=button("Копировать UPC",self.copy_code)
        row(block,self.channel,self.kind,None,self.copy_upc)
        self.open_button=button("Открыть",self.open_url)
        self.copy_link=button("Копировать ссылку",lambda:self.copy(self.href))
        row(block,self.address,self.open_button,self.copy_link)
        self.qr=QLabel()
        self.qr.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.qr.setFixedSize(158,158)
        self.qr.setStyleSheet("background:white;border-radius:6px")
        self.body=QPlainTextEdit()
        self.body.setReadOnly(True)
        self.body.setMinimumHeight(140)
        self.body.setPlaceholderText("Введи публичную ссылку. Здесь появится анонс для выбранного канала.")
        row(block,self.body,self.qr)
        self.copy_post=button("Копировать анонс",lambda:self.copy(self.body.toPlainText()))
        self.save_qr=button("Сохранить QR",self.write_qr)
        self.when=QDateTimeEdit()
        self.when.setDisplayFormat("dd.MM.yyyy HH:mm")
        self.when.setCalendarPopup(True)
        self.plan=button("В план",self.plan_post,True)
        row(block,self.copy_post,self.save_qr,None,self.when,self.plan)
        self.info=note("")
        block.addWidget(self.info)
        v.addWidget(self.card)
        self.add_csv=button("Импорт CSV",self.import_csv)
        self.delete_csv=button("Убрать отчёт",self.delete_report)
        row(v,note("Статистика страницы","h2"),None,self.delete_csv,self.add_csv)
        self.stats=QTableWidget(0,4)
        self.stats.setMinimumHeight(115)
        self.stats.setHorizontalHeaderLabels(["Период / кампания",*bl.METRICS])
        self.stats.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.stats.verticalHeader().hide()
        self.stats.verticalHeader().setDefaultSectionSize(42)
        self.stats.setShowGrid(False)
        self.stats.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.stats.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.stats.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.stats.itemSelectionChanged.connect(self.select_report)
        v.addWidget(self.stats,1)
        v.addWidget(note("Выгрузи CSV по одному релизу в разделе «Аналитика» BandLink. "
                         "Каждая строка здесь — отдельный отчёт. Прочерк означает отсутствие данных."))
        self.bind(None)

    def bind(self,tid):
        changed=self.tid!=tid
        self.tid=tid
        if changed:
            self.channel.blockSignals(True)
            self.channel.setCurrentIndex(0)
            self.channel.blockSignals(False)
        self.track=self.store.one("SELECT title,pub FROM track WHERE id=?",tid)
        self.edit_button.setEnabled(bool(self.track))
        self.add_csv.setEnabled(bool(self.track))
        self.card.setVisible(bool(self.track))
        self.reload()

    def reload(self):
        data=self.links.get(self.tid)
        self.edit_button.setText("Изменить ссылки" if data["url"] else "Привязать страницу")
        self.copy_upc.setVisible(bool(data["upc"]))
        self.ident.setText(self.artist+"  /  "+self.track["title"][:55] if self.track else "Выбери трек в «Студии»")
        if not self.track:
            self.guide.setText("Здесь можно открыть свой кабинет. Для привязки страницы открой или создай проект.")
        else:
            day=self.track["pub"]
            self.guide.setText("   ·   ".join([day or "Дата пока не указана",
                "UPC / EAN "+data["upc"] if data["upc"] else "UPC можно взять в FreshTunes",
                "Пресейв" if data["presave"] else "Релиз"]))
            now=QDateTime.currentDateTime().addSecs(3600)
            pub=QDate.fromString(day,"yyyy-MM-dd")
            if not data["presave"] and pub.isValid() and pub>now.date():
                now.setDate(pub)
            self.when.setDateTime(now)
        self.render()
        self.refresh_reports()

    def edit(self):
        if self.track:
            dlg=EditLinks(self,self.links,self.tid,self.track["title"])
            if dlg.exec()==QDialog.DialogCode.Accepted:
                self.reload()
            dlg.deleteLater()

    def render(self,*_):
        self.href=""
        self.png=b""
        self.qr.clear()
        self.body.clear()
        self.address.clear()
        self.kind.clear()
        self.info.setText("В кабинете создай страницу релиза или пресейва. Скопируй ссылку для слушателей "
                          "и нажми «Привязать страницу». Здесь появятся анонс и QR-код.")
        channel=self.channel.currentText()
        data=self.links.get(self.tid)
        if self.track and data["url"]:
            try:
                url=self.links.url(self.tid,channel)
                self.body.setPlainText(bl.release_post(self.artist,self.track["title"],self.track["pub"],data["presave"],url))
                self.href=url
                self.address.setText(url)
                self.address.setCursorPosition(0)
                self.kind.setText("Кампания" if channel in data["aliases"] else "Основная ссылка")
                self.info.setText("Время местное. «В план» сохраняет черновик, его можно отредактировать перед публикацией вручную.")
                self.png=bl.qr_png(url)
                pix=QPixmap()
                if not pix.loadFromData(self.png,"PNG"):
                    raise ValueError("Ошибка при создании QR-кода.")
                self.qr.setPixmap(pix.scaled(154,154,Qt.AspectRatioMode.KeepAspectRatio,
                                             Qt.TransformationMode.FastTransformation))
            except ValueError as exc:
                self.info.setText(str(exc))
        for item in (self.open_button,self.copy_link,self.copy_post,self.when,self.plan):
            item.setEnabled(bool(self.href))
        for w in (self.channel,self.address,self.open_button,self.copy_link,self.copy_post,self.save_qr,self.when,self.plan,self.body):
            w.setVisible(bool(self.href))
        self.qr.setVisible(bool(self.png))
        self.save_qr.setEnabled(bool(self.png))

    def copy(self,value):
        if value:
            QApplication.clipboard().setText(value)
            self.info.setText("Скопировано в буфер обмена.")

    def copy_code(self):
        self.copy(self.links.get(self.tid)["upc"])

    def open_url(self):
        if self.href:
            visit(self,bl.public_url(self.href))

    def write_qr(self):
        if not self.png:
            return
        path,_=QFileDialog.getSaveFileName(self,"Сохранить QR-код",f"BandLink-{self.tid}-{self.channel.currentText()}.png","PNG (*.png)")
        if not path:
            return
        if not path.lower().endswith(".png"):
            path+=".png"
            if Path(path).exists():
                return self.info.setText("Файл с расширением .png уже есть. Выбери другое имя.")
        out=QSaveFile(path)
        if not out.open(QIODevice.OpenModeFlag.WriteOnly) or out.write(self.png)!=len(self.png) or not out.commit():
            return self.info.setText("Не удалось сохранить QR-код. Проверь папку и место на диске.")
        self.info.setText("QR-код сохранён  ·  "+path)

    def plan_post(self):
        if not self.href or not self.tid:
            return
        channel=self.channel.currentText()
        when=self.when.dateTime().toString("yyyy-MM-dd HH:mm")
        body=self.body.toPlainText()
        if self.store.one("SELECT id FROM event WHERE tid=? AND channel=? AND due=? AND body=?",
                          self.tid,channel,when,body):
            return self.info.setText("Такой черновик уже есть в плане на выбранное время.")
        self.store.put("INSERT INTO event(tid,channel,due,body) VALUES(?,?,?,?)",self.tid,channel,when,body)
        self.due_check()
        self.info.setText("Черновик сохранён в «План»  ·  "+channel+"  ·  "+when+". Публикация вручную.")

    def refresh_reports(self):
        self.stats.setRowCount(0)
        for key,label,views,clicks,saves in self.links.reports(self.tid):
            r=self.stats.rowCount()
            self.stats.insertRow(r)
            for c,value in enumerate([label,*display([views,clicks,saves])]):
                item=QTableWidgetItem(value)
                item.setData(Qt.ItemDataRole.UserRole,key)
                item.setToolTip(value)
                self.stats.setItem(r,c,item)
        self.select_report()

    def select_report(self):
        self.delete_csv.setEnabled(bool(self.stats.selectedItems()))

    def import_csv(self):
        if not self.track:
            return
        src,_=QFileDialog.getOpenFileName(self,"Отчёт BandLink","","Таблица (*.csv *.tsv)")
        if src:
            try:
                with Path(src).open("rb") as f:
                    data=f.read(6*1024*1024+1)
                dlg=ReportDialog(self,self.links,self.tid,self.track["title"],data)
            except (OSError,ValueError) as exc:
                return QMessageBox.warning(self,"BandLink",str(exc))
            if dlg.exec()==QDialog.DialogCode.Accepted:
                self.refresh_reports()
            dlg.deleteLater()

    def delete_report(self):
        items=self.stats.selectedItems()
        if items and QMessageBox.question(self,"BandLink","Убрать выбранный отчёт из проекта? Исходный CSV сохранится.",
                QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No)==QMessageBox.StandardButton.Yes:
            self.links.remove_report(self.tid,items[0].data(Qt.ItemDataRole.UserRole))
            self.refresh_reports()
