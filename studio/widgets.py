"""Widgets dessinés à la main : bouton rotatif, fader, vumètre, tranche de console, navigation."""
from __future__ import annotations

import math
from typing import Callable

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget,
                               QInputDialog)

from .theme import Theme

MONO = QFont("JetBrains Mono")
MONO.setStyleHint(QFont.Monospace)


class Themed:
    theme: Theme = None  # injecté par la fenêtre principale


def card(parent=None, name="card") -> QFrame:
    f = QFrame(parent)
    f.setObjectName(name)
    return f


def label(text="", name="", parent=None) -> QLabel:
    l = QLabel(text, parent)
    if name:
        l.setObjectName(name)
    return l


# ------------------------------------------------------------------- Knob
class Knob(QWidget):
    """Bouton rotatif sur valeurs brutes entières. Glisser verticalement, molette, double-clic = défaut,
    Maj = réglage fin, clic droit = saisie directe."""
    valueChanged = Signal(int)

    def __init__(self, title: str, lo: int, hi: int, value: int, fmt: Callable[[int], str],
                 default: int | None = None, parse: Callable[[str], int] | None = None, size: int = 64, parent=None):
        super().__init__(parent)
        self.title, self.lo, self.hi, self.fmt, self.parse = title, lo, hi, fmt, parse
        self.default = value if default is None else default
        self._v = value
        self._size = size
        self._drag = None
        self.color: QColor | None = None
        self.setMinimumSize(size + 16, size + 38)
        self.setCursor(Qt.SizeVerCursor)
        self.setFocusPolicy(Qt.WheelFocus)
        self.setToolTip(f"{title}\nGlisser / molette · Maj = fin · double-clic = défaut · clic droit = saisir")

    def sizeHint(self):
        return QSize(self._size + 16, self._size + 38)

    def value(self) -> int:
        return self._v

    def setValue(self, v: int, emit: bool = False) -> None:
        v = max(self.lo, min(self.hi, int(round(v))))
        if v != self._v:
            self._v = v
            self.update()
            if emit:
                self.valueChanged.emit(v)

    def _frac(self) -> float:
        return (self._v - self.lo) / max(1, self.hi - self.lo)

    def mousePressEvent(self, e):
        if e.button() == Qt.RightButton and self.parse:
            txt, ok = QInputDialog.getText(self, self.title, f"{self.title} :", text=self.fmt(self._v))
            if ok:
                try:
                    self.setValue(self.parse(txt), emit=True)
                except ValueError:
                    pass
            return
        self._drag = (e.position().y(), self._v)

    def mouseMoveEvent(self, e):
        if self._drag:
            y0, v0 = self._drag
            span = self.hi - self.lo
            sens = 0.15 if e.modifiers() & Qt.ShiftModifier else 1.0
            self.setValue(v0 + (y0 - e.position().y()) * span / 200 * sens, emit=True)

    def mouseReleaseEvent(self, e):
        self._drag = None

    def mouseDoubleClickEvent(self, e):
        self.setValue(self.default, emit=True)

    def wheelEvent(self, e):
        step = max(1, (self.hi - self.lo) // 100)
        if e.modifiers() & Qt.ShiftModifier:
            step = 1
        self.setValue(self._v + (step if e.angleDelta().y() > 0 else -step), emit=True)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Up, Qt.Key_Right):
            self.setValue(self._v + 1, emit=True)
        elif e.key() in (Qt.Key_Down, Qt.Key_Left):
            self.setValue(self._v - 1, emit=True)
        else:
            super().keyPressEvent(e)

    def paintEvent(self, _):
        t = Themed.theme
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        s = self._size
        r = QRectF((self.width() - s) / 2, 2, s, s)
        acc = self.color or t.c("accent")
        pen = QPen(t.c("border"), 6, Qt.SolidLine, Qt.RoundCap)
        p.setPen(pen)
        p.drawArc(r.adjusted(4, 4, -4, -4), -45 * 16, 270 * 16)
        pen.setColor(acc)
        p.setPen(pen)
        span = int(-270 * 16 * self._frac())
        p.drawArc(r.adjusted(4, 4, -4, -4), 225 * 16, span)
        p.setPen(Qt.NoPen)
        p.setBrush(t.c("panel2"))
        inner = r.adjusted(13, 13, -13, -13)
        p.drawEllipse(inner)
        a = math.radians(225 - 270 * self._frac())
        c = inner.center()
        rad = inner.width() / 2 - 4
        p.setPen(QPen(t.c("text"), 2.5, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(c, QPointF(c.x() + rad * math.cos(a), c.y() - rad * math.sin(a)))
        p.setPen(t.c("text"))
        f = QFont(MONO); f.setPointSizeF(9.5); f.setBold(True); p.setFont(f)
        p.drawText(QRectF(0, s + 2, self.width(), 16), Qt.AlignCenter, self.fmt(self._v))
        p.setPen(t.c("muted"))
        f = QFont(); f.setPointSizeF(8.5); p.setFont(f)
        p.drawText(QRectF(0, s + 18, self.width(), 16), Qt.AlignCenter, self.title)


# ------------------------------------------------------------------ Meter
class Meter(QWidget):
    """Vumètre vertical -60..0 dBFS avec maintien de crête."""

    def __init__(self, width=8, parent=None):
        super().__init__(parent)
        self.setFixedWidth(width)
        self.level = -120.0
        self.peak = -120.0
        self._peak_age = 0
        self.muted = False

    def set_level(self, db: float) -> None:
        self.level = max(db, self.level - 2.0)          # retombée douce
        if db >= self.peak:
            self.peak, self._peak_age = db, 0
        else:
            self._peak_age += 1
            if self._peak_age > 25:
                self.peak -= 1.0
        self.update()

    @staticmethod
    def frac(db: float) -> float:
        return max(0.0, min(1.0, (db + 60) / 60))

    def paintEvent(self, _):
        t = Themed.theme
        p = QPainter(self)
        r = QRectF(self.rect())
        if self.muted:
            p.setOpacity(0.25)
        p.setPen(Qt.NoPen)
        p.setBrush(t.c("bg"))
        p.drawRoundedRect(r, 3, 3)
        h = r.height() * self.frac(self.level)
        g = QLinearGradient(0, r.bottom(), 0, r.top())
        g.setColorAt(0, t.c("ok")); g.setColorAt(0.7, t.c("ok")); g.setColorAt(0.87, t.c("warn")); g.setColorAt(1, t.c("danger"))
        p.setBrush(g)
        p.drawRoundedRect(QRectF(r.left(), r.bottom() - h, r.width(), h), 3, 3)
        if self.peak > -60:
            y = r.bottom() - r.height() * self.frac(self.peak)
            p.fillRect(QRectF(r.left(), y - 1, r.width(), 2), t.c("danger") if self.peak > -3 else t.c("text"))


# ------------------------------------------------------------------ Fader
class Fader(QWidget):
    valueChanged = Signal(int)

    def __init__(self, lo: int, hi: int, value: int, default: int, parent=None):
        super().__init__(parent)
        self.lo, self.hi, self._v, self.default = lo, hi, value, default
        self.setMinimumSize(28, 120)
        self.setCursor(Qt.SizeVerCursor)
        self.setFocusPolicy(Qt.WheelFocus)
        self.setToolTip("Glisser / molette · Maj = fin · double-clic = 0 dB")
        self._drag = None

    def value(self):
        return self._v

    def setValue(self, v, emit=False):
        v = max(self.lo, min(self.hi, int(round(v))))
        if v != self._v:
            self._v = v
            self.update()
            if emit:
                self.valueChanged.emit(v)

    def _y(self, v):
        m = 9
        return m + (self.height() - 2 * m) * (1 - (v - self.lo) / (self.hi - self.lo))

    def mousePressEvent(self, e):
        self._drag = (e.position().y(), self._v)

    def mouseMoveEvent(self, e):
        if self._drag:
            y0, v0 = self._drag
            sens = 0.2 if e.modifiers() & Qt.ShiftModifier else 1.0
            self.setValue(v0 + (y0 - e.position().y()) * (self.hi - self.lo) / (self.height() - 18) * sens, emit=True)

    def mouseReleaseEvent(self, e):
        self._drag = None

    def mouseDoubleClickEvent(self, e):
        self.setValue(self.default, emit=True)

    def wheelEvent(self, e):
        step = 1 if e.modifiers() & Qt.ShiftModifier else 5
        self.setValue(self._v + (step if e.angleDelta().y() > 0 else -step), emit=True)

    def paintEvent(self, _):
        t = Themed.theme
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        cx = self.width() / 2
        p.fillRect(QRectF(cx - 1.5, 9, 3, self.height() - 18), t.c("border"))
        p.setPen(QPen(t.c("muted"), 1))
        for v in (self.lo, self.default, self.hi):
            y = self._y(v)
            p.drawLine(QPointF(cx - 10, y), QPointF(cx - 6, y))
        y = self._y(self._v)
        p.setPen(Qt.NoPen)
        p.setBrush(t.c("text"))
        p.drawRoundedRect(QRectF(cx - 13, y - 7, 26, 14), 4, 4)
        p.setBrush(t.c("bg"))
        p.drawRect(QRectF(cx - 9, y - 0.75, 18, 1.5))


# ------------------------------------------------------------ ChannelStrip
class ChannelStrip(QFrame):
    """Tranche : nom, badges, vumètre + fader, gain, mute / phase / solo."""
    clicked = Signal(int)

    def __init__(self, ch: int, name: str, gain_fmt, parent=None):
        super().__init__(parent)
        self.ch = ch
        self.setObjectName("strip")
        self.setProperty("selected", False)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 10, 8, 10)
        lay.setSpacing(6)
        self.name = label(name, "title")
        self.name.setAlignment(Qt.AlignCenter)
        self.name.setCursor(Qt.PointingHandCursor)
        self.badges = label("", "muted")
        self.badges.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.name)
        lay.addWidget(self.badges)
        mid = QHBoxLayout()
        mid.setSpacing(6)
        self.meter = Meter(8)
        self.fader = Fader(0, 400, 280, 280)
        mid.addStretch(); mid.addWidget(self.meter); mid.addWidget(self.fader); mid.addStretch()
        lay.addLayout(mid, 1)
        self.gain = label("0.0 dB", "value")
        self.gain.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.gain)
        row = QHBoxLayout(); row.setSpacing(4)
        self.mute = self._btn("M", "mute", "Mute")
        self.phase = self._btn("Ø", "small", "Inversion de phase")
        row.addWidget(self.mute); row.addWidget(self.phase)
        self.solo = None
        if ch >= 4:
            self.solo = self._btn("S", "solo", "Solo (coupe les autres sorties)")
            row.addWidget(self.solo)
        lay.addLayout(row)
        self.gain_fmt = gain_fmt
        self.fader.valueChanged.connect(lambda v: self.gain.setText(gain_fmt(v)))
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def _btn(self, text, name, tip):
        b = QPushButton(text)
        b.setObjectName(name if name != "small" else "small")
        if name in ("mute", "solo"):
            b.setProperty("class", "small")
        b.setCheckable(True)
        b.setToolTip(tip)
        b.setFixedHeight(26)
        b.setMinimumWidth(30)
        return b

    def mousePressEvent(self, e):
        self.clicked.emit(self.ch)

    def set_selected(self, on: bool):
        self.setProperty("selected", on)
        self.style().unpolish(self); self.style().polish(self)


# ------------------------------------------------------------- NavButton
NAV_ICONS = {
    "mix": [(3, 16, 3, 4), (9, 16, 9, 7), (15, 16, 15, 5)],
    "out": "M2 12 C5 3 8 3 10 10 S15 17 18 8",
    "in": "M3 10 H8 L10 5 L12 15 L14 10 H17",
    "route": "M3 4 H17 V16 H3 Z M3 10 H17 M10 4 V16",
    "preset": "M5 3 H15 V17 L10 14 L5 17 Z",
    "tools": "M4 16 L12 8 M11 4 A4 4 0 1 0 16 9 L13 9 L11 7 Z",
    "measure": "M3 17 V10 M7 17 V5 M11 17 V12 M15 17 V8",
    "settings": "M10 6 A4 4 0 1 1 9.99 6 M10 1 V4 M10 16 V19 M1 10 H4 M16 10 H19",
}


def _path(spec) -> QPainterPath:
    path = QPainterPath()
    if isinstance(spec, list):
        for x1, y1, x2, y2 in spec:
            path.moveTo(x1, y1); path.lineTo(x2, y2)
        return path
    toks = spec.replace(",", " ").split()
    i = 0
    cmd = "M"
    cur = QPointF()
    while i < len(toks):
        if toks[i][0].isalpha():
            cmd = toks[i][0]; tail = toks[i][1:]
            if tail:
                toks[i] = tail
            else:
                i += 1
                if cmd == "Z":
                    path.closeSubpath(); continue
        n = lambda k: float(toks[i + k])
        if cmd == "M":
            cur = QPointF(n(0), n(1)); path.moveTo(cur); i += 2
        elif cmd == "L":
            cur = QPointF(n(0), n(1)); path.lineTo(cur); i += 2
        elif cmd == "H":
            cur = QPointF(n(0), cur.y()); path.lineTo(cur); i += 1
        elif cmd == "V":
            cur = QPointF(cur.x(), n(0)); path.lineTo(cur); i += 1
        elif cmd == "C":
            cur = QPointF(n(4), n(5)); path.cubicTo(n(0), n(1), n(2), n(3), n(4), n(5)); i += 6
        elif cmd == "S":
            cur = QPointF(n(2), n(3)); path.quadTo(n(0), n(1), n(2), n(3)); i += 4
        elif cmd == "A":
            r = n(0); x, y = n(5), n(6)
            path.addEllipse(QPointF((cur.x() + x) / 2, (cur.y() + y) / 2 + r / 2), r, r); cur = QPointF(x, y); i += 7
        elif cmd == "Z":
            path.closeSubpath()
        else:
            i += 1
    return path


class NavButton(QPushButton):
    def __init__(self, text, icon, parent=None):
        super().__init__(parent)
        self.text_, self.icon_ = text, _path(NAV_ICONS[icon])
        self.setCheckable(True)
        self.setFixedSize(68, 60)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(text)
        self.setStyleSheet("QPushButton{border:0;background:transparent;} QPushButton:checked{background:transparent;}")

    def paintEvent(self, _):
        t = Themed.theme
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        on = self.isChecked()
        if on or self.underMouse():
            bg = t.c("accent", 38 if on else 18)
            p.setPen(Qt.NoPen); p.setBrush(bg)
            p.drawRoundedRect(QRectF(self.rect()).adjusted(4, 2, -4, -2), 10, 10)
        col = t.c("accent") if on else t.c("muted")
        p.save()
        p.translate(self.width() / 2 - 10, 9)
        p.setPen(QPen(col, 1.7, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)); p.setBrush(Qt.NoBrush)
        p.drawPath(self.icon_)
        p.restore()
        p.setPen(col)
        f = QFont(); f.setPointSizeF(8); p.setFont(f)
        p.drawText(QRectF(0, 34, self.width(), 18), Qt.AlignCenter, self.text_)


class CompCurve(QWidget):
    """Courbe de transfert entrée/sortie du compresseur-limiteur."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.thr, self.ratio, self.knee = 20.0, 1.0, 0.0
        self.setMinimumSize(150, 130)

    def set(self, thr_db, ratio, knee_db):
        self.thr, self.ratio, self.knee = thr_db, ratio, knee_db
        self.update()

    def _out(self, x):
        t, r, k = self.thr, self.ratio, self.knee
        if r == 1:
            return x
        slope = 0 if math.isinf(r) else 1 / r
        if k > 0 and abs(x - t) <= k / 2:
            return x + (slope - 1) * (x - t + k / 2) ** 2 / (2 * k)
        return x if x < t else t + (x - t) * slope

    def paintEvent(self, _):
        t = Themed.theme
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(4, 4, -4, -4)
        lo, hi = -60.0, 20.0
        X = lambda v: r.left() + (v - lo) / (hi - lo) * r.width()
        Y = lambda v: r.bottom() - (v - lo) / (hi - lo) * r.height()
        p.setPen(Qt.NoPen); p.setBrush(t.c("bg")); p.drawRoundedRect(r, 6, 6)
        p.setPen(QPen(t.c("border"), 1))
        for v in range(-60, 21, 20):
            p.drawLine(QPointF(X(v), r.top()), QPointF(X(v), r.bottom()))
            p.drawLine(QPointF(r.left(), Y(v)), QPointF(r.right(), Y(v)))
        p.setPen(QPen(t.c("muted"), 1, Qt.DashLine)); p.drawLine(QPointF(X(lo), Y(lo)), QPointF(X(hi), Y(hi)))
        path = QPainterPath()
        for i in range(81):
            x = lo + i
            pt = QPointF(X(x), Y(max(lo, min(hi, self._out(x)))))
            path.moveTo(pt) if i == 0 else path.lineTo(pt)
        p.setPen(QPen(t.c("accent"), 2.4)); p.setBrush(Qt.NoBrush); p.drawPath(path)
        if self.thr < hi:
            p.setPen(QPen(t.c("warn"), 1)); p.drawLine(QPointF(X(self.thr), r.top()), QPointF(X(self.thr), r.bottom()))
