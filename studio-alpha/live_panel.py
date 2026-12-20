"""Project watch, opt-in bus meters, MIDI control and native VST3 export."""
from __future__ import annotations
from copy import deepcopy
from pathlib import Path
import json, time, os
from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import (QWidget,QTabWidget,QPlainTextEdit,QFileDialog,QSpinBox,
                              QScrollArea,QFrame,QSizePolicy,QProgressBar)
from mix_panel import Worker
import fl_inventory as fl
import rack_core as rc
import studio_link as link
import vst_export as vst


def memo(h=100):
    w=QPlainTextEdit()
    w.setReadOnly(True)
    w.setMinimumHeight(h)
    w.setMaximumBlockCount(750)
    return w


def spin(lo,hi,default):
    w=QSpinBox()
    w.setRange(lo,hi)
    w.setValue(default)
    return w


def stamp():
    return time.strftime("%d.%m  %H:%M:%S")


class LivePanel(QWidget):
    def __init__(self,win,u):
        super().__init__()
        self.win,self.u,self.db=win,u,win.s
        self.tid=self.job=self.session=self.tip=None
        self.files=[]
        self.path=""
        self.stages=[]
        self.history=[]
        self.last_hint=""
        self.output_ok=None
        self.tabs=QTabWidget()
        self.tabs.setDocumentMode(True)
        root=u.column(self,10)
        root.addWidget(self.tabs,1)
        self.status=u.ui.ShortLabel("sub","Настрой связь с FL Studio или собери эффект для микшера.")
        self.stop_btn=u.button("Остановить",self.stop,"ghost","stop")
        self.stop_btn.setEnabled(False)
        self.stop_btn.setMaximumWidth(156)
        bar=u.uirow(self.status,self.stop_btn)
        bar.setStretch(0,1)
        root.addLayout(bar)
        for title,method in (("Проект",self.project_ui),("Nova Live",self.meter_ui),
                             ("MIDI",self.midi_ui),("Конструктор VST3",self.vst_ui)):
            page=QWidget()
            view=QScrollArea()
            view.setWidgetResizable(True)
            view.setFrameShape(QFrame.Shape.NoFrame)
            view.setWidget(page)
            method(u.column(page,13,9))
            self.tabs.addTab(view,title)
        self.watch_timer=QTimer(self)
        self.watch_timer.timeout.connect(self.tick)
        self.watch_timer.start(12000)
        self.clock=QTimer(self)
        self.clock.timeout.connect(self.listen)

    def tell(self,msg):
        self.status.setText(msg)

    def stop(self):
        if self.job: self.job.requestInterruption()

    def shutdown(self):
        self.stop_live()
        if self.job:
            self.stop()
            return False
        return True

    def launch(self,task,finish):
        if self.job: return self.tell("Дождись завершения текущей операции.")
        job=self.job=Worker(self,task)
        job.status.connect(self.tell)
        self.tell("Подготовка…")
        self.stop_btn.setEnabled(True)
        def done():
            self.job=None
            job.deleteLater()
            self.stop_btn.setEnabled(False)
            if job.error:
                self.tell(job.error)
                if self.task_kind=="export": self.result.setPlainText(job.error)
                return
            finish(job.result)
        job.finished.connect(done)
        job.start()

    def project_ui(self,v):
        u=self.u
        group,p=u.panel()
        self.title=u.ui.ShortLabel("h2")
        self.location=u.ui.ShortLabel()
        self.auto=u.ui.Check("Проверять каждые 12 с")
        self.auto.toggled.connect(self.watch)
        bar=u.uirow(self.title,u.button("Выбрать FLP",self.attach,"pill","folder"),
                    u.button("Открыть в FL",self.open_fl,"pill","external"))
        bar.setStretch(0,1)
        p.addLayout(bar)
        p.addWidget(self.location)
        p.addLayout(u.uirow(u.button("Проверить",self.scan,"main","search"),
                             u.button("Папка экспортов",self.extra_dir,"","folder"),
                             u.button("Сбросить",self.reset_dir,"ghost"),None,self.auto))
        v.addWidget(group)
        self.import_btn=u.button("Новые версии",self.import_audio,"","audio")
        self.import_btn.setEnabled(False)
        v.addLayout(u.uirow(u.label("Состояние проекта","h2"),None,
                            u.button("Поиск плагинов",self.catalog,"pill","mix"),self.import_btn))
        self.report=memo(145)
        self.report.setPlaceholderText("После проверки здесь появятся плагины, пути сэмплов, дубликаты и данные микшера из сохранённого проекта FL Studio.")
        v.addWidget(self.report,3)
        v.addWidget(u.label("Изменения между проверками","h2"))
        self.log=memo()
        self.log.setPlaceholderText("Последние 30 снимков с изменениями хранятся в карточке трека.")
        v.addWidget(self.log,2)

    def get(self,key,default=""):
        return self.db.get(f"fl.6.{self.tid}.{key}",default) if self.tid else default

    def put(self,key,value):
        if self.tid: self.db.setting(f"fl.6.{self.tid}.{key}",value)

    def bind(self,tid):
        if self.tid!=tid:
            self.stop_live()
            self.stages=[]
            self.phrase.clear()
            self.name.clear()
            self.result.clear()
            self.tips.clear()
            self.output_ok=None
            self.names()
            self.auto.blockSignals(True)
            self.auto.setChecked(False)
            self.auto.blockSignals(False)
            self.tid=tid
            self.path=None
        self.sync()

    def sync(self):
        song=self.win.song()
        path=(song["flp"] or "") if song else ""
        if path!=self.path:
            self.path=path
            self.history=json.loads(self.get("history","[]"))
            self.log.setPlainText("\n\n".join(self.history))
            self.report.clear()
            self.files=[]
            self.import_btn.setEnabled(False)
            self.import_btn.setText("Новые версии")
            self.auto.blockSignals(True)
            self.auto.setChecked(bool(path) and self.get("auto")=="1")
            self.auto.blockSignals(False)
            self.auto.setEnabled(bool(path))
        self.title.setText(Path(path).name if path else "Подключи проект FL Studio")
        self.location.setText("Экспорты   /   "+(self.get("folder") or (str(Path(path).parent) if path else "рядом с файлом FLP")))

    def attach(self):
        if self.tid: self.win.attach()
        else: self.win.attach_new()
        self.sync()

    def open_fl(self):
        if self.path: self.win.open_fl()
        else: self.tell("Сначала выбери FLP.")

    def extra_dir(self):
        if not self.path: return self.tell("Сначала выбери FLP.")
        path=QFileDialog.getExistingDirectory(self,"Папка с готовым аудио")
        if path:
            self.put("folder",path)
            self.sync()
            self.scan()

    def reset_dir(self):
        self.put("folder","")
        self.sync()
        if self.path: self.scan()

    def tick(self):
        if not self.auto.isChecked() or self.job: return
        self.sync()
        if self.path and self.auto.isChecked(): self.scan(True)

    def watch(self,on):
        self.put("auto","1" if on else "0")
        if on: self.tick()

    def catalog(self):
        if not self.win.tid: return self.tell("Сначала открой проект.")
        self.win.goto(10)
        if self.win.stack.currentIndex()==10: self.win.mix.tabs.setCurrentIndex(4)

    def scan(self,quiet=False):
        if self.job: return self.tell("Дождись завершения текущей операции.")
        self.sync()
        key,path=self.tid,self.path
        if not path: return self.tell("Сначала выбери файл FLP.")
        linked=[r[0] for r in self.db.rows("SELECT path FROM audio WHERE tid=?",key)]
        extra=self.get("folder")
        available=sum(self.win.mix.plugins,[])
        previous=json.loads(self.get("snapshot","{}"))
        def finish(result):
            self.sync()
            if (key,path)!=(self.tid,self.path) or extra!=self.get("folder"):
                return self.tell("Проект сменился. Проверь его ещё раз.")
            current,diff,self.files,report=result
            if current!=previous: self.put("snapshot",json.dumps(current,ensure_ascii=False))
            if diff:
                self.history=([stamp()+"\n"+"\n".join(diff[:100])]+self.history)[:30]
                self.put("history",json.dumps(self.history,ensure_ascii=False))
                self.log.setPlainText("\n\n".join(self.history))
                if quiet and self.win.stack.currentIndex()!=11:
                    self.win.status.setText("FL Studio · есть изменения")
            if self.report.toPlainText()!=report: self.report.setPlainText(report)
            self.import_btn.setEnabled(bool(self.files))
            self.import_btn.setText(f"Новые версии · {len(self.files)}")
            self.tell(f"{stamp()}   /   Изменений {len(diff)}   ·   Доступно для импорта {len(self.files)}")
        self.task_kind="scan"
        self.launch(lambda check,status:link.snapshot(path,linked,extra,available,previous,check),finish)

    def import_audio(self):
        self.sync()
        if self.files:
            self.win.choose_exports(self.tid,self.path,self.files)
            self.scan()

    def meter_ui(self,v):
        u=self.u
        self.mode=u.combo(["Наблюдатель","Консультант","Звукорежиссёр"])
        self.mode.currentIndexChanged.connect(self.clear_tip)
        self.toggle=u.button("Включить Live",self.start_stop,"main","live")
        v.addLayout(u.uirow(u.label("Сигнал из плагинов","h2"),None,self.mode,self.toggle))
        v.addWidget(u.label("Включи Live, затем в окне VST3 от IWEELEES выбери Vocal, Beat или Master. "
                           "Оставь окно эффекта открытым. Для анализа используется локальный моносигнал, аудиофайл не записывается.","sub",True))
        self.meters=[]
        for name in ("Вокал","Бит","Мастер"):
            card,p=u.panel(7,13)
            bar=QProgressBar()
            bar.setRange(0,600)
            bar.setTextVisible(False)
            bar.setValue(0)
            read=u.ui.ShortLabel("sub","Ожидание сигнала")
            meter=u.uirow(u.label(name+"    ","h2"),read)
            meter.setStretch(1,1)
            p.addLayout(meter)
            p.addWidget(bar)
            v.addWidget(card)
            self.meters.append((read,bar))
        self.tip_line=u.label("В режиме наблюдения работают только индикаторы.","sub",True)
        v.addWidget(self.tip_line)
        self.tips=memo(76)
        self.tips.setPlaceholderText("Подсказки Nova за текущий сеанс")
        v.addWidget(self.tips,1)
        self.dest=spin(0,125,1)
        self.dest.setSpecialValueText("Master")
        self.trim=u.button("Приглушить",self.apply,"","mix","Убавить фейдер микшера на 0,03 по шкале FL")
        self.trim.setEnabled(False)
        v.addLayout(u.uirow(u.label("Дорожка FL","field"),self.dest,self.trim,
                            u.button("Отменить",lambda:self.send(6),"ghost"),None,
                            u.button("Настроить MIDI",lambda:self.tabs.setCurrentIndex(2),"pill","arrow")))

    def clear_tip(self,*_):
        self.tip=None
        self.last_hint=""
        self.trim.setEnabled(False)
        self.tip_line.setText(["В режиме наблюдения работают только индикаторы.",
                               "Nova следит за пиками и пересечением вокала с битом.",
                               "Для применения подсказки укажи дорожку в FL и подтверди изменение."][self.mode.currentIndex()])

    def start_stop(self):
        if self.session: return self.stop_live()
        try: self.session=link.Live()
        except OSError as e: return self.tell(str(e))
        self.toggle.setText("Выключить Live")
        self.tips.clear()
        self.nav_mark(True)
        self.last_rows=[None]*3
        self.seen=[0.]*3
        self.last_at=0
        self.clock.start(130)
        self.tell("Live включён. Подключи эффект на нужной дорожке в FL Studio.")

    def nav_mark(self,active):
        if len(self.win.nav)>11:
            self.win.nav[11].setText("FL Studio   ●" if active else "FL Studio")

    def stop_live(self):
        if not self.session: return
        self.clock.stop()
        self.session.close()
        self.session=None
        self.nav_mark(False)
        self.clear_tip()
        self.toggle.setText("Включить Live")
        for read,bar in self.meters:
            read.setText("Ожидание сигнала")
            bar.setValue(0)
        self.tell("Сеанс Nova Live завершён.")

    def listen(self):
        if not self.session: return
        now=time.monotonic()
        for i,r in enumerate(self.session.poll()):
            read,bar=self.meters[i]
            if r:
                self.last_rows[i]=r
                self.seen[i]=now
                read.setText(f"Пик {r['peak']:.1f} dBFS     /     RMS {r['rms']:.1f} dBFS     /     Нагрузка эффекта {r['cpu']:.1f}%")
                bar.setValue(max(0,min(600,int(600+r["peak"]*10))))
            elif self.last_rows[i] and now-self.seen[i]>.65:
                self.last_rows[i]=None
                read.setText("Ожидание сигнала")
                bar.setValue(0)
        mode=self.mode.currentIndex()
        if not mode: return
        item=link.advice(self.last_rows)
        if item:
            role=("Вокал","Бит","Мастер")[item[0]]
            msg=role+"   /   "+item[1]
            if msg!=self.last_hint and now-self.last_at>1.5:
                self.tips.appendPlainText(stamp()+"   ·   "+msg)
                self.last_hint=msg
                self.last_at=now
            self.tip_line.setText(msg)
        else: self.tip_line.setText("Пока нет замечаний по пикам и пересечению частот." if any(self.last_rows) else "Ожидание сигнала")
        self.tip=item
        self.trim.setEnabled(bool(item) and mode==2)

    def apply(self):
        item=self.tip
        if not item or self.mode.currentIndex()!=2: return
        self.send(8,("Вокал","Бит","Мастер")[item[0]])

    def midi_ui(self,v):
        u=self.u
        card,p=u.panel()
        p.addLayout(u.uirow(u.label("Подключение FL Studio","h2"),None,
                            u.button("Экспорт скрипта",self.script,"pill","save")))
        p.addWidget(u.label("1. В пользовательской папке FL Studio выбери Settings → Hardware. Здесь появится папка IWEELEES со скриптом.\n"
                            "2. В FL Studio открой MIDI Settings и обнови список скриптов. Для входа отдельного виртуального MIDI-кабеля включи Enable и выбери IWEELEES Nova Live 0.6.\n"
                            "3. Выбери здесь выход того же кабеля. Не используй порт синтезатора. Нужны канал 16 и CC 110–116.","sub",True))
        self.device=u.combo(["Выбери MIDI-выход"])
        self.device.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed)
        self.device.currentIndexChanged.connect(self.forget_port)
        p.addLayout(u.uirow(self.device,u.button("Обновить порты",self.ports,"","search")))
        v.addWidget(card)
        v.addLayout(u.uirow(u.button("Старт",lambda:self.send(1),"","play"),
                            u.button("Стоп",lambda:self.send(2),"","stop"),
                            u.button("Список плагинов",lambda:self.send(7),"pill","list"),None,
                            u.button("Отменить изменение",lambda:self.send(6),"ghost")))
        group,p=u.panel()
        self.track=spin(0,125,1)
        self.track.setSpecialValueText("Master")
        self.slot=spin(1,10,1)
        self.param=spin(0,16383,0)
        self.amount=spin(0,127,64)
        self.which=u.combo(["Громкость","Панорама","Параметр эффекта"])
        self.which.currentIndexChanged.connect(self.parameter)
        self.parameter(0)
        p.addLayout(u.uirow(u.field_box("Дорожка FL",self.track),u.field_box("Управление",self.which),
                             u.field_box("Слот",self.slot),u.field_box("Параметр",self.param),
                             u.field_box("Значение",self.amount)))
        p.addLayout(u.uirow(u.label("Шкала 0–127. Центр панорамы 64. Нумерация параметров с нуля.","muted",True),
                             None,u.button("Отправить",lambda:self.send(3+self.which.currentIndex()),"main","arrow")))
        v.addWidget(group)
        self.transcript=memo(75)
        self.transcript.setPlaceholderText("Журнал отправки. Для проверки результата открой Script output в FL Studio.")
        v.addWidget(self.transcript,1)

    def forget_port(self,*_):
        self.output_ok=None

    def parameter(self,i):
        self.slot.setEnabled(i==2)
        self.param.setEnabled(i==2)

    def script(self):
        folder=QFileDialog.getExistingDirectory(self,"Выбери папку Settings → Hardware")
        if not folder: return
        path=Path(folder)/"IWEELEES"/"device_IWEELEES.py"
        try:
            path.parent.mkdir(exist_ok=True)
            with path.open("x",encoding="utf8") as f: f.write(fl.BRIDGE)
        except FileExistsError: return self.tell("Скрипт уже есть. Сохрани старый файл отдельно, чтобы добавить новый.")
        except OSError as e: return self.tell(str(e))
        self.transcript.appendPlainText("Скрипт сохранён   /   "+str(path))

    def ports(self):
        self.device.clear()
        self.device.addItem("Выбери MIDI-выход")
        for index,name in link.ports(): self.device.addItem(name,index)
        if self.device.count()==1: self.tell("MIDI-выходов нет. Подключи отдельный виртуальный порт.")

    def send(self,kind,role=""):
        port=self.device.currentData()
        if port is None:
            self.tabs.setCurrentIndex(2)
            return self.tell("Обнови порты и выбери отдельный выход для FL Studio.")
        out=port,self.device.currentText()
        t=self.dest.value() if kind==8 else self.track.value()
        s,p,a=self.slot.value()-1,self.param.value(),self.amount.value()
        action={1:"Воспроизведение",2:"Стоп",3:f"Громкость {a}/127",4:f"Панорама {a}/127",
                5:f"Слот {s+1}, параметр {p} → {a}/127",6:"Отмена последнего изменения скрипта",
                7:"Снимок плагинов в Script output",8:role+" · убавить фейдер на 0,03"}[kind]
        if kind in (3,4,5,8): action+=f"   /   Дорожка {t or 'Master'}"
        if out!=self.output_ok or kind in (3,4,5,6,8):
            if not self.u.yes(self,action+"\n\nПорт «"+out[1]+"» подключён к скрипту IWEELEES в нужном проекте FL Studio?"): return
            self.output_ok=out
        if kind==8 and (not self.tip or not self.session or self.mode.currentIndex()!=2 or role!=("Вокал","Бит","Мастер")[self.tip[0]]):
            return self.tell("Сигнал изменился. Команда отменена.")
        try: link.midi(*out,kind,t,s,p,a)
        except (OSError,ValueError) as e: return self.tell(str(e))
        self.transcript.appendPlainText(stamp()+"    "+out[1]+"    /    "+action)
        self.tell("Отправлено · "+action+". Проверь результат в FL Studio.")

    COLORS=(0xb28aff,0x65baff,0x6adde0,0xffb16f,0xf87bb4,0xbcc9fa)
    def vst_ui(self,v):
        u=self.u
        group,p=u.panel(8,15)
        self.source=u.combo([*vst.FAMILY,"Мой вокал","Мой бит","Мой мастер"])
        self.source.setMinimumWidth(146)
        self.source.currentIndexChanged.connect(self.source_changed)
        self.color=u.combo(["Аметист","Сапфир","Мята","Янтарь","Роза","Серебро"])
        self.color.setMinimumWidth(128)
        self.color.currentIndexChanged.connect(self.swatch)
        self.name=u.edit("Например, Velvet")
        self.name.setMaxLength(40)
        self.phrase=u.edit("Опиши звучание, например «тёплый вокал с эхом»")
        self.phrase.returnPressed.connect(self.add)
        self.tint=u.label("●")
        self.swatch(0)
        self.summary=u.ui.ShortLabel("sub")
        p.addLayout(u.uirow(self.tint,u.label("IWEELEES   /   VST3","kicker"),None,u.label("Windows   ·   x64","muted")))
        p.addLayout(u.uirow(u.field_box("Название плагина",self.name),u.field_box("Основа",self.source),
                            u.field_box("Цвет панели",self.color)))
        p.addWidget(self.summary)
        p.addLayout(u.uirow(self.phrase,u.button("Добавить этап",self.add,"","plus")))
        v.addWidget(group)
        line,c=u.panel(8,14)
        c.addLayout(u.uirow(u.label("Цепочка обработки","h2"),None,
                            u.button("Убрать этап",self.pop,"ghost"),u.button("Сбросить",self.reset,"ghost")))
        self.chain=[]
        for i in range(3):
            w=u.ui.ShortLabel("sub")
            self.chain.append(w)
            c.addWidget(w)
        self.names()
        c.addLayout(u.uirow(u.button("Создать VST3",self.build_one,"main","save"),
                            u.button("Создать 6 фирменных эффектов",self.family,"pill","folder"),None))
        v.addWidget(line)
        self.result=memo(78)
        self.result.setPlaceholderText("Каждый эффект пройдёт проверку на тестовом сигнале в отдельном процессе. Здесь появятся пик, время отклика и нагрузка.")
        v.addWidget(self.result,1)
        v.addWidget(u.label("Выбери доступную для записи папку VST3. Добавь её в Plugin Manager в FL Studio и запусти поиск. "
                            "Переноси папку .vst3 целиком, включая Contents. Для нового эффекта используй уникальное название.","muted",True))
        self.source_changed(0)

    def swatch(self,i):
        self.tint.setStyleSheet(f"color:#{self.COLORS[i]:06x}; font-size:21px;")

    def source_changed(self,i):
        titles=("Вокал · ясность, плотность и контроль свистящих","Пространство · эхо и широкий ревербератор",
                "Низ · упругий бас и насыщение","Окраска · мягкое насыщение и компрессия",
                "Мастер · лёгкая коррекция и лимитер","Нейтральные настройки для своей цепочки",
                "Вокал из раздела «Сведение»","Бит из раздела «Сведение»","Мастер из раздела «Сведение»")
        self.summary.setText(titles[i])

    def names(self):
        for i,w in enumerate(self.chain):
            if i<len(self.stages): name=self.stages[i][0]
            elif i==0: name="Добавь этап или создай плагин сразу из выбранной основы."
            else: name="Свободно"
            w.setText(f"0{i+1}     /     "+name)

    def stage(self):
        i=self.source.currentIndex()
        name=self.source.currentText()
        if name in vst.FAMILY: row=vst.factory(name)
        else:
            if not self.tid: raise ValueError("Открой проект для копирования настроек сведения.")
            row=deepcopy(self.win.mix.params[rc.BUSES[i-len(vst.FAMILY)]])
        phrase=self.phrase.text().strip()
        if phrase: row=rc.design(phrase,row,self.win.bpm.value())
        return (name+("   ·   "+phrase if phrase else ""),row)

    def add(self):
        if len(self.stages)>=3: return self.tell("В одной цепочке до трёх этапов.")
        try: stage=self.stage()
        except ValueError as e: return self.tell(str(e))
        self.stages.append(stage)
        self.names()
        self.phrase.clear()
        self.tell("Этап добавлен. Можно сменить основу и добавить следующий.")

    def pop(self):
        if self.stages: self.stages.pop()
        self.names()

    def reset(self):
        self.stages=[]
        self.phrase.clear()
        self.names()

    def build_one(self):
        try:
            stages=self.stages or [self.stage()]
            if self.stages and self.phrase.text().strip():
                return self.tell("Нажми «Добавить этап» или очисти описание перед сборкой.")
            name=self.name.text().strip()
            if not name:
                if self.stages or self.phrase.text().strip() or self.source.currentText() not in vst.FAMILY:
                    return self.tell("Дай эффекту уникальное название, чтобы его можно было найти в FL Studio.")
                name=self.source.currentText()
            design=(name,[row for _,row in stages],self.COLORS[self.color.currentIndex()])
            vst.compile_data(*design)
        except ValueError as e: return self.tell(str(e))
        self.write([design])

    def family(self):
        self.write([(n,[vst.factory(n)],self.COLORS[i]) for i,n in enumerate(vst.FAMILY)])

    def write(self,designs):
        if self.job: return self.tell("Дождись завершения операции.")
        start=Path(os.environ.get("LOCALAPPDATA",""))/"Programs"/"Common"/"VST3"
        folder=QFileDialog.getExistingDirectory(self,"Папка для новых эффектов VST3",str(start) if start.is_dir() else "")
        if not folder: return
        if self.job: return self.tell("Идёт проверка проекта. Повтори через несколько секунд.")
        self.task_kind="export"
        self.result.setPlainText("Проверяю обработку звука…")
        def finish(result):
            self.result.setPlainText(result)
            self.tell("Готово. Теперь запусти поиск плагинов в FL Studio.")
        self.launch(lambda check,status:vst.export(folder,designs,check,status),finish)
