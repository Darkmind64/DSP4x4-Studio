"""Bandeaux propres à certains styles, affichés en haut de la Console.

vu    : pont de 4 vumètres à aiguille (sorties) — Grande console
vfd   : afficheur fluorescent : preset, volume, niveaux en segments — Hi-fi rétro
touch : grand volume tactile avec gros boutons — Tactile
"""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QSizePolicy, QWidget

from . import skins
from .widgets import Themed


class VuBridge(QWidget):
    NAMES = ["OUT 1", "OUT 2", "OUT 3", "OUT 4"]

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(130)
        self.vals = [-60.0] * 4
        self.names = list(self.NAMES)

    def set_levels(self, db):
        for i in range(4):
            target = db[4 + i]
            self.vals[i] += (target - self.vals[i]) * (0.35 if target > self.vals[i] else 0.12)   # balistique VU
        self.update()

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        w = self.width() / 4
        for i in range(4):
            r = QRectF(i * w + 6, 4, w - 12, self.height() - 8)
            p.setPen(QPen(QColor("#121315"), 3)); p.setBrush(QColor("#121315")); p.drawRoundedRect(r, 6, 6)
            face = r.adjusted(6, 6, -6, -6)
            g = QLinearGradient(0, face.top(), 0, face.bottom())
            g.setColorAt(0, QColor("#FBE7B0")); g.setColorAt(1, QColor("#E8C778"))
            p.setPen(Qt.NoPen); p.setBrush(g); p.drawRoundedRect(face, 4, 4)
            pivot = QPointF(face.center().x(), face.bottom() + face.height() * 0.05)
            rad = face.height() * 0.80
            # échelle VU : -20..+3 VU ; 0 VU = -18 dBFS
            p.setFont(QFont("Barlow Condensed", 7))
            for vu in (-20, -10, -7, -5, -3, -2, -1, 0, 1, 2, 3):
                a = self._ang(vu)
                col = QColor("#B3261E") if vu > 0 else QColor("#2A2723")
                p.setPen(QPen(col, 1.6))
                o = QPointF(pivot.x() + rad * math.sin(a), pivot.y() - rad * math.cos(a))
                ii = QPointF(pivot.x() + (rad - 7) * math.sin(a), pivot.y() - (rad - 7) * math.cos(a))
                p.drawLine(ii, o)
                t = QPointF(pivot.x() + (rad - 16) * math.sin(a), pivot.y() - (rad - 16) * math.cos(a))
                p.drawText(QRectF(t.x() - 10, t.y() - 6, 20, 12), Qt.AlignCenter, f"{vu:+d}" if vu else "0")
            red = QPainterPath()
            p.setPen(QPen(QColor("#B3261E"), 3)); p.setBrush(Qt.NoBrush)
            rr = QRectF(pivot.x() - rad, pivot.y() - rad, 2 * rad, 2 * rad)
            a0, a1 = math.degrees(self._ang(0)), math.degrees(self._ang(3))
            p.drawArc(rr, int((90 - a1) * 16), int((a1 - a0) * 16))
            p.setPen(QColor("#2A2723")); p.setFont(QFont("Barlow Condensed", 9, QFont.Bold))
            p.drawText(QRectF(face.left() + 8, face.top() + 4, face.width() - 16, 16), Qt.AlignLeft, self.names[i])
            p.drawText(QRectF(face.left() + 8, face.top() + 4, face.width() - 16, 16), Qt.AlignRight, "VU")
            vu = max(-22.0, min(4.0, self.vals[i] + 18))
            a = self._ang(vu)
            p.save(); p.setClipRect(face)
            p.setPen(QPen(QColor("#1A1A1A"), 1.6))
            p.drawLine(pivot, QPointF(pivot.x() + (rad + 2) * math.sin(a), pivot.y() - (rad + 2) * math.cos(a)))
            p.restore()

    @staticmethod
    def _ang(vu):
        # -20 VU → -42°, +3 VU → +42° (échelle compressée vers le bas)
        x = (10 ** (vu / 20) - 0.1) / (10 ** (3 / 20) - 0.1)
        return math.radians(-50 + 100 * max(0.0, min(1.05, x)))


class VfdBanner(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(96)
        self.preset, self.vol, self.muted = "—", 0.0, False
        self.levels = [-120.0] * 8

    def set_levels(self, db):
        self.levels = list(db); self.update()

    def set_info(self, preset=None, vol=None, muted=None):
        if preset is not None:
            self.preset = preset
        if vol is not None:
            self.vol = vol
        if muted is not None:
            self.muted = muted
        self.update()

    def paintEvent(self, _):
        t = Themed.theme
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        p.setPen(QPen(QColor("#000"), 2)); p.setBrush(QColor("#06100F")); p.drawRoundedRect(r, 6, 6)
        g = QLinearGradient(0, r.top(), 0, r.bottom()); g.setColorAt(0, QColor(255, 255, 255, 14)); g.setColorAt(0.5, QColor(0, 0, 0, 0))
        p.setBrush(g); p.drawRoundedRect(r, 6, 6)
        vfd = t.c("vfd")
        glow = QColor(vfd); glow.setAlpha(60)

        def txt(rect, s, size, align=Qt.AlignLeft | Qt.AlignVCenter, col=vfd):
            f = QFont(t.mono); f.setPixelSize(size); p.setFont(f)
            p.setPen(glow); p.drawText(rect.translated(0.8, 0.8), align, s)
            p.setPen(col); p.drawText(rect, align, s)
        txt(QRectF(r.left() + 16, r.top() + 6, 160, 22), "PRESET", 18, col=t.c("muted"))
        txt(QRectF(r.left() + 16, r.top() + 26, 360, 56), self.preset.upper(), 46)
        vol = "MUTE" if self.muted else f"{self.vol:+.1f}dB"
        txt(QRectF(r.right() - 230, r.top() + 6, 214, 22), "VOLUME", 18, Qt.AlignRight | Qt.AlignVCenter, t.c("muted"))
        txt(QRectF(r.right() - 230, r.top() + 26, 214, 56), vol, 46, Qt.AlignRight | Qt.AlignVCenter,
            t.c("danger") if self.muted else vfd)
        # 8 barres segmentées
        x0, x1 = r.left() + 390, r.right() - 250
        if x1 - x0 > 120:
            n = 8; bw = (x1 - x0) / n
            labels = ["A", "B", "C", "D", "1", "2", "3", "4"]
            for i in range(n):
                br = QRectF(x0 + i * bw + 6, r.top() + 12, bw - 12, r.height() - 40)
                skins.paint_meter(p, t, br, self.levels[i], self.levels[i], False)
                txt(QRectF(br.left(), br.bottom() + 2, br.width(), 18), labels[i], 18, Qt.AlignCenter, t.c("muted"))


class TouchBanner(QWidget):
    """Grand volume tactile : glisser horizontalement, gros boutons − / + / Mute."""
    nudge = Signal(float)
    setDb = Signal(float)
    muteToggled = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(int(84 * (Themed.theme.scale if Themed.theme else 1)))
        self.vol, self.muted = 0.0, False
        h = QHBoxLayout(self); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(12)
        self.b_minus = QPushButton("−"); self.b_plus = QPushButton("+"); self.b_mute = QPushButton("Muet")
        self.b_mute.setCheckable(True); self.b_mute.setObjectName("mute")
        for b in (self.b_minus, self.b_plus, self.b_mute):
            b.setFixedHeight(self.height() - 8); b.setMinimumWidth(self.height())
            if b is not self.b_mute:
                b.setObjectName("big")
        self.bar = _TouchBar(self)
        h.addWidget(self.b_minus); h.addWidget(self.bar, 1); h.addWidget(self.b_plus); h.addWidget(self.b_mute)
        self.b_minus.clicked.connect(lambda: self.nudge.emit(-1.0))
        self.b_plus.clicked.connect(lambda: self.nudge.emit(1.0))
        self.b_mute.clicked.connect(self.muteToggled.emit)

    def set_info(self, preset=None, vol=None, muted=None):
        if vol is not None:
            self.vol = vol
        if muted is not None:
            self.muted = muted
            self.b_mute.setChecked(muted)
        self.bar.update()

    def set_levels(self, db):
        pass


class _TouchBar(QWidget):
    LO, HI = -40.0, 10.0

    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner
        self.setCursor(Qt.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def _db(self, x):
        f = max(0.0, min(1.0, (x - 10) / max(1, self.width() - 20)))
        return round((self.LO + f * (self.HI - self.LO)) * 2) / 2

    def mousePressEvent(self, e):
        self.owner.setDb.emit(self._db(e.position().x()))

    def mouseMoveEvent(self, e):
        if e.buttons() & Qt.LeftButton:
            self.owner.setDb.emit(self._db(e.position().x()))

    def paintEvent(self, _):
        t = Themed.theme
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(2, 4, -2, -4)
        p.setPen(Qt.NoPen); p.setBrush(t.c("panel")); p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        f = (max(self.LO, min(self.HI, self.owner.vol)) - self.LO) / (self.HI - self.LO)
        fill = QRectF(r.left(), r.top(), max(r.height(), r.width() * f), r.height())
        p.setBrush(t.c("muted") if self.owner.muted else t.c("accent"))
        p.drawRoundedRect(fill, r.height() / 2, r.height() / 2)
        p.setPen(t.c("accent_text") if f > 0.3 else t.c("text"))
        fnt = QFont(t.font); fnt.setPixelSize(int(r.height() * 0.42)); fnt.setBold(True); p.setFont(fnt)
        p.drawText(r.adjusted(24, 0, 0, 0), Qt.AlignLeft | Qt.AlignVCenter,
                   "MUET" if self.owner.muted else f"Volume  {self.owner.vol:+.1f} dB")


def make_banner(kind: str):
    return {"vu": VuBridge, "vfd": VfdBanner, "touch": TouchBanner}.get(kind, lambda: None)()
