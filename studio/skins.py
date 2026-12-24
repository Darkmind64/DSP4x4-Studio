"""Dessin des commandes selon le style actif (boutons rotatifs, faders, vumètres, fonds)."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPen,
    QRadialGradient,
)

from .theme import CAP_COLORS, Theme


def font(t: Theme, mono=False, size=9.0, bold=False) -> QFont:
    f = QFont(t.mono if mono else t.font)
    f.setPointSizeF(size * t.scale)
    f.setBold(bold)
    return f


# =================================================================== boutons rotatifs
def paint_knob(p: QPainter, t: Theme, w: float, size: float, frac: float, value: str, title: str,
               color: QColor | None = None) -> None:
    p.setRenderHint(QPainter.Antialiasing)
    r = QRectF((w - size) / 2, 2, size, size)
    acc = color or t.c("accent")
    skin = t.knob
    if skin == "cap":                       # bouton de console à capuchon coloré
        cap = QColor(CAP_COLORS.get(title.upper(), "#5B6B7B")) if color is None else color
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 120)); p.drawEllipse(r.adjusted(4, 7, -4, -1))
        p.setBrush(QColor("#1E1F22")); p.drawEllipse(r.adjusted(4, 4, -4, -4))
        g = QRadialGradient(r.center() - QPointF(size * .12, size * .15), size * .45)
        g.setColorAt(0, cap.lighter(140)); g.setColorAt(1, cap.darker(115))
        p.setBrush(g); p.drawEllipse(r.adjusted(9, 8, -9, -10))
        # graduations
        p.setPen(QPen(QColor(t.strip_text or t.muted), 1.2))
        c = r.center()
        for k in range(11):
            a = math.radians(225 - 27 * k)
            p.drawLine(QPointF(c.x() + (size / 2 + 1) * math.cos(a), c.y() - (size / 2 + 1) * math.sin(a)),
                       QPointF(c.x() + (size / 2 - 2) * math.cos(a), c.y() - (size / 2 - 2) * math.sin(a)))
        a = math.radians(225 - 270 * frac)
        rad = size / 2 - 12
        p.setPen(QPen(QColor("#FFFFFF"), 2.6, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(c.x(), c.y() - 1), QPointF(c.x() + rad * math.cos(a), c.y() - 1 - rad * math.sin(a)))
        text_col = t.c("text")
    elif skin == "silver":                  # bouton alu brossé hi-fi
        c = r.center()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 150)); p.drawEllipse(r.adjusted(2, 5, -2, 1))
        p.setBrush(QColor("#9A9A97")); p.drawEllipse(r.adjusted(2, 2, -2, -2))
        g = QRadialGradient(c - QPointF(size * .15, size * .2), size * .55)
        g.setColorAt(0, QColor("#F2F2F0")); g.setColorAt(1, QColor("#B9B9B6"))
        p.setBrush(g); p.drawEllipse(r.adjusted(5, 5, -5, -5))
        p.setPen(QPen(QColor(0, 0, 0, 40), 1, Qt.DotLine)); p.setBrush(Qt.NoBrush)
        p.drawEllipse(r.adjusted(8, 8, -8, -8))
        a = math.radians(225 - 270 * frac)
        rad = size / 2 - 10
        p.setPen(QPen(QColor("#1A1A1A"), 3.2, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(c + QPointF(rad * .35 * math.cos(a), -rad * .35 * math.sin(a)),
                   c + QPointF(rad * math.cos(a), -rad * math.sin(a)))
        # point lumineux de position
        p.setPen(Qt.NoPen); p.setBrush(t.c("vfd"))
        p.drawEllipse(QPointF(c.x() + (size / 2 + 3) * math.cos(a), c.y() - (size / 2 + 3) * math.sin(a)), 2, 2)
        text_col = t.c("vfd")
    elif skin == "ring":                    # anneau épais (verre, tactile)
        th = max(7.0, size * .13)
        rr = r.adjusted(th / 2 + 1, th / 2 + 1, -th / 2 - 1, -th / 2 - 1)
        pen = QPen(t.c("panel2") if t.dark else t.c("border"), th, Qt.SolidLine, Qt.RoundCap)
        if t.material == "glass":
            pen.setColor(QColor(255, 255, 255, 40))
        p.setPen(pen); p.drawArc(rr, -45 * 16, 270 * 16)
        pen.setColor(acc); p.setPen(pen)
        p.drawArc(rr, 225 * 16, int(-270 * 16 * max(frac, 0.002)))
        p.setPen(t.c("text"))
        p.setFont(font(t, True, 9.5 if size < 70 else 11, True))
        p.drawText(rr, Qt.AlignCenter, value)
        p.setPen(t.c("muted")); p.setFont(font(t, False, 8.5))
        p.drawText(QRectF(0, size + 4, w, 18), Qt.AlignCenter, title)
        return
    else:                                   # arc (Moderne)
        pen = QPen(t.c("border"), 6, Qt.SolidLine, Qt.RoundCap)
        p.setPen(pen); p.drawArc(r.adjusted(4, 4, -4, -4), -45 * 16, 270 * 16)
        pen.setColor(acc); p.setPen(pen)
        p.drawArc(r.adjusted(4, 4, -4, -4), 225 * 16, int(-270 * 16 * frac))
        p.setPen(Qt.NoPen); p.setBrush(t.c("panel2"))
        inner = r.adjusted(13, 13, -13, -13)
        p.drawEllipse(inner)
        a = math.radians(225 - 270 * frac)
        c = inner.center(); rad = inner.width() / 2 - 4
        p.setPen(QPen(t.c("text"), 2.5, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(c, QPointF(c.x() + rad * math.cos(a), c.y() - rad * math.sin(a)))
        text_col = t.c("text")
    p.setPen(text_col)
    p.setFont(font(t, True, 11 if t.mono == "VT323" else 9.5, t.mono != "VT323"))
    p.drawText(QRectF(0, size + 2, w, 18), Qt.AlignCenter, value)
    p.setPen(t.c("muted"))
    p.setFont(font(t, False, 8.5, skin == "cap"))
    p.drawText(QRectF(0, size + 18, w, 16), Qt.AlignCenter, title.upper() if t.upper else title)


# ========================================================================= faders
def paint_fader(p: QPainter, t: Theme, w: float, h: float, y: float, marks: list[float]) -> None:
    p.setRenderHint(QPainter.Antialiasing)
    cx = w / 2
    if t.fader == "longthrow":
        p.setPen(Qt.NoPen); p.setBrush(QColor("#1B1C1F"))
        p.drawRoundedRect(QRectF(cx - 3, 9, 6, h - 18), 3, 3)
        p.setPen(QPen(QColor(t.strip_text or t.muted), 1))
        for m in marks:
            p.drawLine(QPointF(cx - 14, m), QPointF(cx - 8, m)); p.drawLine(QPointF(cx + 8, m), QPointF(cx + 14, m))
        cap = QRectF(cx - 16, y - 20, 32, 40)
        p.setPen(Qt.NoPen); p.setBrush(QColor(0, 0, 0, 120)); p.drawRoundedRect(cap.translated(0, 4), 3, 3)
        g = QLinearGradient(0, cap.top(), 0, cap.bottom())
        g.setColorAt(0, QColor("#4A4D53")); g.setColorAt(.46, QColor("#2A2C30")); g.setColorAt(.47, QColor("#F5F5F5"))
        g.setColorAt(.53, QColor("#F5F5F5")); g.setColorAt(.54, QColor("#2A2C30")); g.setColorAt(1, QColor("#3F4247"))
        p.setBrush(g); p.drawRoundedRect(cap, 3, 3)
    elif t.fader == "touch":
        tw = min(w - 4, 34 * t.scale)
        track = QRectF(cx - tw / 2, 6, tw, h - 12)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 30) if t.material == "glass" else t.c("panel2"))
        p.drawRoundedRect(track, tw / 2, tw / 2)
        fill = QRectF(track.left(), min(y, track.bottom() - tw), tw, track.bottom() - min(y, track.bottom() - tw))
        p.setBrush(t.c("accent")); p.drawRoundedRect(fill, tw / 2, tw / 2)
        p.setBrush(QColor("#FFFFFF")); p.setPen(QPen(QColor(0, 0, 0, 40), 1))
        d = tw - 8
        p.drawEllipse(QRectF(cx - d / 2, max(track.top() + 4, min(y - d / 2, track.bottom() - d - 4)), d, d))
    else:
        p.fillRect(QRectF(cx - 1.5, 9, 3, h - 18), t.c("border"))
        p.setPen(QPen(t.c("muted"), 1))
        for m in marks:
            p.drawLine(QPointF(cx - 10, m), QPointF(cx - 6, m))
        p.setPen(Qt.NoPen)
        if t.material == "brushed":
            g = QLinearGradient(0, y - 8, 0, y + 8)
            g.setColorAt(0, QColor("#F2F2F0")); g.setColorAt(1, QColor("#9A9A97")); p.setBrush(g)
        else:
            p.setBrush(t.c("text"))
        p.drawRoundedRect(QRectF(cx - 13, y - 7, 26, 14), 4, 4)
        p.setBrush(t.c("bg"))
        p.drawRect(QRectF(cx - 9, y - 0.75, 18, 1.5))


# ======================================================================== vumètres
def _frac(db: float) -> float:
    return max(0.0, min(1.0, (db + 60) / 60))


def paint_meter(p: QPainter, t: Theme, rect: QRectF, level: float, peak: float, muted: bool, horizontal=False) -> None:
    if muted:
        p.setOpacity(0.25)
    p.setPen(Qt.NoPen)
    if t.meter in ("led", "vfd"):
        n = max(6, min(16, int((rect.width() if horizontal else rect.height()) / 6)))
        bg = QColor("#15161A") if t.meter == "led" else QColor("#061515")
        p.setBrush(bg); p.drawRoundedRect(rect, 2, 2)
        inner = rect.adjusted(2, 2, -2, -2)
        lit = round(_frac(level) * n)
        pk = min(n - 1, round(_frac(peak) * n) - 1)
        length = inner.width() if horizontal else inner.height()
        seg = (length - (n - 1) * 2) / n
        for k in range(n):
            if t.meter == "led":
                col = QColor("#FF3B30") if k >= n - 2 else QColor("#FFC23D") if k >= n - 5 else QColor("#3DDC5A")
            else:
                col = t.c("danger") if k >= n - 2 else t.c("vfd")
            on = k < lit or k == pk
            if not on:
                col = QColor(col); col.setAlpha(28)
            if horizontal:
                r = QRectF(inner.left() + k * (seg + 2), inner.top(), seg, inner.height())
            else:
                r = QRectF(inner.left(), inner.bottom() - (k + 1) * seg - k * 2, inner.width(), seg)
            if on and t.meter == "vfd":
                glow = QColor(col); glow.setAlpha(70)
                p.setBrush(glow); p.drawRoundedRect(r.adjusted(-1.5, -1.5, 1.5, 1.5), 2, 2)
            p.setBrush(col); p.drawRoundedRect(r, 1, 1)
    else:
        p.setBrush(QColor(255, 255, 255, 25) if t.material == "glass" else t.c("bg") if t.dark else t.c("panel2"))
        rad = min(rect.width(), rect.height()) / 2 if t.material in ("glass", "soft") else 3
        p.drawRoundedRect(rect, rad, rad)
        f = _frac(level)
        if horizontal:
            g = QLinearGradient(rect.left(), 0, rect.right(), 0)
        else:
            g = QLinearGradient(0, rect.bottom(), 0, rect.top())
        g.setColorAt(0, t.c("ok")); g.setColorAt(0.7, t.c("ok")); g.setColorAt(0.87, t.c("warn")); g.setColorAt(1, t.c("danger"))
        p.setBrush(g)
        if horizontal:
            p.drawRoundedRect(QRectF(rect.left(), rect.top(), rect.width() * f, rect.height()), rad, rad)
        else:
            h = rect.height() * f
            p.drawRoundedRect(QRectF(rect.left(), rect.bottom() - h, rect.width(), h), rad, rad)
        if peak > -60:
            col = t.c("danger") if peak > -3 else t.c("text")
            if horizontal:
                x = rect.left() + rect.width() * _frac(peak)
                p.fillRect(QRectF(x - 1, rect.top(), 2, rect.height()), col)
            else:
                y = rect.bottom() - rect.height() * _frac(peak)
                p.fillRect(QRectF(rect.left(), y - 1, rect.width(), 2), col)
    p.setOpacity(1)


# =========================================================================== fonds
def paint_background(p: QPainter, t: Theme, w: float, h: float) -> None:
    p.fillRect(QRectF(0, 0, w, h), t.c("bg"))
    if t.background == "glow":
        p.setRenderHint(QPainter.Antialiasing)
        for (cx, cy, rad, col, a) in ((0.08, 0.0, 0.55, "#7C3AED", 150), (1.0, 0.35, 0.55, "#06B6D4", 120),
                                      (0.45, 1.05, 0.5, "#F43F5E", 95)):
            g = QRadialGradient(QPointF(w * cx, h * cy), max(w, h) * rad)
            c1 = QColor(col); c1.setAlpha(a); c2 = QColor(col); c2.setAlpha(0)
            g.setColorAt(0, c1); g.setColorAt(1, c2)
            p.fillRect(QRectF(0, 0, w, h), QBrush(g))
    elif t.background == "wood":
        cheek = 22
        for x0 in (0, w - cheek):
            g = QLinearGradient(x0, 0, x0 + cheek, 0)
            g.setColorAt(0, QColor("#5A3A22")); g.setColorAt(0.5, QColor("#7A5233")); g.setColorAt(1, QColor("#4A2F1B"))
            p.fillRect(QRectF(x0, 0, cheek, h), QBrush(g))
        p.setPen(QPen(QColor(255, 255, 255, 6), 1))
        x = cheek
        while x < w - cheek:
            p.drawLine(QPointF(x, 0), QPointF(x, h)); x += 3
