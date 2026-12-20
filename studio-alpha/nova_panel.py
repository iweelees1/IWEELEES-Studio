"""Local Nova assistant. All HTTP requests go to the loopback Ollama API."""
from __future__ import annotations

import json
import sqlite3

from PySide6.QtCore import QByteArray, QObject, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QKeySequence, QShortcut, QTextCursor
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkProxy, QNetworkReply, QNetworkRequest
from PySide6.QtWidgets import (QApplication, QComboBox, QFrame, QHBoxLayout,
    QLabel, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QVBoxLayout, QWidget)

import studio_ui as ui
from studio_logic import (MODEL, OLLAMA, INSTALL_URL, ProjectMemory, Stream, chat_body,
                          local_models, lyric_report, verify_model)


class OllamaClient(QObject):
    """A single nonblocking request. Ignore signals from cancelled or superseded replies."""
    progress = Signal(object)
    token = Signal(str)
    completed = Signal(str, object)
    failed = Signal(str, str)

    def __init__(self, parent):
        super().__init__(parent)
        self.net = QNetworkAccessManager(self)
        self.net.setProxy(QNetworkProxy(QNetworkProxy.ProxyType.NoProxy))
        self.reply = None
        self.op = None

    def cancel(self):
        reply = self.reply
        self.reply = self.op = None
        if reply is not None:
            if reply.isRunning():
                reply.abort()
            reply.deleteLater()

    def request(self, op, body=None):
        if self.op is not None or op not in ("tags", "show", "chat", "pull"):
            raise RuntimeError("Запрос недоступен.")
        req = QNetworkRequest(QUrl(OLLAMA + op))
        req.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute,
                         QNetworkRequest.RedirectPolicy.ManualRedirectPolicy)
        req.setTransferTimeout({"tags": 4500, "show": 20000, "chat": 240000, "pull": 240000}[op])
        if op == "tags":
            reply = self.net.get(req)
        else:
            req.setRawHeader(b"Content-Type", b"application/json")
            data = json.dumps(body, ensure_ascii=False).encode()
            reply = self.net.post(req, QByteArray(data))
        self.reply, self.op = reply, op
        stream = Stream(op) if op in ("pull", "chat") else None
        raw = bytearray()

        def fail(message):
            if reply is self.reply:
                self.cancel()
                self.failed.emit(op, message)

        def drain(final=False):
            if reply is not self.reply:
                return
            status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
            if final and reply.error() != QNetworkReply.NetworkError.NoError and not status:
                if reply.error() == QNetworkReply.NetworkError.TimeoutError:
                    return fail("Время ожидания истекло. Повтори попытку.")
                return fail("Нет соединения с Ollama.")
            data = bytes(reply.readAll())
            try:
                if status == 200 and stream:
                    parts = stream.read(data, final)
                    if op == "chat" and parts:
                        self.token.emit("".join(parts))
                    elif op == "pull" and parts:
                        self.progress.emit(parts[-1])
                else:
                    raw.extend(data)
                    if len(raw) > 8 * 1024 * 1024:
                        raise ValueError("Слишком большой ответ сервера.")
                if not final or self.reply is not reply:
                    return
                if status != 200:
                    message = "Проверь, что запущена актуальная версия Ollama."
                    try:
                        problem = json.loads(raw)
                        if isinstance(problem, dict) and problem.get("error"):
                            message = str(problem["error"])[:300]
                    except (ValueError, UnicodeError):
                        pass
                    raise ValueError(f"HTTP {status or '—'}. {message}")
                if reply.error() != QNetworkReply.NetworkError.NoError:
                    raise ValueError("Соединение прервалось. Повтори попытку.")
                result = {} if stream else json.loads(raw)
                if not isinstance(result, dict) or result.get("error"):
                    raise ValueError("Ollama не смогла обработать запрос.")
            except (ValueError, TypeError, UnicodeError) as exc:
                fail(str(exc))
                return
            self.reply = self.op = None
            reply.deleteLater()
            self.completed.emit(op, result)

        reply.readyRead.connect(lambda: drain(False))
        reply.finished.connect(lambda: drain(True))


def note(text, style="muted"):
    widget = QLabel()
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setObjectName(style)
    widget.setWordWrap(True)
    widget.setText(text)
    return widget


def row(layout, *widgets):
    box = QHBoxLayout()
    for w in widgets:
        if w is None:
            box.addStretch(1)
        else:
            box.addWidget(w)
    layout.addLayout(box)


def action(text, handler, primary=False):
    widget = QPushButton(text)
    if primary:
        widget.setObjectName("main")
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    if text=="Скачать Ollama":
        widget.setObjectName("link")
        ui.decorate(widget,"external","Открыть сайт Ollama в браузере")
    elif text=="Спросить Nova":
        ui.decorate(widget,"nova","Отправить запрос  ·  Ctrl+Enter")
    elif text=="Копировать":
        ui.decorate(widget,"copy")
    widget.clicked.connect(lambda checked=False: handler())
    return widget


class NovaPanel(QWidget):
    answered = Signal(str)
    def __init__(self, store, track_source, client=None):
        super().__init__()
        self.store = store
        self.memory = ProjectMemory(store.db)
        self.track_source = track_source
        self.tid = None
        self.connected = False
        self.names = []
        self.pending = None
        self.last_answer = ""
        self.client = client or OllamaClient(self)
        self.client.completed.connect(self.completed)
        self.client.failed.connect(self.failed)
        self.client.token.connect(self.write_token)
        self.client.progress.connect(self.download_progress)
        self.retry = QTimer(self)
        self.retry.setInterval(6000)
        self.retry.timeout.connect(self.retry_after_setup)
        self.tries = 0
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        box = QFrame()
        box.setObjectName("panel")
        shell = QHBoxLayout(box)
        shell.setContentsMargins(12, 12, 16, 12)
        shell.addWidget(ui.nova_orb())
        head = QVBoxLayout()
        shell.addLayout(head, 1)
        self.status = note("Локальный помощник", "hint")
        self.status.setMinimumWidth(160)
        self.detail = note("Для диалога нужны Ollama и локальная модель. Разбор текста доступен сразу.")
        self.check = action("Проверить", self.probe)
        self.install = action("Скачать Ollama", self.open_setup)
        self.model = QComboBox()
        self.model.setEditable(False)
        self.model.setMinimumWidth(140)
        self.model.setMaximumWidth(265)
        self.model.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.model.currentTextChanged.connect(self.select_model)
        self.pull = action("Загрузить Qwen3 8B", self.confirm_pull, True)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.hide()
        row(head, self.status, None, self.model, self.check, self.install, self.pull)
        head.addWidget(self.detail)
        head.addWidget(self.bar)
        layout.addWidget(box)
        self.report = action("Разбор текста", self.scan_text)
        self.report.setToolTip("Слоги и повторы из поля вопроса или открытого проекта. Работает без модели.")
        self.restore = action("Диалог", self.restore_history)
        self.copy = action("Копировать", self.copy_result)
        self.forget = action("Очистить диалог", self.clear_history)
        row(layout, self.report, self.restore, None, self.copy, self.forget)

        self.view = QPlainTextEdit()
        self.view.setReadOnly(True)
        self.view.setMinimumHeight(135)
        self.view.setPlaceholderText("Вставь строки в поле ниже и нажми «Разбор текста». Для генерации выбери модель.")
        layout.addWidget(self.view, 1)
        self.presets = []
        for label, prompt in [
            ("Припев", "Предложи три варианта припева из четырёх строк с цепкой, простой фразой. Избегай глагольных рифм."),
            ("Рифмы", "Подбери десять точных и созвучных неглагольных рифм. Дай три примера строк."),
            ("Аранжировка", "Предложи структуру трека по тактам, контрасты инструментов и переход к припеву."),
            ("Анонс", "Предложи два коротких анонса песни для Telegram и ВК. Не выдумывай даты и ссылки.")]:
            self.presets.append(action(label, lambda text=prompt: self.insert_preset(text)))
        row(layout, *self.presets, None)
        self.ask = QPlainTextEdit()
        self.ask.setPlaceholderText("Вопрос или команда «/открой сведение»     Ctrl + Enter")
        self.ask.setMinimumHeight(68)
        self.ask.setMaximumHeight(105)
        layout.addWidget(self.ask)

        self.attach = ui.Check("Приложить текст и данные трека")
        self.attach.setToolTip("Название, жанр, BPM, тональность и текст. Заметки, файлы и пути не отправляются.")
        self.remember = ui.Check("Память проекта")
        self.remember.setToolTip("Хранить до 20 пар реплик в базе на ПК. До 4 последних пар попадут в следующие вопросы.")
        self.remember.toggled.connect(self.set_memory)
        self.stop = action("Стоп", self.cancel)
        self.send = action("Спросить Nova", self.submit, True)
        row(layout, self.attach, self.remember, None, self.stop, self.send)
        self.privacy = note("")
        layout.addWidget(self.privacy)
        self.enter = QShortcut(QKeySequence("Ctrl+Return"), self.ask)
        self.enter.setContext(Qt.ShortcutContext.WidgetShortcut)
        self.enter.activated.connect(self.submit)
        self.commands = None
        self.ask.textChanged.connect(self.sync)
        self.sync()

    def is_command(self):
        return self.commands and self.ask.toPlainText().strip().casefold().startswith(("/", "нова,", "nova,"))

    def sync(self):
        op = self.client.op
        busy = bool(op)
        self.check.setEnabled(not busy)
        self.install.setVisible(not self.connected)
        self.install.setEnabled(not busy)
        self.pull.setVisible(self.connected and MODEL not in self.names)
        self.pull.setEnabled(not busy)
        self.model.setVisible(bool(self.names))
        self.model.setEnabled(not busy)
        self.stop.setEnabled(busy or self.retry.isActive())
        command=bool(getattr(self,"commands",None) and self.is_command())
        self.send.setText("Команда" if command else "Спросить Nova")
        self.send.setEnabled((command and op not in ("chat","show")) or (not busy and self.connected and self.model.currentText() in self.names))
        self.ask.setReadOnly(op in ("chat", "show"))
        for widget in self.presets + [self.report, self.copy]:
            widget.setEnabled(op not in ("chat", "show"))
        self.attach.setEnabled(bool(self.tid) and not busy)
        self.remember.setEnabled(bool(self.tid) and not busy)
        self.forget.setEnabled(not busy and bool(self.tid))
        self.restore.setEnabled(not busy and self.remember.isChecked())
        self.bar.setVisible(op == "pull")
        self.privacy.setText(
            "Диалог хранится в базе проекта на ПК. В запрос входят до 4 предыдущих пар реплик. Вложения отдельно не сохраняются."
            if self.remember.isChecked() else
            "Вопросы независимы. Новые диалоги не сохраняются. Студия не отправляет аудио в модель.")

    def bind(self, tid):
        if self.tid == tid:
            return
        if self.client.op in ("show", "chat"):
            self.cancel()
        self.tid = tid
        self.attach.setChecked(False)
        self.remember.blockSignals(True)
        self.remember.setChecked(bool(tid) and self.store.get(f"nova.memory.{tid}") == "1")
        self.remember.blockSignals(False)
        self.ask.clear()
        self.restore_history()
        self.sync()

    def set_memory(self, enabled):
        if self.tid:
            self.store.setting(f"nova.memory.{self.tid}", "1" if enabled else "0")
        self.restore_history()
        self.sync()

    def restore_history(self):
        self.last_answer = ""
        self.view.clear()
        if self.tid and self.remember.isChecked():
            turns = self.memory.history(self.tid)
            self.view.setPlainText("\n\n".join("Ты\n" + q + "\n\nNova\n" + a for q, a in turns))
            self.view.moveCursor(QTextCursor.MoveOperation.End)
            if turns:
                self.last_answer = turns[-1][1]

    def clear_history(self):
        if self.tid and QMessageBox.question(
            self, "Nova AI", "Удалить диалог текущего проекта из рабочей базы? Старые резервные копии сохранятся.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes:
            self.memory.clear(self.tid)
            self.restore_history()

    def copy_result(self):
        value = self.view.textCursor().selectedText().replace("\u2029", "\n") or self.last_answer
        if value:
            QApplication.clipboard().setText(value)
            self.status.setText("Скопировано")

    def insert_preset(self, text):
        current = self.ask.toPlainText().strip()
        self.ask.setPlainText(text + "\n" + current)
        self.ask.moveCursor(QTextCursor.MoveOperation.End)
        self.ask.setFocus()

    def scan_text(self):
        raw = self.ask.toPlainText().strip()
        if not raw and self.tid:
            raw = self.track_source()[-1]
        try:
            self.last_answer = lyric_report(raw)
        except ValueError as exc:
            self.last_answer = str(exc)
        self.view.setPlainText(self.last_answer)

    def open_setup(self):
        if not QDesktopServices.openUrl(QUrl(INSTALL_URL)):
            self.detail.setText("Открой в браузере " + INSTALL_URL)
            return
        self.tries = 40
        self.retry.start()
        self.status.setText("Жду запуска Ollama…")
        self.detail.setText("Установи Ollama с открывшейся страницы. Студия проверит соединение автоматически.")
        self.sync()

    def retry_after_setup(self):
        if self.connected or self.tries <= 0 or not self.isVisible():
            self.retry.stop()
            self.sync()
        elif not self.client.op:
            self.tries -= 1
            self.probe()

    def probe(self):
        if not self.client.op:
            self.status.setText("Проверяю Ollama…")
            self.client.request("tags")
            self.sync()

    def set_models(self, names, prefer=None):
        choice = prefer or self.model.currentText() or self.store.get("model", MODEL)
        if choice not in names and MODEL in names:
            choice = MODEL
        self.names = names
        self.model.blockSignals(True)
        self.model.clear()
        self.model.addItems(names)
        if choice in names:
            self.model.setCurrentText(choice)
        self.model.blockSignals(False)

    def select_model(self, name):
        if name in self.names:
            self.store.setting("model", name)

    def confirm_pull(self):
        if self.client.op or not self.connected:
            return
        if QMessageBox.question(
            self, "Модель для Nova", "Загрузить Qwen3 8B через Ollama? Понадобятся интернет и около 5,2 ГБ на диске. "
            "Файлы треков и тексты не передаются.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes:
            if self.client.op or not self.connected:
                return
            self.download_progress(None)
            self.client.request("pull", {"model": MODEL, "stream": True})
            self.sync()

    def download_progress(self, percent):
        self.status.setText("Загружаю Qwen3 8B…")
        if percent is None:
            self.bar.setRange(0, 0)
            self.detail.setText("Ollama подготавливает или проверяет файлы модели.")
        else:
            self.bar.setRange(0, 100)
            self.bar.setValue(percent)
            self.detail.setText(f"Загружено {percent}% текущего файла. У модели несколько файлов.")

    def submit(self):
        if self.is_command() and self.client.op not in ("chat","show"):
            command=self.ask.toPlainText().strip()
            self.ask.clear()
            self.commands(command)
            return
        if not self.send.isEnabled() or self.client.op:
            return
        name = self.model.currentText()
        question = self.ask.toPlainText().strip()
        save = bool(self.tid and self.remember.isChecked())
        track = self.track_source() if self.attach.isChecked() and self.tid else None
        history = self.memory.history(self.tid) if save else []
        try:
            body = chat_body(name, question, history, track)
        except ValueError as exc:
            self.detail.setText(str(exc))
            self.ask.setFocus()
            return
        self.store.setting("model", name)
        self.pending = (self.tid, save, question, body)
        self.status.setText("Проверяю модель…")
        self.detail.setText("Сначала проверяю, что модель работает локально.")
        self.client.request("show", {"model": name})
        self.sync()

    def write_token(self, text):
        if self.pending is None:
            return
        if len(self.last_answer) + len(text) > 50000:
            self.cancel()
            self.status.setText("Ответ слишком длинный")
            return
        self.last_answer += text
        self.view.moveCursor(QTextCursor.MoveOperation.End)
        self.view.insertPlainText(text)
        self.view.ensureCursorVisible()

    def completed(self, op, data):
        try:
            if op == "tags":
                names = local_models(data)
                self.retry.stop()
                self.connected = True
                self.set_models(names, getattr(self, "just_pulled", None))
                self.just_pulled = None
                self.status.setText("Ollama подключена" if names else "Нужна модель")
                self.detail.setText(
                    "Выбери модель и задай вопрос. Если модель впервые загружается в память, ответ придёт с задержкой."
                    if names else "Ollama запущена. Загрузи Qwen3 8B или добавь другую локальную модель и нажми «Проверить».")
            elif op == "pull":
                self.just_pulled = MODEL
                self.probe()
            elif op == "show":
                verify_model(data)
                if self.pending is None or self.pending[0] != self.tid:
                    return
                _, save, question, body = self.pending
                self.restore_history()
                self.last_answer = ""
                self.view.appendPlainText(("Ты\n" + question + "\n\n" if save else "") + "Nova\n")
                self.view.moveCursor(QTextCursor.MoveOperation.End)
                self.status.setText("Nova отвечает…")
                self.detail.setText("Первый запуск может занять несколько минут.")
                self.client.request("chat", body)
            elif op == "chat" and self.pending is not None:
                tid, save, question, _ = self.pending
                if not self.last_answer.strip():
                    raise ValueError("Модель вернула пустой ответ. Сократи вопрос или выбери другую модель.")
                self.pending = None
                self.status.setText("Ответ готов")
                self.detail.setText("Можно скопировать весь ответ или выделенный фрагмент.")
                if save and self.tid == tid:
                    try:
                        self.memory.append(tid, question, self.last_answer)
                    except sqlite3.Error:
                        self.detail.setText("Не удалось сохранить диалог. Скопируй ответ перед сменой проекта.")
                self.answered.emit(self.last_answer)
                self.ask.clear()
                self.attach.setChecked(False)
                self.ask.setFocus()
        except (ValueError, TypeError) as exc:
            self.failed(op, str(exc))
        finally:
            self.sync()

    def failed(self, op, reason):
        self.pending = None
        if op == "tags" or reason == "Нет соединения с Ollama.":
            self.connected = False
            self.set_models([])
            self.status.setText("Ollama недоступна")
            self.detail.setText(reason[:220] + " Если программа уже установлена, запусти её из меню «Пуск» и нажми "
                                "«Проверить». Для разбора текста она не требуется.")
        elif op == "pull":
            self.status.setText("Загрузка не завершена")
            self.detail.setText("Проверь интернет и свободное место, затем повтори загрузку. " + reason[:220])
        else:
            self.status.setText("Нет ответа")
            self.detail.setText(reason[:220] + " Обнови список кнопкой «Проверить» или смени модель.")
        self.sync()

    def cancel(self):
        op = self.client.op
        self.retry.stop()
        self.pending = None
        self.client.cancel()
        self.status.setText("Остановлено")
        self.detail.setText("Ожидание прекращено. Уже загруженные части могут остаться в Ollama."
                            if op == "pull" else "Незавершённый ответ не сохранён.")
        self.sync()
