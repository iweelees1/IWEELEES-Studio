"""Nova local command router. Only user-initiated, typed actions reach live widgets."""
from __future__ import annotations
from pathlib import Path
import re
from copy import deepcopy
from dataclasses import dataclass
from PySide6.QtCore import Qt,QTimer,QPoint
from PySide6.QtGui import QKeySequence,QShortcut
from PySide6.QtWidgets import (QDialog,QAbstractButton,QLineEdit,QPlainTextEdit,QSpinBox,QDoubleSpinBox,
    QComboBox,QCheckBox,QWidget,QSlider,QToolTip,QTableWidget,QApplication,QScrollArea)
from PySide6.QtMultimedia import QMediaDevices,QAudioSource
from PySide6.QtTextToSpeech import QTextToSpeech
from mix_panel import Worker
from offline_voice import Recognizer,convert
import rack_core as rack


PAGES=[
    ("пульт студии","обзор","главная","главную","студию","домой","студия"),
    ("карточка","карточку","проект","текст","тексты","редактор"),
    ("аудио","аудиотека","аудиотеку","музыку","дубли"),
    ("обложка","обложку","обложки"),
    ("сниппет","снипет","видео","клип","сниппеты"),
    ("план","календарь","публикации"),
    ("фреш тюнс","фрештюнс","фреш tunes","freshtunes","роялти","отчеты"),
    ("бэнд линк","бенд линк","бендлинк","банд линк","bandlink","ссылки"),
    ("нову","нова","нова ай","nova ai","чат","помощника"),
    ("настройки","параметры"),
    ("сведение","микшер","микс","мастеринг","дорожки"),
    ("фл студио","фл студию","fl studio","фл")
]
TABS=[PAGES[10],("саунд матч","референсы","sound match","референс"),
      ("пульт","регуляторы","эффекты"),("сравнение","результаты","мастера"),
      ("плагины","каталог плагинов")]
FL_TABS=[("проект фл","проверка проекта"),("нова лайв","nova live","мониторинг"),
         ("миди","midi"),("конструктор","конструктор плагинов","vst3","конструктор vst3")]
NUM=dict(zip(("ноль","один","два","три","четыре","пять","шесть","семь","восемь","девять","десять",
              "одиннадцать","двенадцать","тринадцать","четырнадцать","пятнадцать","шестнадцать",
              "семнадцать","восемнадцать","девятнадцать","двадцать"),range(21)))
NUM.update(первый=1,второй=2,третий=3,четвертый=4,пятый=5,одну=1,одна=1,две=2,
           тридцать=30,сорок=40,пятьдесят=50,шестьдесят=60,семьдесят=70,восемьдесят=80,девяносто=90,сто=100)
HELP=("Попробуй «открой сведение», «включи второй дубль», «вокал тише на два», «собери эффект тёплый с эхом», "
      "«три мастера» или «нажми» и название кнопки. Для списка скажи «команды».")
def clean(text):
    return " ".join(re.sub(r'[«»„“”"!?…·&]',' ',text.lower().replace("ё","е")).strip(" /.,").split())


def number(text):
    raw=clean(text).replace("минус ","-").replace("плюс ","").replace(",",".")
    if raw.lstrip("-") in NUM: return NUM[raw.lstrip("-")]*(-1 if raw.startswith("-") else 1)
    if re.fullmatch(r"-?\d{1,5}(\.\d+)?",raw): return float(raw)
    parts=raw.split()
    if len(parts)==2 and all(k in NUM for k in parts): return sum(NUM[x] for x in parts)
    raise ValueError("Укажи число цифрами или словами")


@dataclass
class Action:
    label:str
    target:object
    call:object
    confirm:bool=False


class CommandDeck(QDialog):
    def __init__(self,win,u):
        super().__init__(win,Qt.WindowType.Tool|Qt.WindowType.WindowStaysOnTopHint)
        self.win,self.u,self.mix=win,u,win.mix
        self.pending=None
        self.history=[]
        self.mic=self.job=self.rec=self.tts=None
        self.capture=bytearray()
        self.setWindowTitle("IWEELEES    /    Nova")
        self.resize(476,370)
        v=u.column(self,9,16)
        self.mode=u.combo(["Подсказки","Вместе","Автономно"])
        self.mode.setCurrentIndex(1)
        self.mode.currentIndexChanged.connect(self.discard)
        self.speak=u.ui.Check("Озвучивать")
        self.speak.setToolTip("Озвучивать подсказки и ответы на вопросы локальной модели")
        win.nova_panel.answered.connect(self.answer)
        v.addLayout(u.uirow(u.label("Nova","h2"),self.mode,None,self.speak))
        self.log=QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(100)
        self.log.setPlaceholderText(HELP)
        v.addWidget(self.log,1)
        self.input=u.edit("Напиши команду…")
        self.input.returnPressed.connect(self.submit)
        self.input.textEdited.connect(self.discard)
        self.listen=u.button("Говорить",self.toggle_mic,"ghost")
        v.addLayout(u.uirow(self.input,self.listen,u.button("→",self.submit,"main")))
        self.accept_btn=u.button("Выполнить",self.commit,"main")
        self.accept_btn.setEnabled(False)
        self.help_btn=u.button("Команды",self.help)
        v.addLayout(u.uirow(self.help_btn,u.button("Стоп",self.stop),u.button("Отмени",self.undo),None,self.accept_btn))
        self.rec_timer=QTimer(self)
        self.rec_timer.setSingleShot(True)
        self.rec_timer.timeout.connect(self.end_mic)
        self.hotkey=QShortcut(QKeySequence("F8"),win)
        self.hotkey.setContext(Qt.ShortcutContext.ApplicationShortcut)
        self.hotkey.activated.connect(self.open_deck)
        for b in self.findChildren(QAbstractButton):
            if hasattr(b,"setAutoDefault"): b.setAutoDefault(False)

    def open_deck(self):
        self.show()
        self.raise_()
        self.activateWindow()
        self.input.setFocus()

    def receive(self,text):
        self.open_deck()
        self.input.setText(text)
        self.submit()

    def discard(self,*args):
        self.pending=None
        self.accept_btn.setEnabled(False)

    def note(self,msg,voice=True):
        self.log.appendPlainText(str(msg))
        if voice and self.speak.isChecked():
            if self.tts is None:
                self.tts=QTextToSpeech(self)
                ru=next((v for v in self.tts.availableLocales() if v.name().startswith("ru")),None)
                if not ru:
                    self.speak.setChecked(False)
                    self.tts.deleteLater()
                    self.tts=None
                    self.log.appendPlainText("В Windows нет русского голоса. Команды останутся доступны.")
                    return
                self.tts.setLocale(ru)
            self.tts.stop()
            self.tts.say(str(msg)[:200])

    def answer(self,text):
        if self.isVisible() and self.speak.isChecked() and not self.mic:
            self.note(text[:1000])

    def ask_model(self,text):
        n=self.win.nova_panel
        if n.client.op or n.ask.toPlainText().strip() or n.attach.isChecked():
            raise ValueError("Сначала заверши запрос, убери вложение или сохрани черновик в Nova AI.")
        if not n.connected or n.model.currentText() not in n.names:
            self.goto(8)
            raise ValueError("Для свободного диалога выбери локальную модель в Nova AI и повтори запрос.")
        if text.startswith(("/","нова,","nova,")): raise ValueError("Вопрос не должен содержать команду")
        n.ask.setPlainText(text)
        n.submit()
        return "Жду ответа локальной модели."

    def cancel_mic(self):
        self.rec_timer.stop()
        if self.mic:
            self.mic.stop()
            self.mic.deleteLater()
            self.mic=None
        self.capture.clear()
        self.listen.setText("Говорить")

    def toggle_mic(self):
        if self.mic: return self.end_mic()
        if self.job: return
        self.discard()
        if self.tts: self.tts.stop()
        device=QMediaDevices.defaultAudioInput()
        if device.isNull(): return self.note("Подключи микрофон или введи текст.")
        self.fmt=device.preferredFormat()
        self.mic=QAudioSource(device,self.fmt,self)
        self.stream=self.mic.start()
        if not self.stream:
            self.cancel_mic()
            return self.note("Проверь разрешение микрофона в Windows.")
        self.stream.readyRead.connect(self.collect)
        self.listen.setText("Готово")
        self.rec_timer.start(10000)
        self.note("Слушаю до 10 секунд. Нажми «Готово» для распознавания.",False)

    def collect(self):
        if self.mic:
            self.capture.extend(bytes(self.stream.readAll()))
            if len(self.capture)>16000000: self.cancel_mic()

    def end_mic(self):
        if not self.mic: return
        self.collect()
        raw=bytes(self.capture)
        fmt=self.fmt
        self.cancel_mic()
        self.listen.setEnabled(False)
        self.note("Распознаю на компьютере…",False)
        def recognize(check,status):
            pcm=convert(raw,fmt.channelCount(),fmt.sampleRate(),fmt.sampleFormat().name)
            check()
            if self.rec is None: self.rec=Recognizer()
            return self.rec.command(pcm,check)
        job=self.job=Worker(self,recognize)
        def finish():
            self.job=None
            self.listen.setEnabled(True)
            job.deleteLater()
            if job.isInterruptionRequested() or not self.isVisible(): return
            if job.error or not job.result or not job.result[0]:
                return self.note(job.error or "Не расслышала. Попробуй ещё раз.")
            phrase,tentative=job.result
            if tentative:
                self.input.setText(phrase)
                self.input.setFocus()
                self.note("Проверь команду и нажми стрелку · "+phrase,False)
            else: self.receive(phrase)
        job.finished.connect(finish)
        job.start()

    def reject(self):
        self.cancel_mic()
        if self.job: self.job.requestInterruption()
        if self.tts: self.tts.stop()
        self.discard()
        self.hide()

    def shutdown(self):
        self.reject()
        if self.job: return False
        if self.rec:
            self.rec.close()
            self.rec=None
        return True

    def stop(self):
        self.discard()
        self.cancel_mic()
        if self.job: self.job.requestInterruption()
        if self.tts: self.tts.stop()
        self.mix.stop()
        self.win.player.stop()
        self.win.cancel_meter()
        self.win.nova_panel.cancel()
        for task in [self.win.finder,self.win.export_scan]:
            if task and task.isRunning(): task.requestInterruption()
        self.note("Стоп. Активный экспорт видео завершается отдельно.",False)

    def undo(self):
        self.discard()
        if self.mix.job:
            self.mix.stop()
            return self.note("Останавливаю обработку")
        if not self.history: return self.note("Нет обратимых команд.")
        name,tid,revert=self.history[-1]
        if tid!=self.win.tid:
            return self.note("Сначала вернись в проект, где была команда.")
        try:
            revert()
            self.history.pop()
            self.note("Отменено · "+name)
        except (RuntimeError,ValueError) as e: self.note(e)

    def submit(self):
        text=self.input.text().strip()
        if not text: return self.help()
        self.discard()
        self.log.appendPlainText("Ты   /   "+text[:250])
        self.input.clear()
        cmd=re.sub(r"^(?:нова|nova)[ ,]+","",clean(text))
        if cmd in ("стоп","остановись","останови","прекрати"): return self.stop()
        if cmd in ("отмена","отмени","назад","отменить"): return self.undo()
        if cmd in ("помощь","команды","список команд","что ты умеешь"): return self.help()
        try: a=self.resolve(cmd)
        except (ValueError,RuntimeError) as e: return self.note(e)
        if self.mode.currentIndex()==0:
            self.note("Подсказка · "+a.label)
            if a.target and a.target.isVisible():
                w=a.target
                self.win.stack.currentWidget().ensureWidgetVisible(w) if self.win.stack.currentWidget().isAncestorOf(w) else None
                QToolTip.showText(w.mapToGlobal(QPoint(6,w.height())),a.label,w)
                old=w.styleSheet()
                w.setStyleSheet(old+"\n border:2px solid #be98ff;")
                QTimer.singleShot(2600,w,lambda:w.setStyleSheet(old))
            return
        self.pending=(cmd,self.context())
        if self.mode.currentIndex()==2 and not a.confirm: return self.commit()
        self.note(("Нужно подтверждение · " if a.confirm else "Предлагаю · ")+a.label)
        self.accept_btn.setEnabled(True)

    def context(self):
        root=self.win.stack.currentWidget()
        return (self.win.tid,self.win.stack.currentIndex(),self.mix.tabs.currentIndex(),self.mix.bus_name,
                tuple(t.currentRow() for t in root.findChildren(QTableWidget)),
                tuple(x.currentIndex() for x in root.findChildren(QComboBox)),
                tuple(x.text() for x in root.findChildren(QLineEdit)))

    def commit(self):
        if not self.pending: return
        cmd,context=self.pending
        self.discard()
        if self.context()!=context: return self.note("Раздел изменился. Повтори команду.")
        try:
            a=self.resolve(cmd)
            if a.confirm and not self.u.yes(self,"Действие в IWEELEES Studio\n\n"+a.label+
                                            "\n\nПодтверди выполнение для текущего проекта."):
                return self.note("Оставила без изменений.")
            undo=a.call()
            if callable(undo): self.history=(self.history+[(a.label,self.win.tid,undo)])[-40:]
            self.note(a.label if not isinstance(undo,str) else undo)
        except (ValueError,RuntimeError,OSError) as e: self.note(e)

    def help(self):
        buttons=", ".join(dict.fromkeys(name for name,_ in self.buttons()))
        self.note(HELP+"\n\nРазделы · "+", ".join(self.win.names)+
                  "\nДоступные кнопки · "+buttons+
                  "\nЕщё · «найди проект …», «открой проект …», «громкость 40», «фрагмент с 30 до 45», "
                  "«вокал ясность 2», «защити эхо», «режим вместе», «до», «после», «разница», "
                  "«выбери строку 2», «поле жанр = поп», «отмени». Для чата с локальной моделью скажи «спроси» и вопрос.",False)

    def buttons(self):
        page=self.win.stack.currentWidget()
        for b in page.findChildren(QAbstractButton):
            if b.isVisibleTo(page) and b.isEnabled():
                text=clean(b.text() or b.accessibleName() or b.toolTip())
                if text: yield text,b

    def goto(self,i,tab=None):
        if i in (1,3,4,10) and not self.win.tid: raise ValueError("Сначала открой проект")
        if not self.win.save(): raise ValueError("Сохрани карточку проекта")
        self.win.goto(i)
        if self.win.stack.currentIndex()!=i: raise ValueError("Не удалось перейти в раздел")
        if tab is not None and i in (10,11): (self.win.live if i==11 else self.mix).tabs.setCurrentIndex(tab)

    def switch(self,i,tab=None):
        orig=self.win.stack.currentIndex()
        old=(self.win.live if orig==11 else self.mix).tabs.currentIndex()
        self.goto(i,tab)
        return lambda:self.goto(orig,old)

    def project(self,tid):
        w=self.win
        if tid==w.tid: return
        if self.mix.job or w.drafts or w.photo is not None or w.nova_panel.ask.toPlainText().strip():
            raise ValueError("Есть незавершённая работа. Сохрани её перед сменой проекта.")
        if not w.save(): raise ValueError("Сначала сохрани проект")
        w.load_track(tid)

    def find_project(self,name):
        rows=[(x["id"],x["title"]) for x in self.win.s.rows("SELECT id,title FROM track WHERE archived=0")
              if clean(x["title"])==name]
        if len(rows)!=1: raise ValueError("Нужно одно точное название проекта. Попробуй «найди "+name+"».")
        return rows[0]

    def load_project(self,key):
        old,page=self.win.tid,self.win.stack.currentIndex()
        self.project(key)
        self.goto(1)
        def back():
            self.project(old)
            self.goto(page)
        return back

    def search(self,term):
        w=self.win
        old,page=w.search.text(),w.stack.currentIndex()
        self.goto(0)
        w.search.setText(term)
        def back():
            w.search.setText(old)
            self.goto(page)
        return back

    def rows(self,index,table,play=False):
        if index<0 or index>=table.rowCount(): raise ValueError("Нет такой строки")
        before=table.currentRow()
        table.selectRow(index)
        if play: self.win.listen()
        def back():
            if play: self.win.player.stop()
            if before>=0: table.selectRow(before)
            else: table.clearSelection()
        return back

    def change(self,w,val):
        if isinstance(w,QComboBox):
            get,setter=w.currentIndex,w.setCurrentIndex
            if val<0 or val>=w.count(): raise ValueError("Такого варианта нет")
        elif isinstance(w,QLineEdit): get,setter=w.text,w.setText
        else:
            get,setter=w.value,w.setValue
            if not w.minimum()<=val<=w.maximum(): raise ValueError("Значение вне диапазона регулятора")
            if not isinstance(w,QDoubleSpinBox): val=int(val)
        old=get()
        setter(val)
        def back():
            if get()!=val: raise ValueError("Значение уже изменилось. Отмену пропускаю.")
            setter(old)
        return back

    def adjust(self,bus,k,new=None,protection=None):
        m=self.mix
        self.goto(10,2)
        m.bus.setCurrentText(bus)
        lock,box,_=m.controls[k]
        if protection is not None:
            if protection==lock.isChecked(): return "Параметр уже в этом состоянии"
            lock.setChecked(protection)
        else:
            if lock.isChecked(): raise ValueError("Сначала сними защиту с параметра")
            if not box.minimum()<=new<=box.maximum(): raise ValueError("Значение выходит за пределы шкалы")
            if box.value()==new: return "Значение уже установлено"
            box.setValue(new)
        return self.mix_undo()

    def mix_undo(self):
        m=self.mix
        token=m.undo_stack[-1] if m.undo_stack else None
        def back():
            if not m.undo_stack or m.undo_stack[-1] is not token:
                raise ValueError("Есть более свежие правки. Используй «Отменить» на пульте.")
            m.undo()
        return back

    def run_mix(self,mode):
        m=self.mix
        self.goto(10)
        if m.job: raise ValueError("Уже идёт обработка")
        m.run(mode)
        if not m.job: raise ValueError(m.status.toolTip())
        return "Начинаю. Результат появится в разделе «Сведение»."

    def latest(self,tid,render):
        rows=self.win.s.rows("SELECT path FROM audio WHERE tid=? ORDER BY id DESC",tid)
        files=[]
        for pattern in (r"vocal|vox|dry|вокал|голос|сух",r"beat|бит|instrumental|инструментал|минус"):
            candidates=[r[0] for r in rows if re.search(pattern,Path(r[0]).stem,re.I) and Path(r[0]).is_file()]
            if not candidates: raise ValueError("Не нашла обе дорожки по именам. Выбери их в «Сведении».")
            files.append(candidates[0])
        if files[0]==files[1]: raise ValueError("Вокал и бит совпали. Укажи файлы вручную.")
        def run():
            self.project(tid)
            self.goto(10,0)
            previous=self.mix.state()["sources"]
            self.mix.refill(files)
            self.mix.changed_sources()
            self.mix.defer()
            if render: return self.run_mix("three")
            def back():
                self.mix.refill(previous)
                self.mix.changed_sources()
                self.mix.defer()
            return back
        return Action("Вокал и бит · "+" + ".join(Path(x).name for x in files)+(" → три мастера" if render else ""),
                      self.win.nav[10],run)

    def resolve(self,cmd):
        w,m=self.win,self.mix
        page=w.stack.currentIndex()
        where=re.sub(r"^(?:перейди (?:в|на)|покажи|открой|открыть)\s+(?:(?:вкладку|раздел)\s+)?","",cmd)
        for i,aliases in enumerate(PAGES):
            if where in aliases or where==clean(w.names[i]):
                return Action("Открыть · "+w.names[i],w.nav[i],lambda:self.switch(i,0 if i in (10,11) else None))
        for tab,aliases in enumerate(FL_TABS):
            if where in aliases:
                return Action("FL Studio · "+w.live.tabs.tabText(tab),w.nav[11],lambda:self.switch(11,tab))
        for tab,aliases in enumerate(TABS):
            if where in aliases:
                return Action("Сведение · "+m.tabs.tabText(tab),w.nav[10],lambda:self.switch(10,tab))
        if re.search("последн|возьми|подбери",cmd) and "бит" in cmd and ("вокал" in cmd or "голос" in cmd):
            key=w.tid
            x=re.match(r"(?:открой|открыть) (?:проект )?(.+?)(?:,| и)? (?:возьми|подбери)",cmd)
            if x: key=self.find_project(x[1].strip(" ,"))[0]
            return self.latest(key,bool(re.search(r"(три|3) (вариант|мастер)",cmd)))
        if cmd.startswith(("спроси ","вопрос ")):
            text=cmd.split(" ",1)[1]
            return Action("Спросить локальную модель · "+text,w.nav[8],lambda:self.ask_model(text),True)
        if cmd.startswith(("найди ","поиск ")):
            q=re.sub(r"^(?:найди|поиск) (?:проект )?","",cmd)
            return Action("Найти · "+q,w.search,lambda:self.search(q))
        if cmd.startswith("открой "):
            key,title=self.find_project(re.sub(r"^открой (?:проект )?","",cmd))
            return Action("Открыть проект · "+title,w.nav[1],lambda:self.load_project(key))
        if cmd in ("пауза","воспроизведение","играй","продолжай","включи музыку"):
            def player():
                if cmd=="пауза": w.player.pause()
                else: w.play_pause()
            return Action(cmd.capitalize(),w.playbtn,player)
        if cmd.startswith("громкость "):
            val=number(cmd[10:].replace("%","").replace("процентов",""))
            return Action(f"Громкость · {val:g}%",w.vol,lambda:self.change(w.vol,val))
        x=re.fullmatch(r"(включи|выбери|воспроизведи) (?:дубль (.+)|(.+) дубль)",cmd)
        if x:
            idx=int(number(x[2] or x[3]))-1
            def take():
                self.goto(2)
                w.only.setChecked(True)
                w.refresh_music()
                return self.rows(idx,w.music,x[1]!="выбери")
            return Action(f"Дубль {idx+1} · от новых к старым",w.nav[2],take)
        if cmd.startswith("выбери строку "):
            tables=[x for x in w.stack.currentWidget().findChildren(QTableWidget) if x.isVisibleTo(w.stack.currentWidget())]
            if len(tables)!=1: raise ValueError("Выбери таблицу в нужной вкладке")
            i=int(number(cmd.split(" ",2)[2]))
            return Action(f"Выбрать строку {i}",tables[0],lambda:self.rows(i-1,tables[0]))
        if cmd in ("сохрани","сохранить проект","сохрани проект"):
            def save():
                if page==10: m.save()
                else: w.save_active()
            return Action("Сохранить правки",w.nav[page],save,True)
        if m.job: raise ValueError("Дождись завершения сведения или скажи «Стоп».")
        if cmd in ("сведи","сведение трека","сведи трек","сделай мастер","анализ","анализируй","проанализируй",
                   "три варианта","три мастера","подготовь три варианта","сделай три мастера","собери три мастера"):
            mode="three" if "три" in cmd else "analyze" if "анализ" in cmd else "one"
            btn={"one":m.run_btn,"three":m.three_btn,"analyze":m.analyze_btn}[mode]
            return Action(btn.text(),btn if page==10 else w.nav[10],lambda:self.run_mix(mode))
        if cmd in ("до","после","разница","покажи разницу","послушать разницу"):
            def listen():
                self.goto(10,3)
                m.play({"до":"before","после":"listen"}.get(cmd,"delta"))
            return Action(cmd.capitalize(),w.nav[10],listen)
        if cmd in ("режим вместе","режим вручную","режим автоматически","режим авто","ручной режим"):
            i=2 if "вместе" in cmd else 0 if "авто" in cmd else 1
            def style():
                self.goto(10)
                return self.change(m.style,i)
            return Action("Сведение · "+m.style.itemText(i),m.style,style)
        x=re.fullmatch(r"(?:фрагмент|припев|выдели|только припев) с (.+?) до (.+?)(?: секунд)?",cmd)
        if x:
            left,right=number(x[1]),number(x[2])
            if not 0<=left<right<=600: raise ValueError("Укажи начало и конец в секундах")
            def region():
                self.goto(10,0)
                a=self.change(m.start,left)
                b=self.change(m.end,right)
                return lambda:(a(),b())
            return Action(f"Выделить {left:g}–{right:g} с",m.start,region)
        x=re.match(r"^(?:собери|создай|сделай) (?:плагин|эффект|цепочку) (.*)",cmd)
        if x:
            desc=x[1]
            bus="Beat" if "бит" in desc else "Master" if "мастер" in desc else "Vocal"
            rack.design(desc,m.params[bus],w.bpm.value())
            def create():
                self.goto(10,4)
                m.fx_bus.setCurrentText(bus)
                m.description.setText(desc)
                m.create_fx()
                return self.mix_undo()
            return Action("Nova Rack · "+bus+" · "+desc,m.description,create)
        bus=m.bus_name
        y=re.match(r"^(бит|вокал|голос|мастер) (.+)",cmd)
        if y:
            bus={"бит":"Beat","мастер":"Master"}.get(y[1],"Vocal")
            cmd=y[2]
        x=re.fullmatch(r"(тише|громче)(?: на (.+?))?(?: дб| децибел[аов]*)?",cmd)
        if x:
            new=m.params[bus]["gain"]+(number(x[2]) if x[2] else 2)*(1 if x[1]=="громче" else -1)
            return Action(f"{bus} · вход {new:g} дБ",m.controls["gain"][1],lambda:self.adjust(bus,"gain",new))
        cmd=re.sub(r"^(поставь|установи) ","",cmd)
        for k,label,en,*_ in rack.SPEC:
            name=clean(label.split(" · ")[0])
            if cmd in ("защити "+name,"разблокируй "+name,"сними защиту "+name):
                enabled=cmd.startswith("защити")
                return Action(bus+" · "+cmd,m.controls[k][0],lambda:self.adjust(bus,k,protection=enabled))
            if cmd.startswith(name+" "):
                value=number(re.sub(r" (дб|гц|процентов|мс|децибел)$","",cmd[len(name)+1:]))
                return Action(f"{bus} · {name} {value:g}",m.controls[k][1],lambda:self.adjust(bus,k,value))
        if cmd.startswith(("темп ","жанр ","тональность ","название ")):
            cmd="поле "+cmd.replace(" "," = ",1)
        if cmd.startswith("поле ") and "=" in cmd:
            name,value=[p.strip() for p in cmd[5:].split("=",1)]
            fields={"жанр":w.genre,"название":w.title,"тональность":w.ton,"темп":w.bpm,"bpm":w.bpm,"isrc":w.isrc}
            field=fields.get(name)
            if not field:
                root=w.stack.currentWidget()
                inputs=[b for b in root.findChildren(QWidget) if isinstance(b,(QLineEdit,QComboBox,QSpinBox,QDoubleSpinBox,QSlider))
                        and b.isVisibleTo(root) and clean(b.accessibleName())==name and b.isEnabled()]
                if len(inputs)!=1: raise ValueError("В этом разделе нет однозначного поля с таким именем")
                field=inputs[0]
            if isinstance(field,QComboBox):
                value=next((j for j in range(field.count()) if clean(field.itemText(j))==value),-1)
            elif not isinstance(field,QLineEdit): value=number(value)
            def fill():
                if name in fields: self.goto(1)
                return self.change(field,value)
            return Action(f"Поле «{name}» → {value}",field,fill,True)
        label=re.sub(r"^нажми (?:кнопку )?","",cmd)
        matches=[b for text,b in self.buttons() if label==text]
        if len(matches)==1:
            button=matches[0]
            detail=""
            if page==6: detail=" · кабинет FreshTunes или работа с выбранным CSV"
            if page==7: detail=" · BandLink "+str(getattr(w.band_panel,"href","") or "")
            if page==8: detail=" · локальный чат Nova, включая выбранную модель и отмеченные вложения"
            return Action("Раздел «"+w.names[page]+"» · нажать «"+label+"»"+detail+
                          (" в проекте «"+w.title.text()+"»" if w.tid else ""),button,button.click,True)
        if matches: raise ValueError("Есть несколько одинаковых кнопок. Выбери нужную вручную.")
        raise ValueError("Не узнала команду. Скажи «команды» для списка.")
