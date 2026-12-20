"""IWEELEES desktop visual language. All artwork and controls render locally in Qt."""
from __future__ import annotations

import struct
from PySide6.QtGui import QConicalGradient, QFont, QImageReader
from pathlib import Path

from PySide6.QtCore import Qt, QSize, QRectF, QPointF, QByteArray, QBuffer, QIODevice
from PySide6.QtGui import (QColor, QIcon, QLinearGradient, QPainter,
    QPainterPath, QPen, QPixmap, QRadialGradient)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (QCheckBox, QFrame, QLabel, QSizePolicy, QSlider, QStyle,
    QStyleOptionButton, QStyleOptionSlider)

# Primary, bright edge, on-dark text, selected surface, deep shadow, secondary light.
THEMES = {
    "Фиолетовый": ("#7748ed", "#a673ff", "#c6abff", "#332350", "#2c1653", "#796bff"),
    "Синий": ("#245ad4", "#558eff", "#9bcaff", "#192e54", "#102753", "#50c7ff"),
    "Мята": ("#087367", "#26bda4", "#79efcd", "#123934", "#073632", "#2aa3d1"),
}

_RULES = """
QWidget {background:#0d0d12;color:#f4f3fa;font:10pt "Segoe UI";selection-background-color:@base;selection-color:white;}
QFrame#side {background:#13131d;border-right:1px solid #23232f;}
QFrame#player {background:#171622;border-top:1px solid #30303e;}
QFrame#panel {background:#171720;border:1px solid #2c2c39;border-radius:15px;}
QFrame#subtle {background:#101018;border-radius:11px;}
QWidget#transparent, QLabel, QCheckBox {background:transparent;}
QPushButton#pill {text-align:left;padding:9px 13px;border-radius:10px;border:1px solid #343144;background:#201e2b;}
QPushButton#pill:hover {background:@soft;border-color:@edge;}
QPushButton#planCard {font:600 10pt "Segoe UI";padding:11px;text-align:left;background:#211f2e;border:1px solid #3a364d;border-radius:11px;}
QPushButton#planCard:hover {border-color:@edge;}
QTableWidget#records {background:#16161f;border:1px solid #2c2a3b;border-radius:15px;padding:3px;outline:none;}
QTableWidget#records::item {padding:5px 10px;border-bottom:1px solid #232332;}
QTableWidget#records::item:selected {background:@soft;color:#fff;}
QLabel#eyebrow {font:600 9pt "Segoe UI";letter-spacing:1.1px;color:@light;}
QLabel#h1 {font:700 21pt "Segoe UI";}
QLabel#h2 {font:600 12pt "Segoe UI";}
QLabel#display {font:700 27pt "Segoe UI";}
QLabel#brand {font:800 12pt "Segoe UI";letter-spacing:1px;}
QLabel#caption {font:600 8pt "Segoe UI";letter-spacing:2.5px;color:#9997ad;}
QLabel#section {font:600 8pt "Segoe UI";letter-spacing:1.35px;color:#9795a9;padding:5px 8px;}
QLabel#kicker {font:700 8pt "Segoe UI";letter-spacing:1.45px;color:@light;}
QLabel#sub {font:10pt "Segoe UI";color:#cbc9dd;}
QLabel#muted {color:#aaa9bc;font:9pt "Segoe UI";}
QLabel#field {color:#c4c2d3;font:600 9pt "Segoe UI";}
QLabel#hint {color:@light;font:600 10pt "Segoe UI";}
QLabel#count {background:@soft;color:@light;font:600 9pt "Segoe UI";border-radius:9px;padding:2px 8px;}
QLabel#invalid {color:#ffaeaa;font:600 9pt "Segoe UI";}
QLabel#muted:disabled,QLabel#field:disabled,QLabel#hint:disabled {color:#888698;}
QPushButton {background:#23232f;color:#e8e7f2;padding:8px 12px;min-height:18px;border:1px solid #373745;border-radius:9px;}
QPushButton:hover {background:#313142;border-color:#68647d;color:#fff;}
QPushButton:pressed {background:#181824;}
QPushButton:checked {background:@soft;border-color:@edge;color:@light;}
QPushButton#main, QPushButton#play {background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 @base,stop:1 @deep);
    border:1px solid @edge;color:#fff;font-weight:600;}
QPushButton#main:hover, QPushButton#play:hover {background:@base;border-color:@light;}
QPushButton#main:pressed, QPushButton#play:pressed {background:@deep;}
QPushButton#play {border-radius:13px;padding:0;}
QPushButton#flat,QPushButton#ghost {background:transparent;border-color:transparent;color:#c1bfd2;}
QPushButton#flat {padding:4px 7px;text-align:left;}
QPushButton#flat:hover,QPushButton#ghost:hover {background:#23232e;color:white;border-color:#33333f;}
QPushButton#link {background:#1b1927;border-color:#363047;color:@light;}
QPushButton#link:hover {background:@soft;border-color:@edge;}
QPushButton#nav {background:transparent;border:1px solid transparent;text-align:left;padding:8px 12px;color:#c1bfd2;font:600 10pt "Segoe UI";}
QPushButton#nav:hover {background:#1d1d28;color:white;}
QPushButton#nav:checked {background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 @soft,stop:1 #201d2f);
    color:#fff;border:1px solid @soft;border-left:3px solid @edge;padding-left:10px;}
QPushButton#main:disabled,QPushButton#ghost:disabled,QPushButton:disabled {color:#8e8c9e;background:#1b1b24;border-color:#292936;}
QLineEdit,QPlainTextEdit,QSpinBox,QDoubleSpinBox,QDateEdit,QDateTimeEdit,QComboBox {
    background:#101017;color:#f5f4fa;padding:8px 10px;border-radius:8px;border:1px solid #363645;
    selection-background-color:@base;placeholder-text-color:#9896ab;}
QLineEdit#search {background:#191922;border-radius:10px;}
QLineEdit#address {color:@light;}
QPlainTextEdit {background:#16161e;padding:12px;font:11pt "Segoe UI";}
QPlainTextEdit#lyrics {font:12pt "Segoe UI";padding:16px;}
QComboBox QAbstractItemView,QMenu {background:#21212e;selection-background-color:@soft;border:1px solid #414152;padding:4px;}
QMenu::item {padding:7px 15px;}
QMenu::item:selected {background:@soft;}
QAbstractSpinBox::up-button,QAbstractSpinBox::down-button {width:18px;}
QCheckBox {spacing:7px;}
QCheckBox::indicator {width:16px;height:16px;}
QListWidget,QTableWidget {background:#15151d;alternate-background-color:#181820;border:1px solid #2c2c39;
    border-radius:13px;outline:0;selection-background-color:@soft;selection-color:white;padding:5px;}
QListWidget::item,QTableWidget::item {padding:5px 8px;border:none;color:#ceccdc;}
QTableWidget::item {border-bottom:1px solid #23232e;}
QTableWidget::item:hover,QListWidget::item:hover {background:#262634;color:white;}
QTableWidget::item:selected,QListWidget::item:selected {background:@soft;color:#fff;}
QHeaderView {background:transparent;}
QPushButton::menu-indicator {subcontrol-position:right center;right:4px;}
QPushButton#menu {padding-right:24px;}
QHeaderView::section {background:#1d1d28;color:#b7b5c7;font:600 9pt "Segoe UI";text-align:left;padding:9px;border:0;}
QTabWidget::pane {border:0;background:#0d0d12;}
QTabBar::tab {font:600 10pt "Segoe UI";background:#171720;color:#b6b6c7;padding:9px 12px;margin-right:4px;border-radius:8px;}
QTabBar::tab:hover {color:white;background:#22222f;}
QTabBar::tab:selected {color:#fff;background:@soft;border-bottom:2px solid @edge;}
QSlider {background:transparent;border:none;min-height:20px;}
QSlider::groove:horizontal {background:#3d3c50;height:4px;border-radius:2px;}
QSlider::sub-page:horizontal {background:@edge;border-radius:2px;}
QSlider::handle:horizontal {width:12px;margin:-4px 0;border-radius:6px;background:#f4f3ff;}
QSlider::handle:horizontal:hover {background:@light;}
QSlider::handle:horizontal:disabled {background:#666579;}
QSlider::sub-page:horizontal:disabled {background:#4a495d;}
QProgressBar {border:none;background:#373347;border-radius:3px;max-height:6px;}
QProgressBar::chunk {background:@edge;border-radius:3px;}
QScrollArea {border:0;}
QScrollBar:vertical {background:transparent;width:12px;margin:0;}
QScrollBar:horizontal {background:transparent;height:12px;margin:0;}
QScrollBar::handle {background:#444454;border:3px solid transparent;border-radius:5px;min-height:28px;min-width:28px;}
QScrollBar::handle:hover {background:#77778b;}
QScrollBar::add-line,QScrollBar::sub-line {width:0;height:0;}
QScrollBar::add-page,QScrollBar::sub-page {background:transparent;}
QSplitter::handle {background:transparent;}
QSplitter::handle:hover {background:#38364a;border-radius:4px;}
QToolTip {background:#272735;color:#f4f3fa;padding:6px;border:1px solid #585872;}
QPushButton:focus,QPushButton#nav:focus,QPushButton#ghost:focus,QPushButton#flat:focus,QPushButton#main:focus,
QPushButton#link:focus,QPushButton#play:focus,QTableWidget:focus,QListWidget:focus,QPlainTextEdit:focus,QLineEdit:focus,
QLineEdit#search:focus,QAbstractSpinBox:focus,QComboBox:focus {border:1px solid @light;}
QSlider::handle:horizontal:focus {background:@light;}
QCheckBox:focus {color:@light;}
"""

def stylesheet(theme="Фиолетовый"):
    css = _RULES
    for token, color in zip(("base","edge","light","soft","deep"), THEMES.get(theme, next(iter(THEMES.values())))):
        css = css.replace("@"+token, color)
    return css

# Paths share a 24-unit grid. No system emoji or icon font is required.
PATHS = {
    "live":"M2 12h3l3-7 4 14 3-10 2 3h5 M19 4v4m-2-2h4",
    "pin":"M8 3h10l-2 4v4l3 4H5l3-4V7L6 3zM12 15v6",
    "home":"M3 4h7v6H3z M14 4h7v6h-7z M3 14h7v6H3z M14 14h7v6h-7z",
    "track":"M4 6h5m4 0h7M4 12h10m4 0h2M4 18h3m4 0h9M9 4v4h4V4zM14 10v4h4v-4zM7 16v4h4v-4z",
    "mix":"M3 6h7m4 0h7M3 12h2m4 0h12M3 18h12m4 0h2M10 4h4v4h-4zM5 10h4v4H5zM15 16h4v4h-4z",
    "audio":"M3 10v4M7.5 6v12M12 3v18M16.5 8v8M21 10v4",
    "art":"M6 3h12q3 0 3 3v12q0 3-3 3H6q-3 0-3-3V6q0-3 3-3ZM4 17l5-5 3 3 4-5 5 6M8 8h.6",
    "video":"M5 4h14q2 0 2 2v12q0 2-2 2H5q-2 0-2-2V6q0-2 2-2ZM3 9h18M9 4L6 9M16 4l-3 5M10 12l4 2.5-4 2.5z",
    "plan":"M3 7q0-2 2-2h14q2 0 2 2v12q0 2-2 2H5q-2 0-2-2ZM7 3v4M17 3v4M3 10h18M8 15l2 2 5-4",
    "stats":"M4 20V9h4v11zM10 20V4h4v16zM16 20v-7h4v7z",
    "link":"M10 13.5a5 5 0 0 0 7 0l3-3a5 5 0 0 0-7-7l-1.5 1.5M14 10.5a5 5 0 0 0-7 0l-3 3a5 5 0 0 0 7 7l1.5-1.5",
    "nova":"M10 3C11 10 12 12 19 13C12 14 11 15 10 22C9 15 8 14 1.5 13C8 12 9 10 10 3ZM19 2v6M16 5h6",
    "gear":"M9 4l1-2h4l1 2 2 1 2-.3 2 3.5-1.4 1.5v4.4l1.4 1.6-2 3.6-2-.4-2 1-1 2h-4l-1-2-2-1-2 .4-2-3.6 1.4-1.6V9.7L3 8.2l2-3.5 2 .3z M15.5 12a3.5 3.5 0 1 1-7 0a3.5 3.5 0 1 1 7 0",
    "plus":"M5 12h14M12 5v14",
    "search":"M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0M15 15l6 6",
    "folder":"M3 6q0-2 2-2h5l3 3h6q2 0 2 2v9q0 2-2 2H5q-2 0-2-2ZM4 10h16",
    "import":"M12 3v12M7 10l5 5 5-5M3 15v5h18v-5",
    "archive":"M3 4h18v5H3zM5 9v11h14V9M10 13h4",
    "arrow":"M4 12h15M13 6l6 6-6 6",
    "external":"M13 4h7v7M20 4L10 14M9 5H4v15h15v-5",
    "copy":"M9 9h11v12H9zM5 15H3V3h11v2",
    "expand":"M3 9V3h6M15 3h6v6M3 15v6h6M15 21h6v-6",
    "save":"M4 4h13l3 3v13H4zM8 4v5h7V4M8 20v-7h8v7",
    "time":"M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 7v5l3 2",
    "play":"M7 4L20 12 7 20Z",
    "pause":"M6 5h4v14H6zM14 5h4v14h-4z",
    "stop":"M6 6h12v12H6z",
    "volume":"M3 9h4l5-5v16l-5-5H3zM16 8q4 4 0 8M19 5q6 7 0 14",
    "mute":"M3 9h4l5-5v16l-5-5H3zM16 10l5 5M16 15l5-5",
    "list":"M4 6h1m4 0h11M4 12h1m4 0h11M4 18h1m4 0h11",
}
NAV = ("home","track","audio","art","video","plan","stats","link","nova","gear","mix","live")


def raster(svg, n):
    out = QPixmap(n, n)
    out.fill(Qt.GlobalColor.transparent)
    painter = QPainter(out)
    QSvgRenderer(QByteArray(svg.encode("utf8"))).render(painter)
    painter.end()
    return out


def icon(name, color="#dcd9eb"):
    result = QIcon()
    for state, ink in ((QIcon.State.Off, color), (QIcon.State.On, "#ffffff")):
        fill = ink if name in ("play","pause","stop") else "none"
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
               f'<path d="{PATHS[name]}" stroke="{ink}" stroke-width="1.75" fill="{fill}" '
               'stroke-linecap="round" stroke-linejoin="round"/></svg>')
        result.addPixmap(raster(svg, 64), QIcon.Mode.Normal, state)
    return result


def decorate(button, name, tip="", size=17, ink="#e5e3f4"):
    button.setIcon(icon(name, ink))
    button.setIconSize(QSize(size, size))
    if tip:
        button.setToolTip(tip)
        button.setAccessibleName(tip)
    return button


def mark(n, tile=False):
    back = '<rect width="100" height="100" rx="23" fill="#161023"/>' if tile else ""
    return raster(f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">
    <defs><linearGradient id="ink" x1="0%" y1="0%" x2="50%" y2="100%">
    <stop stop-color="#e3cdff"/><stop offset=".47" stop-color="#b283ff"/>
    <stop offset="1" stop-color="#7534ff"/></linearGradient></defs>{back}
    <path d="M3 21H22L35 60L49 21H63L41 81H27Z" fill="url(#ink)"/>
    <path d="M58 45L65 60L79 21H97L73 81H58L50 65Z" fill="url(#ink)"/>
    </svg>""", n)


def write_icon(path):
    """Multi-resolution Windows icon with lossless PNG entries."""
    images = []
    for n in (16, 24, 32, 48, 64, 128, 256):
        data = QBuffer()
        data.open(QIODevice.OpenModeFlag.WriteOnly)
        if not mark(n, True).save(data, "PNG"):
            raise OSError("Не удалось создать значок")
        images.append((n, bytes(data.data())))
    offset = 6 + 16 * len(images)
    with Path(path).open("wb") as out:
        out.write(struct.pack("<HHH", 0, 1, len(images)))
        for n, content in images:
            out.write(struct.pack("<BBBBHHII", n % 256, n % 256, 0, 0, 1, 32, len(content), offset))
            offset += len(content)
        for _, content in images:
            out.write(content)


class Check(QCheckBox):
    """Keep Qt input, focus, mnemonics and accessibility, paint a high-contrast indicator."""
    def paintEvent(self,event):
        super().paintEvent(event)
        option=QStyleOptionButton()
        self.initStyleOption(option)
        box=self.style().subElementRect(QStyle.SubElement.SE_CheckBoxIndicator,option,self)
        p=QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.translate(box.topLeft())
        p.scale(box.width()/16,box.height()/16)
        checked=self.isChecked()
        accent=self.palette().highlight().color()
        edge="#e0d4ff" if self.hasFocus() or self.underMouse() else "#9290aa"
        p.setOpacity(1.0 if self.isEnabled() else .58)
        p.setPen(QPen(QColor(edge),1.35))
        p.setBrush(accent if checked else QColor("#14141e"))
        p.drawRoundedRect(QRectF(.75,.75,14.5,14.5),4,4)
        if checked:
            check=QPainterPath(QPointF(4,8))
            check.lineTo(7,11)
            check.lineTo(12,5)
            p.setPen(QPen(QColor("white"),1.85,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap,Qt.PenJoinStyle.RoundJoin))
            p.drawPath(check)
        p.end()


def nova_orb():
    widget=QLabel()
    svg="""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 60 60">
      <defs><radialGradient id="orb" cx="32%" cy="25%" r="78%">
      <stop stop-color="#eddfff"/><stop offset=".22" stop-color="#bf94ff"/>
      <stop offset=".52" stop-color="#7032df"/><stop offset=".8" stop-color="#391463"/>
      <stop offset="1" stop-color="#9c73fc"/></radialGradient></defs>
      <circle cx="30" cy="30" r="27" fill="#7032df" opacity=".12"/>
      <circle cx="30" cy="30" r="20" fill="url(#orb)"/>
      <path d="M6 39Q27 54 55 18Q40 44 6 39" fill="#ebcbff" opacity=".8"/>
    </svg>"""
    pix=raster(svg,100)
    pix.setDevicePixelRatio(2)
    widget.setPixmap(pix)
    widget.setFixedSize(50,50)
    return widget


class ShortLabel(QLabel):
    """Paint plain, single-line text with a real ellipsis. Keep full text for accessibility."""
    def __init__(self, name="muted", text=""):
        super().__init__()
        self.setObjectName(name)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setText(text)

    def setText(self, value):
        super().setText(value)
        self.setToolTip(value)
        self.setAccessibleName(value)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setPen(self.palette().windowText().color())
        r = self.contentsRect()
        line = self.fontMetrics().elidedText(self.text().replace("\n"," "), Qt.TextElideMode.ElideRight, r.width())
        p.drawText(r, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, line)
        p.end()


class PositionSlider(QSlider):
    """Click anywhere to seek. Dragging the thumb and keyboard steps still work."""
    def mousePressEvent(self, event):
        opt = QStyleOptionSlider()
        self.initStyleOption(opt)
        thumb = self.style().subControlRect(QStyle.ComplexControl.CC_Slider, opt,
                                             QStyle.SubControl.SC_SliderHandle, self)
        if event.button() == Qt.MouseButton.LeftButton and not thumb.contains(event.position().toPoint()):
            span = max(1, self.width() - thumb.width())
            pos = round(event.position().x() - thumb.width()/2)
            self.setValue(QStyle.sliderValueFromPosition(self.minimum(), self.maximum(), pos, span, opt.upsideDown))
            self.setSliderDown(True)
            self.sliderMoved.emit(self.value())
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        self.setSliderDown(False)


class SessionProgress(QFrame):
    """Milestones of the selected release, independent of the current edit."""
    def __init__(self):
        super().__init__()
        self.setObjectName("transparent")
        self.setFixedHeight(7)
        self.steps=(False,)*4

    def set_steps(self,values):
        self.steps=tuple(map(bool,values))
        self.setAccessibleName(f"Заполнено {sum(self.steps)} из {len(self.steps)}")
        self.update()

    def paintEvent(self,event):
        p=QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        width=(self.width()-15)/4
        for i,done in enumerate(self.steps):
            p.setBrush(self.palette().highlight() if done else QColor("#393748"))
            p.drawRoundedRect(QRectF(i*(width+5),1,width,5),2.5,2.5)
        p.end()


class IntroArt(QFrame):
    """Three music miniatures for the first session. Collapse on short screens."""
    def __init__(self,sym):
        super().__init__()
        self.sym=sym
        self.setObjectName("transparent")
        self.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Ignored)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def paintEvent(self,event):
        import math
        if self.height()<48 or self.width()<90: return
        p=QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.translate(self.width()/2,self.height()/2)
        k=min(self.width()/282,self.height()/155,1.5)
        p.scale(k,k)
        glow=QRadialGradient(0,0,115)
        glow.setColorAt(0,QColor(118,76,238,83))
        glow.setColorAt(1,QColor(97,57,218,0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(glow)
        p.drawEllipse(QPointF(0,0),114,114)
        if self.sym=="folder":
            p.rotate(-9)
            for i in range(3):
                p.save()
                p.translate(15-i*15,15-i*15)
                box=QLinearGradient(-57,-40,54,36)
                box.setColorAt(0,QColor(["#513f91","#8060d8","#b199fb"][i]))
                box.setColorAt(.61,QColor(["#261b47","#6741b6","#6734c4"][i]))
                box.setColorAt(1,QColor("#211d49"))
                p.setPen(QPen(QColor(215,198,255,136),.9))
                p.setBrush(box)
                p.drawRoundedRect(QRectF(-52,-34,104,68),8,8)
                if i==2:
                    for j in range(23):
                        v=1.5+math.sin(j/22*math.pi)*(.3+.7*abs(math.cos(j*4.3)))*18
                        p.setPen(QPen(QColor("#efeaff"),2,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap))
                        p.drawLine(QPointF(j*3.5-38,-v),QPointF(j*3.5-38,v))
                p.restore()
        elif self.sym=="list":
            for i,y in enumerate((-35,0,35)):
                p.setPen(QPen(QColor("#54426f"),.8))
                p.setBrush(QColor("#201c33"))
                p.drawRoundedRect(QRectF(-97+i*8,y-14,178,28),6,6)
                source=QColor(["#9678ff","#59b1eb","#cb80f4"][i])
                p.setBrush(source)
                p.drawRoundedRect(QRectF(-92+i*8,y-9,18,18),4,4)
                p.setPen(QPen(source,2))
                for j in range(43):
                    h=1+abs(math.sin((j+7)*(.54+i)))*math.sin(j/43*math.pi)*7
                    x=-64+i*8+j*3.1
                    p.drawLine(QPointF(x,y-h),QPointF(x,y+h))
        else:
            p.setBrush(Qt.BrushStyle.NoBrush)
            for j in range(48):
                b=j/48*math.tau
                p.setPen(QPen(QColor(170+int(65*math.sin(b)),139+int(55*math.cos(b)),255,142),.85))
                line=QPainterPath()
                for i in range(131):
                    t=i/130*math.tau
                    r=47+10*math.cos(3*t+b)+5*math.sin(t*6-2*b)
                    x=r*math.cos(t)*1.12
                    y=r*math.sin(t)
                    if i: line.lineTo(x,y)
                    else: line.moveTo(x,y)
                p.drawPath(line)
            p.drawPixmap(-18,-18,36,36,icon("nova","#d3bfff").pixmap(88,88))
        p.end()


class Banner(QFrame):
    """Record and sleeve drawn at device resolution. Only redraw on size or art change."""
    def __init__(self):
        super().__init__()
        self.theme=next(iter(THEMES))
        self.art=None
        self.key=None
        self.setMinimumHeight(206)

    def set_cover(self,path):
        self.art=None
        if path:
            reader=QImageReader(str(path))
            reader.setAutoTransform(True)
            if reader.canRead():
                reader.setScaledSize(QSize(512,512))
                cover=reader.read()
                if not cover.isNull(): self.art=QPixmap.fromImage(cover)
        self.key=None
        self.update()

    def paintEvent(self,event):
        key=(self.size(),self.devicePixelRatioF(),self.theme)
        if key!=self.key:
            self.key=key
            self.surface=self.paint_album()
        p=QPainter(self)
        p.drawPixmap(0,0,self.surface)
        p.end()

    def paint_album(self):
        w,h=self.width(),self.height()
        d=self.devicePixelRatioF()
        img=QPixmap(round(w*d),round(h*d))
        img.setDevicePixelRatio(d)
        img.fill(Qt.GlobalColor.transparent)
        p=QPainter(img)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        base,edge,light,soft,deep,second=THEMES[self.theme]
        cut=QPainterPath()
        cut.addRoundedRect(QRectF(.7,.7,w-1.4,h-1.4),21,21)
        p.setClipPath(cut)
        bg=QLinearGradient(0,h,w,0)
        for t,ink in [(0,"#171623"),(.3,"#1a1729"),(.59,deep),(.85,base),(1,"#15121e")]:
            bg.setColorAt(t,QColor(ink))
        p.fillPath(cut,bg)
        for x,y,r,col in [(.72,.25,.33,edge),(.9,1.24,.25,second),(.58,1.1,.19,base)]:
            g=QRadialGradient(w*x,h*y,w*r)
            a=QColor(col)
            a.setAlpha(165)
            g.setColorAt(0,a)
            a.setAlpha(0)
            g.setColorAt(1,a)
            p.fillPath(cut,g)
        # Engraved lines fade toward the text column.
        for j in range(41):
            line=QPainterPath(QPointF(.31*w,h*(1.3+j*.008)))
            line.cubicTo(w*.56,h*(.9-j*.026),w*.56,h*(.07+j*.027),w*1.03,h*(-.95+j*.045))
            p.setPen(QPen(QColor(246,225,255,25+j//2),.72))
            p.drawPath(line)
        p.save()
        radius=min(.195*w,.95*h)
        p.translate(w*.846,h*.53)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(4,3,12,180))
        p.drawEllipse(QPointF(4,12),radius+7,radius+7)
        sheen=QConicalGradient(0.,0.,-19.)
        for t,tone in [(0,"#12121b"),(.09,"#282636"),(.16,"#070711"),(.225,"#423e55"),
                 (.24,"#80789a"),(.271,"#39394e"),(.346,"#11101c"),(.45,"#080810"),
                 (.52,"#333040"),(.62,"#0b0a13"),(.718,"#4a4359"),(.755,"#797194"),
                 (.83,"#282233"),(.925,"#070710"),(1,"#12121b")]:
            sheen.setColorAt(t,QColor(tone))
        p.setBrush(sheen)
        p.setPen(QPen(QColor(220,211,252,125),2.1))
        p.drawEllipse(QPointF(0,0),radius,radius)
        p.setBrush(Qt.BrushStyle.NoBrush)
        for i in range(4,int(radius*.69)):
            r=radius-i
            p.setPen(QPen(QColor(0,0,5,148) if i%2 else QColor(242,226,255,24 if i%19 else 81),.76))
            p.drawEllipse(QPointF(0,0),r,r)
        label=radius*.292
        stamp=QLinearGradient(-label,-label,label,label)
        stamp.setColorAt(0,QColor(light))
        stamp.setColorAt(.49,QColor(base))
        stamp.setColorAt(1,QColor(deep))
        p.setPen(QPen(QColor(16,12,27),3))
        p.setBrush(stamp)
        p.drawEllipse(QPointF(0,0),label,label)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(246,239,255,138),.75))
        for n in (.79,.88): p.drawEllipse(QPointF(0,0),label*n,label*n)
        p.setBrush(QColor("#171320"))
        p.drawEllipse(QPointF(0,0),4.6,4.6)
        p.restore()
        if w>735 or self.art:
            p.save()
            p.translate(w*(.653 if w>850 else .712),h*.50)
            p.rotate(-6.)
            a=min(h*.773,w*.187)
            p.scale(a/256,a/256)
            p.translate(-128.,-128.)
            p.setPen(Qt.PenStyle.NoPen)
            for i in range(20,0,-1):
                p.setBrush(QColor(7,3,19,13))
                p.drawRoundedRect(QRectF(6-i,11-i,256+i*2,256+i*2),9,9)
            box=QPainterPath()
            box.addRoundedRect(QRectF(0,0,256,256),6,6)
            p.setClipPath(box,Qt.ClipOperation.IntersectClip)
            if self.art:
                p.drawPixmap(0,0,256,256,self.art)
            else:
                foil=QLinearGradient(25,0,231,254)
                for t,col in [(0,edge),(.19,soft),(.39,"#161227"),(.66,"#0b0b11"),(.95,deep),(1,second)]:
                    foil.setColorAt(t,QColor(col))
                p.fillPath(box,foil)
                for i in range(52):
                    m=QPainterPath(QPointF(-5,146+i*1.55))
                    m.cubicTo(66,292+i*.65,196,88+i*3.5,260,188+i*.85)
                    p.setPen(QPen(QColor(207,181,255,65+i*2),.95))
                    p.drawPath(m)
                p.drawPixmap(58,30,140,140,mark(420))
                p.setFont(QFont("Segoe UI",9,QFont.Weight.DemiBold))
                p.setPen(QColor("#ebe4ff"))
                p.drawText(QRectF(0,156,256,25),Qt.AlignmentFlag.AlignCenter,"I W E E L E E S")
            p.setPen(QPen(QColor(243,228,255,147),2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(box)
            p.restore()
        p.setPen(QPen(QColor(230,210,255,55),1.3))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(cut)
        p.end()
        return img


def dot(index):
    shade=("#a4a2c3","#789aff","#ff9478","#be94ff","#66cce7","#97d66f","#f2c16c","#61dfc7")[index]
    return QIcon(raster('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10">'
                        f'<circle r="4" cx="5" cy="5" fill="{shade}"/></svg>',10))


def sleeve(key, n=72):
    """A deterministic record sleeve when a track has no exported artwork."""
    combos = (("#291944","#9562ff"),("#092f3a","#20cdba"),("#442138","#ff8cb8"),
              ("#132855","#569bff"),("#552414","#ff9555"),("#20204a","#928bff"))
    low, high = combos[key % len(combos)]
    surface = QPixmap(n,n)
    surface.fill(Qt.GlobalColor.transparent)
    p = QPainter(surface)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(n/100,n/100)
    edge = QPainterPath()
    edge.addRoundedRect(QRectF(0,0,100,100),15,15)
    p.setClipPath(edge)
    grad = QLinearGradient(12,5,84,95)
    grad.setColorAt(0,QColor(high))
    grad.setColorAt(1,QColor(low))
    p.fillPath(edge,grad)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(12,10,22,207))
    p.drawEllipse(QPointF(57,56),46,46)
    p.setBrush(QColor(high))
    p.drawEllipse(QPointF(57,56),15,15)
    p.setPen(QPen(QColor(255,255,255,56),1.6))
    for r in (24,29,35,39):
        p.drawArc(QRectF(57-r,56-r,r*2,r*2),25*16,212*16)
    p.end()
    return surface
