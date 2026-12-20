"""Five connected workspaces for a project mix, from dry stems to a portable effect."""
from __future__ import annotations
from pathlib import Path
from copy import deepcopy
import json, os, random, shutil, tempfile, re, time

from PySide6.QtCore import Qt, QThread, Signal, QUrl, QStandardPaths, QTimer
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (QWidget,QLabel,QCheckBox,QDoubleSpinBox,QComboBox,QFrame,
    QTabWidget,QGridLayout,QScrollArea,QSizePolicy,QFileDialog,QPlainTextEdit,QApplication)
import numpy as np
import rack_core as rc
import fl_inventory as fl


class Worker(QThread):
    status=Signal(str)
    def __init__(self,parent,task):
        super().__init__(parent)
        self.task=task
        self.error=""
        self.result=None

    def check(self):
        if self.isInterruptionRequested(): raise InterruptedError("Остановлено")

    def run(self):
        try:
            self.result=self.task(self.check,self.status.emit)
        except Exception as e:
            self.error=str(e) or type(e).__name__


class Waves(QWidget):
    def __init__(self,mix):
        super().__init__()
        self.mix=mix
        self.traces=[]
        self.setMinimumHeight(94)
        self.setMaximumHeight(152)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setToolTip("После анализа выдели фрагмент мышью. Двойной щелчок — весь трек.")

    def paintEvent(self,event):
        p=QPainter(self)
        w,h=self.width(),self.height()
        p.fillRect(self.rect(),QColor("#111119"))
        for i in range(1,12):
            p.setPen(QColor("#20202d"))
            p.drawLine(w*i//12,0,w*i//12,h)
        for i,color in enumerate(["#b18aff","#62d5ce"]):
            y=h*(2*i+1)//4
            p.setPen(QColor(color))
            p.drawText(9,y+5,("VOX","BEAT")[i])
            if len(self.traces)>i:
                data=self.traces[i]
                scale=h*.215/max(.0001,float(max(data)))
                width=max(1,(w-56)//3)
                for j in range(width):
                    k=j*len(data)//width
                    value=max(data[k:max(k+1,(j+1)*len(data)//width)])
                    delta=max(1,int(value*scale))
                    p.drawLine(50+j*3,y-delta,50+j*3,y+delta)
            else:
                p.drawLine(50,y,w-8,y)
        if self.traces:
            a,b=self.mix.start.value(),self.mix.end.value()
            if a or b:
                scale=(w-56)/(.05*len(self.traces[0]))
                x=50+int(a*scale)
                p.fillRect(x,0,max(1,(50+int(b*scale) if b else w)-x),h,QColor(160,125,255,60))
        p.end()

    def seconds(self,event):
        return .05*len(self.traces[0])*min(1,max(0,(event.position().x()-50)/max(1,self.width()-56)))

    def mousePressEvent(self,e):
        if self.traces: self.begin=self.seconds(e)

    def mouseMoveEvent(self,e):
        if self.traces and hasattr(self,"begin"):
            a,b=sorted([self.begin,self.seconds(e)])
            self.mix.start.setValue(a)
            self.mix.end.setValue(b)

    def mouseDoubleClickEvent(self,e):
        self.mix.start.setValue(0)
        self.mix.end.setValue(0)


def spin(lo,hi,step,value,unit=""):
    w=QDoubleSpinBox()
    w.setDecimals(2 if step<1 else 0)
    w.setRange(lo,hi)
    w.setSingleStep(step)
    w.setValue(value)
    w.setSuffix(" "+unit if unit else "")
    w.setKeyboardTracking(False)
    return w


def compact(box):
    box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    box.setMinimumContentsLength(4)
    box.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed)
    return box


class MixPanel(QWidget):
    def __init__(self,win,ui):
        super().__init__()
        self.win,self.ui,self.db=win,ui,win.s
        self.job=self.tid=None
        self.inputs=[]
        self.refs=[]
        self.params=rc.init()
        self.locks={k:[] for k in rc.BUSES}
        self.undo_stack=[]
        self.proposal=None
        self.result={}
        self.update_ui=False
        self.plugins=json.loads(self.db.get("mix.plugins","[[],[]]"))
        self.opened=[]
        self.bus_name="Vocal"
        self.prev=None
        self.timer=QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.save)
        c=ui.column(self,10)
        self.style=ui.combo(["Автоматически","Вручную","Вместе"])
        self.style.setAccessibleName("Режим сведения")
        self.style.currentIndexChanged.connect(self.style_hint)
        self.hint=ui.label("","muted",True)
        self.style_hint()
        self.tabs=QTabWidget()
        self.tabs.setDocumentMode(True)
        c.addLayout(ui.uirow(self.style,self.hint,None))
        c.addWidget(self.tabs,1)
        for name,setup in zip(["Дорожки","Sound Match","Пульт","Сравнение","FL Studio"],
                              [self.sources_ui,self.refs_ui,self.knobs_ui,self.compare_ui,self.fl_ui]):
            view=QScrollArea()
            view.setFrameShape(QFrame.Shape.NoFrame)
            view.setWidgetResizable(True)
            widget=QWidget()
            view.setWidget(widget)
            setup(ui.column(widget,10,10))
            self.tabs.addTab(view,name)
        self.status=ui.ui.ShortLabel("muted","Выбери сухой вокал и бит")
        self.stop_btn=ui.button("Стоп",self.stop)
        self.stop_btn.setEnabled(False)
        self.run_btn=ui.button("Свести",lambda:self.run("one"),"main","play")
        self.three_btn=ui.button("Три мастера",lambda:self.run("three"))
        self.analyze_btn=ui.button("Анализ",lambda:self.run("analyze"))
        c.addWidget(self.status)
        c.addLayout(ui.uirow(self.analyze_btn,self.stop_btn,None,self.three_btn,self.run_btn))
        for w in self.findChildren(QDoubleSpinBox):
            w.valueChanged.connect(self.defer)
        for w in [*self.inputs,self.style,self.use_base]+[r[1] for r in self.refs]:
            w.currentIndexChanged.connect(self.defer)
        self.bus.currentIndexChanged.connect(self.switch)
        self.knobs_sync()

    def style_hint(self):
        self.hint.setText(["Nova подберёт обработку. Защищённые регуляторы останутся на месте.",
                           "Мастер будет собран с твоими значениями на пульте.",
                           "Сначала нажми «Анализ». На пульте принимай правки по одной или все сразу."][self.style.currentIndex()])

    def sources_ui(self,c):
        u=self.ui
        pane,v=u.panel(9,13)
        c.addWidget(pane)
        for index,name in enumerate(["Вокал","Бит"]):
            label=u.label(name,"field")
            label.setFixedWidth(72)
            box=compact(u.combo([]))
            self.inputs.append(box)
            box.setAccessibleName(name)
            box.currentIndexChanged.connect(self.changed_sources)
            v.addLayout(u.uirow(label,box,u.button("Из файла",lambda i=index:self.browse(i))))
        self.offset=spin(-10000,10000,1,0,"мс")
        self.offset.setToolTip("Плюс задерживает вокал. Минус задерживает бит.")
        self.offset.valueChanged.connect(self.changed_sources)
        self.target=spin(-24,-8,.5,-14,"LUFS")
        self.target.setToolTip("Цель авторежима для всего трека. Измеренное значение смотри в сравнении.")
        v.addLayout(u.uirow(u.label("Сдвиг голоса","muted"),self.offset,None,u.label("Цель авто","muted"),self.target))
        self.waves=Waves(self)
        c.addWidget(self.waves,1)
        self.start=spin(0,610,.01,0,"с")
        self.end=spin(0,610,.01,0,"с")
        for s in [self.start,self.end]: s.valueChanged.connect(lambda:self.waves.update())
        self.use_base=compact(u.combo(["Вне выделения · исходники","Вне выделения · прошлый мастер"]))
        c.addLayout(u.uirow(u.label("От","muted"),self.start,u.label("до","muted"),self.end,self.use_base))
        c.addWidget(u.label("0–0 означает весь трек. После анализа выдели слово или припев на графике.","muted",True))
        self.notes=QPlainTextEdit()
        self.notes.setReadOnly(True)
        self.notes.setMinimumHeight(86)
        self.notes.setPlaceholderText("Здесь появятся синхронизация, проблемные места и пошаговые настройки эффектов.")
        c.addWidget(self.notes,2)

    def refs_ui(self,c):
        u=self.ui
        c.addWidget(u.label("Ориентиры звучания","h2"))
        c.addWidget(u.label("Добавь до четырёх треков или отдельных дорожек. Роль определяет, на что влияет пример. Для конца файла оставь 0 с.","muted",True))
        for j,role in enumerate(["Все","Vocal","Beat","Space"]):
            box=u.button("Добавить",lambda k=j:self.pick_ref(k))
            box.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Fixed)
            box.setMinimumWidth(82)
            kind=u.combo(["Все",*rc.BUSES,"Space"])
            kind.setCurrentText(role)
            start=spin(0,7200,.1,0,"с")
            end=spin(0,7200,.1,0,"с")
            self.refs.append([box,kind,start,end,""])
            c.addLayout(u.uirow(box,kind,start,end,u.button("×",lambda i=j:self.set_ref(i,""),"ghost",tip="Убрать ориентир")))
        self.amount=spin(0,100,1,65,"%")
        c.addLayout(u.uirow(u.label("Степень сходства","field"),self.amount,None))
        c.addWidget(u.label("Sound Match сравнивает тональный баланс, ширину и динамику. Space оценивает пространство по стереобазе. В готовой песне голос и бит звучат вместе, поэтому совпадение приблизительное.","muted",True))
        c.addStretch()

    def knobs_ui(self,c):
        u=self.ui
        self.bus=u.combo(rc.BUSES)
        self.bus.setAccessibleName("Канал")
        c.addLayout(u.uirow(self.bus,u.button("Принять всё",self.accept_all),u.button("Отменить",self.undo),
                            None,u.button("Открыть",self.load_preset),u.button("Сохранить",self.save_preset)))
        c.addWidget(u.label("Галочка защищает параметр от Nova. Стрелка принимает предложенное значение. Ручное изменение переводит авто в совместный режим.","muted",True))
        self.controls={}
        grid=QGridLayout()
        grid.setHorizontalSpacing(7)
        grid.setVerticalSpacing(7)
        for i,(k,name,_,unit,lo,hi,base,step) in enumerate(rc.SPEC):
            lock=u.ui.Check(name)
            lock.setToolTip("Защитить · "+name)
            box=spin(lo,hi,step,base,unit)
            box.setAccessibleName(name)
            box.setMinimumWidth(90)
            accept=u.button("←",lambda key=k:self.accept(key),"ghost",tip="Принять совет Nova")
            accept.setMaximumWidth(42)
            lock.toggled.connect(lambda state,key=k:self.protect(key,state))
            box.valueChanged.connect(lambda value,key=k:self.change(key,value))
            self.controls[k]=(lock,box,accept)
            col=(i//9)*4
            for j,w in enumerate([lock,box,accept]): grid.addWidget(w,i%9,col+j)
        grid.setColumnMinimumWidth(3,10)
        c.addLayout(grid)
        self.prediction=u.label("","muted",True)
        c.addWidget(self.prediction)
        c.addStretch()

    def compare_ui(self,c):
        u=self.ui
        self.history=compact(u.combo([]))
        self.history.activated.connect(self.past)
        self.runs=[]
        self.select=compact(u.combo([]))
        self.select.currentIndexChanged.connect(self.selected)
        self.blind=u.ui.Check("Слепой тест")
        self.blind.clicked.connect(self.shuffle)
        self.info=u.label("Сначала собери один или три мастера.","hint",True)
        c.addLayout(u.uirow(self.history,self.select,self.blind))
        c.addWidget(self.info)
        self.cards=[]
        for i in range(3):
            w,v=u.panel(6,10)
            title=u.label("","field")
            v.addLayout(u.uirow(title,None,u.button("Слушать",lambda j=i:self.play_index(j)),
                               u.button("Выбрать",lambda j=i:self.choose(j),"ghost")))
            self.cards.append((w,title))
            w.hide()
            c.addWidget(w)
        c.addLayout(u.uirow(u.button("До",lambda:self.play("before")),u.button("После",lambda:self.play("listen"),"main"),
                            u.button("Разница",lambda:self.play("delta")),u.button("Без выравнивания",lambda:self.play("path"))))
        c.addWidget(u.label("«До» и «После» выровнены по LUFS. При переключении сохраняется позиция. «Разница» воспроизводит вычитание с запасом 6 дБ.","muted",True))
        c.addLayout(u.uirow(u.button("В аудиотеку",self.keep),u.button("Взять настройки",self.recall),
                            u.button("Папка WAV",self.folder),None))
        c.addStretch()

    def fl_ui(self,c):
        u=self.ui
        pane,v=u.panel(9,14)
        c.addWidget(pane)
        v.addWidget(u.label("Nova Rack    /    Конструктор эффекта","h2"))
        self.description=u.edit("Тёплый плотный вокал с эхом")
        self.fx_bus=u.combo(rc.BUSES)
        self.description.returnPressed.connect(self.create_fx)
        v.addLayout(u.uirow(self.fx_bus,self.description,u.button("Собрать",self.create_fx,"main")))
        v.addLayout(u.uirow(u.button("Экспорт CLAP",self.export_clap),u.button("Три пресета",self.export_presets),None))
        v.addWidget(u.label("Укажи папку CLAP, затем запусти поиск в менеджере плагинов FL Studio. Добавь IWEELEES Nova Rack в микшер или Patcher и загрузи .nvr. Один экземпляр на канал.","muted",True))
        c.addLayout(u.uirow(u.button("Найти плагины",self.scan),u.button("Своя папка",self.scan_dir),
                            u.button("Прочитать FLP",self.scan_project),None))
        self.inventory=QPlainTextEdit()
        self.inventory.setReadOnly(True)
        self.inventory.setMinimumHeight(90)
        c.addWidget(self.inventory,1)
        c.addLayout(u.uirow(u.button("Мост FL Studio",self.bridge),u.button("Вставить снимок",self.paste),None))
        c.addWidget(u.label("Для открытого проекта скопируй строку IW-RACK из Script output. Сохранённый FLP можно прочитать и без моста.","muted",True))
        self.describe_plugins()

    def defer(self,*args):
        if not self.update_ui and self.tid: self.timer.start(400)

    def tell(self,message):
        self.status.setText(str(message))
        self.status.setToolTip(str(message))

    def state(self):
        return dict(sources=[x.currentData() or "" for x in self.inputs],offset=self.offset.value(),
                    refs=[[file,role.currentText(),start.value(),end.value()] for _,role,start,end,file in self.refs],
                    amount=self.amount.value(),style=self.style.currentIndex(),params=deepcopy(self.params),
                    locks=deepcopy(self.locks),target=self.target.value(),range=[self.start.value(),self.end.value()],
                    base_mode=self.use_base.currentIndex(),base=(self.current() or {}).get("path","") if self.use_base.currentIndex() else "",
                    bpm=self.win.bpm.value(),plugins=self.plugins[0])

    def save(self):
        self.timer.stop()
        if not self.tid or self.update_ui: return
        data=self.state()
        data.pop("plugins")
        data["last"]={k:v for k,v in self.result.items() if k not in ("timeline","proposal","files")}
        self.db.setting(f"mix.5.{self.tid}",json.dumps(data,ensure_ascii=False))

    def bind(self,tid):
        if tid==self.tid: return
        self.save()
        self.update_ui=True
        self.tid=tid
        self.opened=[]
        self.describe_plugins()
        self.undo_stack.clear()
        self.proposal=None
        self.waves.traces=[]
        self.waves.update()
        state=json.loads(self.db.get(f"mix.5.{tid}","{}"))
        self.params=state.get("params",rc.init())
        self.locks=state.get("locks",{k:[] for k in rc.BUSES})
        self.refill(state.get("sources",["",""]))
        for j,(_,kind,start,end,_) in enumerate(self.refs):
            ref=state.get("refs",[["",role,0,0] for role in ("Все","Vocal","Beat","Space")])[j]
            self.set_ref(j,ref[0])
            kind.setCurrentText(ref[1])
            start.setValue(ref[2])
            end.setValue(ref[3])
        self.style.setCurrentIndex(state.get("style",0))
        for key,default in (("target",-14),("amount",65),("offset",0)): getattr(self,key).setValue(state.get(key,default))
        self.start.setValue(state.get("range",[0,0])[0])
        self.end.setValue(state.get("range",[0,0])[1])
        self.use_base.setCurrentIndex(state.get("base_mode",0))
        self.result=state.get("last",{})
        self.runs=json.loads(self.db.get(f"mix.history.{tid}","[]"))
        self.fill_history()
        self.notes.setPlainText(self.result.get("report",""))
        self.blind.setChecked(False)
        self.shuffle()
        self.knobs_sync()
        self.tabs.setCurrentIndex(0)
        self.tell("Выбери две дорожки и нажми «Анализ» или «Свести»")
        self.update_ui=False

    def refill(self,paths=None):
        if paths is None: paths=[x.currentData() or "" for x in self.inputs]
        linked=[x[0] for x in self.db.rows("SELECT path FROM audio WHERE tid=? ORDER BY id DESC",self.tid)]
        for box,path in zip(self.inputs,paths):
            box.blockSignals(True)
            box.clear()
            box.addItem("Выбрать из проекта…","")
            for file in dict.fromkeys([*linked,path]):
                if file: box.addItem(Path(file).name,file)
            box.setCurrentIndex(max(0,box.findData(path)))
            box.setToolTip(path)
            box.blockSignals(False)

    def changed_sources(self,*args):
        self.proposal=None
        self.waves.traces=[]
        self.waves.update()
        self.knobs_sync()
        for box in self.inputs: box.setToolTip(box.currentData() or "")

    def pick(self):
        return QFileDialog.getOpenFileName(self,"Выбери аудио","","Аудио ("+" ".join("*"+x for x in sorted(self.ui.AUDIO))+")")[0]

    def browse(self,index):
        file=self.pick()
        if file:
            box=self.inputs[index]
            if box.findData(file)<0: box.addItem(Path(file).name,file)
            box.setCurrentIndex(box.findData(file))

    def pick_ref(self,j):
        file=self.pick()
        if file: self.set_ref(j,file)

    def set_ref(self,j,file):
        r=self.refs[j]
        r[4]=file
        r[0].setText((Path(file).stem[:14] if file else "Добавить"))
        r[0].setToolTip(file)
        self.proposal=None
        self.defer()

    def switch(self):
        self.bus_name=self.bus.currentText()
        self.fx_bus.setCurrentText(self.bus_name)
        self.knobs_sync()

    def knobs_sync(self):
        bus=self.bus_name
        hints=[]
        for k,(lock,box,button) in self.controls.items():
            for w in (lock,box): w.blockSignals(True)
            lock.setChecked(k in self.locks[bus])
            box.setValue(self.params[bus][k])
            for w in (lock,box): w.blockSignals(False)
            diff=self.proposal is not None and self.proposal[bus][k]!=self.params[bus][k] and not lock.isChecked()
            button.setEnabled(diff)
            tip="Без изменений"
            if diff:
                tip=f"{rc.TITLES[k]} → {self.proposal[bus][k]:g}"
                hints.append(tip)
            button.setToolTip(tip)
        self.prediction.setText("    ·    ".join(hints) or "Нет непринятых советов для этого канала.")

    def remember(self):
        self.undo_stack=(self.undo_stack+[deepcopy((self.params,self.locks,self.style.currentIndex()))])[-60:]
        self.defer()

    def undo(self):
        if not self.undo_stack: return self.tell("История пульта пуста")
        self.params,self.locks,mode=self.undo_stack.pop()
        self.style.setCurrentIndex(mode)
        self.knobs_sync()
        self.defer()
        self.tell("Возвращены предыдущие настройки пульта")

    def editable(self):
        self.remember()
        if not self.style.currentIndex(): self.style.setCurrentIndex(2)

    def protect(self,k,val):
        self.remember()
        keys=self.locks[self.bus_name]
        if val and k not in keys: keys.append(k)
        elif not val and k in keys: keys.remove(k)
        self.knobs_sync()

    def change(self,k,val):
        self.editable()
        self.params[self.bus_name][k]=rc.bounded(k,val)
        self.knobs_sync()

    def accept(self,k):
        if self.proposal and k not in self.locks[self.bus_name]:
            self.change(k,self.proposal[self.bus_name][k])

    def accept_all(self):
        if not self.proposal: return self.tell("Сначала запусти анализ")
        self.editable()
        self.params=rc.apply_locks(self.proposal,self.params,self.locks)
        self.knobs_sync()
        self.tell("Приняты правки на трёх каналах. Защищённые значения сохранены.")

    def create_fx(self):
        bus=self.fx_bus.currentText()
        try:
            proposal=rc.design(self.description.text(),self.params[bus],self.win.bpm.value())
        except ValueError as e:
            self.notes.setPlainText(str(e))
            self.inventory.setPlainText(str(e))
            return self.tell(str(e))
        self.editable()
        self.params[bus].update({k:v for k,v in proposal.items() if k not in self.locks[bus]})
        self.bus.setCurrentText(bus)
        self.knobs_sync()
        self.tabs.setCurrentIndex(2)
        self.tell("Nova Rack · "+bus+"   /   Можно изменить значения и сохранить .nvr")

    def save_preset(self):
        p=QFileDialog.getSaveFileName(self,"Сохранить настройки",self.bus_name+".nvr","Nova Rack (*.nvr)")[0]
        if not p: return
        if Path(p).suffix.lower()!=".nvr": return self.tell("Проверь расширение .nvr")
        try:
            Path(p).write_bytes(rc.pack(self.params[self.bus_name]))
            self.tell("Пресет сохранён")
        except OSError as e: self.tell(e)

    def load_preset(self):
        p=QFileDialog.getOpenFileName(self,"Пресет","","Nova Rack (*.nvr)")[0]
        if not p: return
        try:
            row=rc.unpack(p)
            self.editable()
            self.params[self.bus_name]=row
            self.knobs_sync()
            self.tell("Пресет загружен · "+self.bus_name)
        except (ValueError,OSError) as e: self.tell(e)

    def directory(self):
        return QFileDialog.getExistingDirectory(self,"Выбери папку")

    def export(self,files):
        folder=self.directory()
        if not folder: return
        try:
            for name in files:
                if (Path(folder)/name).exists(): return self.tell(name+" уже существует. Выбери другую папку.")
            for name,data in files.items():
                with (Path(folder)/name).open("xb") as f: f.write(data)
            self.tell("Готово · "+folder)
        except OSError as e: self.tell(e)

    def export_clap(self):
        try: self.export({n:(rc.NATIVE/n).read_bytes() for n in ("NovaRack.clap","CLAP-LICENSE.txt")})
        except OSError as e: self.tell(e)

    def export_presets(self):
        self.export({k+".nvr":rc.pack(self.params[k]) for k in rc.BUSES})

    def bridge(self):
        self.inventory.setPlainText("В папке данных FL Studio открой Settings → Hardware, создай там IWEELEES и выбери её для экспорта. В MIDI Settings обнови список скриптов и выбери IWEELEES Studio - inventory для свободного порта. Строку IW-RACK из Script output скопируй и вставь кнопкой внизу. Обновление снимка — при перезагрузке скрипта или проекта.")
        self.export({"device_IWEELEES.py":fl.BRIDGE.encode("utf8")})

    def paste(self):
        try: self.opened=fl.live(QApplication.clipboard().text())
        except ValueError as e: return self.tell(e)
        self.describe_plugins("Снимок открытого проекта")

    def describe_plugins(self,kind="Сохранённый проект"):
        a,b=self.plugins
        self.inventory.setPlainText("\n\n".join(f"{label}  ·  {len(items)}\n"+(", ".join(items) or "Нет данных")
                   for label,items in [(kind,self.opened),("База FL Studio",a),("Файлы вне совпадений по имени",b)]))

    def scan_project(self):
        row=self.win.song()
        p=row["flp"] if row else ""
        if not p or not Path(p).is_file(): p=QFileDialog.getOpenFileName(self,"Открыть для чтения","","FL Studio (*.flp)")[0]
        if p:
            def finish(x):
                self.opened=x
                self.describe_plugins("Сохранённый FLP · "+Path(p).name)
            self.launch(lambda check,status:fl.flp_inventory(p),finish)

    def scan_dir(self):
        p=self.directory()
        if p: self.scan(p)

    def scan(self,extra=""):
        docs=QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
        def finish(x):
            self.plugins=x
            self.db.setting("mix.plugins",json.dumps(x,ensure_ascii=False))
            self.describe_plugins()
        self.launch(lambda check,status:fl.scan(docs,extra,check),finish)

    def stop(self):
        if self.job:
            self.job.requestInterruption()
            self.tell("Останавливаю…")

    def launch(self,task,finish):
        if self.job: return self.tell("Дождись завершения операции")
        job=self.job=Worker(self,task)
        tag=self.tid
        job.status.connect(self.tell)
        self.tell("Подготовка…")
        for w in (self.tabs,self.run_btn,self.three_btn,self.analyze_btn,self.style): w.setEnabled(False)
        self.stop_btn.setEnabled(True)
        def done():
            for w in (self.tabs,self.run_btn,self.three_btn,self.analyze_btn,self.style): w.setEnabled(True)
            self.stop_btn.setEnabled(False)
            self.job=None
            job.deleteLater()
            if job.error: return self.tell(job.error)
            if tag!=self.tid:
                result=job.result
                if isinstance(result,dict) and result.get("versions"):
                    saved=json.loads(self.db.get(f"mix.5.{tag}","{}"))
                    saved["last"]={k:v for k,v in result.items() if k not in ("timeline","proposal","files")}
                    saved["params"]=result["params"]
                    self.db.setting(f"mix.5.{tag}",json.dumps(saved,ensure_ascii=False))
                return self.tell("Операция завершена в другом проекте")
            self.tell("Готово")
            finish(job.result)
        job.finished.connect(done)
        job.start()

    def run(self,mode):
        if not self.tid: return self.tell("Создай проект")
        state=self.state()
        if not all(state["sources"]): return self.tell("Укажи оба файла — вокал и бит")
        if state["sources"][0]==state["sources"][1]: return self.tell("Выбери две разные дорожки")
        if state["base_mode"] and any(state["range"]) and not state["base"]:
            return self.tell("Сначала собери полный мастер или выбери исходники вне выделения")
        dest=self.db.home/"Mixes"/str(self.tid)
        if mode!="analyze" and shutil.disk_usage(self.db.home).free<150*1024**2:
            return self.tell("Освободи место на диске для WAV")
        def finish(result):
            self.proposal=result["proposal"]
            self.waves.traces=result["timeline"]
            self.waves.update()
            self.notes.setPlainText(result["report"])
            if result["versions"] or state["style"]==0:
                self.remember()
                self.params=deepcopy(result["params"])
            if result["versions"]:
                result["created"]=time.strftime("%d.%m  %H:%M:%S")+"   /   "+str(len(result["versions"]))+" WAV"
                self.result=result
                snapshot={k:v for k,v in result.items() if k not in ("timeline","proposal","files")}
                self.runs=[snapshot]+self.runs[:24]
                self.db.setting(f"mix.history.{self.tid}",json.dumps(self.runs,ensure_ascii=False))
                self.fill_history()
                self.blind.setChecked(False)
                self.shuffle()
                self.tabs.setCurrentIndex(3)
                self.tell("Готово · WAV 24 бит / 48 кГц и пресеты сохранены в папке микса")
            else:
                self.tabs.setCurrentIndex(0)
                self.tell("Анализ готов · проверь рекомендации под графиком и на пульте")
            self.knobs_sync()
            self.save()
        self.save()
        self.launch(lambda check,status:rc.render(state,mode,dest,check,status),finish)

    def fill_history(self):
        self.history.clear()
        self.history.addItems([x["created"] for x in self.runs])
        self.history.setVisible(len(self.runs)>1)
        current=self.result.get("folder")
        idx=next((i for i,x in enumerate(self.runs) if x["folder"]==current),0)
        self.history.setCurrentIndex(idx)

    def past(self,idx):
        if not 0<=idx<len(self.runs): return
        self.result=deepcopy(self.runs[idx])
        self.blind.setChecked(False)
        self.shuffle()
        self.notes.setPlainText(self.result.get("report",""))
        self.save()
        self.tell("Просмотр сохранённого микса · нажми «Взять настройки» для его правки")

    def shuffle(self):
        self.order=list(range(len(self.result.get("versions",[]))))
        blind=self.blind.isChecked()
        if blind: random.SystemRandom().shuffle(self.order)
        self.select.blockSignals(True)
        self.select.clear()
        for i,(card,label) in enumerate(self.cards):
            card.setVisible(i<len(self.order))
            if i>=len(self.order): continue
            row=self.result["versions"][self.order[i]]
            title="Вариант "+"ABC"[i] if blind else row["name"]
            self.select.addItem(title)
            label.setText(title if blind else title+"  ·  "+row["stats"].split("   ·   ")[0])
        self.select.blockSignals(False)
        self.selected()

    def current(self):
        i=self.select.currentIndex()
        if not self.result or i<0 or i>=len(self.order): return None
        return self.result["versions"][self.order[i]]

    def selected(self):
        row=self.current()
        if not row: return self.info.setText("Сначала собери один или три мастера.")
        msg="Прослушивание   /   "+str(self.result["level"])+" LUFS"
        if not self.blind.isChecked(): msg+="     ·     "+row["stats"]
        self.info.setText(msg)

    def play_index(self,i):
        self.select.setCurrentIndex(i)
        self.play("listen")

    def choose(self,i):
        index=self.order[i]
        self.blind.setChecked(False)
        self.shuffle()
        self.select.setCurrentIndex(index)
        self.recall()

    def play(self,key):
        row=self.current()
        if not row: return self.tell("Сначала нажми «Свести»")
        file=self.result["before"] if key=="before" else row[key]
        if not Path(file).is_file(): return self.tell("Нет файла. Собери микс ещё раз.")
        player=self.win.player
        position=player.position() if Path(player.source().toLocalFile()).parent==Path(file).parent else int(self.start.value()*1000)
        player.setSource(QUrl.fromLocalFile(file))
        player.setPosition(position)
        self.win.playname.setText("До" if key=="before" else self.select.currentText())
        self.win.now_playing.setText({"before":"Исходный баланс","listen":"Выровнено","delta":"Разница","path":"Мастер"}[key])
        self.win.playname.setToolTip("Nova · сравнение")
        player.play()

    def recall(self):
        if self.current():
            self.editable()
            self.params=deepcopy(self.current()["params"])
            self.knobs_sync()
            self.tell("Загружены настройки · "+self.current()["name"])

    def keep(self):
        if self.current():
            added=self.win.link_versions(self.tid,[self.current()["path"]])
            self.tell("Мастер добавлен в «Аудио»" if added else "Уже добавлен или файл недоступен")

    def folder(self):
        if self.result.get("folder") and Path(self.result["folder"]).is_dir():
            try: self.ui.openfile(self.result["folder"])
            except OSError as e: self.tell(e)
        else: self.tell("Здесь появится папка после сведения")
