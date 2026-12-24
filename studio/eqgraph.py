"""Courbe de réponse interactive d'une sortie (amplitude/phase), points de bande déplaçables, analyseur RTA."""
from __future__ import annotations

import math

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from dsp4x4 import protocol as P
from dsp4x4 import response as R
from dsp4x4.model import Output

from .theme import BAND_COLORS, CHANNEL_COLORS
from .widgets import Themed

F_LO, F_HI = 20.0, 20000.0
GRID_F = [20, 50, 100, 200, 500, 1000, 2000, 5000, 10000, 20000]
LABEL_F = {20: "20", 50: "50", 100: "100", 200: "200", 500: "500", 1000: "1k", 2000: "2k", 5000: "5k", 10000: "10k", 20000: "20k"}


class EqGraph(QWidget):
    bandSelected = Signal(object)          # int (0..6) ou "hpf"/"lpf"
    bandEdited = Signal(object)             # idem, après modification du modèle

    def __init__(self, parent=None):
        super().__init__(parent)
        self.out: Output | None = None
        self.others: list[Output] = []
        self.show_others = False
        self.show_sum = False
        self.phase_mode = False
        self.selected: object = 0
        self.rta: np.ndarray | None = None          # dB par bande, sur rta_freqs
        self.rta_freqs: np.ndarray | None = None
        self.target: np.ndarray | None = None       # courbe cible (dB) sur R.FREQS
        self.db_range = 18
        self.show_nodes = True
        self.show_main = True
        self.overlays: list[tuple] = []             # (dB sur R.FREQS, couleur, épaisseur, pointillé, légende)
        self._drag = None
        self.setMouseTracking(True)
        self.setMinimumHeight(220)

    # ------------------------------------------------------------ géométrie
    def plot(self) -> QRectF:
        return QRectF(54, 14, self.width() - 66, self.height() - 38)

    def fx(self, f: float) -> float:
        r = self.plot()
        return r.left() + r.width() * math.log(f / F_LO) / math.log(F_HI / F_LO)

    def xf(self, x: float) -> float:
        r = self.plot()
        return F_LO * (F_HI / F_LO) ** ((x - r.left()) / r.width())

    def gy(self, db: float) -> float:
        r = self.plot()
        rng = 180 if self.phase_mode else self.db_range
        return r.center().y() - db / rng * r.height() / 2

    def yg(self, y: float) -> float:
        r = self.plot()
        return (r.center().y() - y) / (r.height() / 2) * self.db_range

    # --------------------------------------------------------------- nodes
    def nodes(self):
        if not self.out or not self.show_nodes:
            return []
        res = []
        o = self.out
        res.append(("hpf", P.idx_to_freq(o.hpf_freq), 0.0, o.hpf_type == 0))
        for k, b in enumerate(o.peq):
            g = P.peq_gain_to_db(b.gain) if b.type in (0, 1, 2) else 0.0
            res.append((k, P.idx_to_freq(b.freq), g, b.bypass or o.eq_bypass))
        res.append(("lpf", P.idx_to_freq(o.lpf_freq), 0.0, o.lpf_type == 0))
        return res

    def _hit(self, pos) -> object:
        best, dist = None, 14.0
        for key, f, g, _ in self.nodes():
            d = math.hypot(self.fx(f) - pos.x(), self.gy(0 if self.phase_mode else g) - pos.y())
            if d < dist:
                best, dist = key, d
        return best

    # ---------------------------------------------------------------- souris
    def mousePressEvent(self, e):
        key = self._hit(e.position())
        if key is None:
            return
        self.selected = key
        self.bandSelected.emit(key)
        if e.button() == Qt.RightButton and isinstance(key, int):
            b = self.out.peq[key]
            b.bypass = not b.bypass
            self.bandEdited.emit(key)
        else:
            self._drag = key
        self.update()

    def mouseMoveEvent(self, e):
        if self._drag is None:
            self.setCursor(Qt.PointingHandCursor if self._hit(e.position()) is not None else Qt.ArrowCursor)
            return
        key, o = self._drag, self.out
        idx = P.freq_to_idx(self.xf(e.position().x()))
        if key == "hpf":
            o.hpf_freq = idx
        elif key == "lpf":
            o.lpf_freq = idx
        else:
            b = o.peq[key]
            b.freq = idx
            if b.type in (0, 1, 2) and not self.phase_mode:
                b.gain = P.db_to_peq_gain(round(self.yg(e.position().y()) * 2) / 2)
        self.bandEdited.emit(key)
        self.update()

    def mouseReleaseEvent(self, e):
        self._drag = None

    def mouseDoubleClickEvent(self, e):
        key = self._hit(e.position())
        if isinstance(key, int):
            self.out.peq[key].gain = 120
            self.bandEdited.emit(key)
            self.update()

    def wheelEvent(self, e):
        key = self._hit(e.position())
        if key is None:
            key = self.selected
        if isinstance(key, int) and self.out:
            b = self.out.peq[key]
            b.q = max(0, min(P.Q_MAX, b.q + (1 if e.angleDelta().y() > 0 else -1)))
            self.selected = key
            self.bandSelected.emit(key)
            self.bandEdited.emit(key)
            self.update()

    # ---------------------------------------------------------------- dessin
    def _curve(self, vals: np.ndarray) -> QPainterPath:
        path = QPainterPath()
        r = self.plot()
        for i, (f, v) in enumerate(zip(R.FREQS, vals, strict=False)):
            y = max(r.top() - 40, min(r.bottom() + 40, self.gy(float(v))))
            pt = QPointF(self.fx(f), y)
            path.moveTo(pt) if i == 0 else path.lineTo(pt)
        return path

    def paintEvent(self, _):
        t = Themed.theme
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = self.plot()
        p.setClipRect(self.rect())
        # grille
        p.setPen(QPen(t.c("border"), 1))
        for f in GRID_F:
            p.drawLine(QPointF(self.fx(f), r.top()), QPointF(self.fx(f), r.bottom()))
        steps = [-180, -90, 0, 90, 180] if self.phase_mode else list(range(-self.db_range, self.db_range + 1, 6))
        for v in steps:
            p.drawLine(QPointF(r.left(), self.gy(v)), QPointF(r.right(), self.gy(v)))
        f = QFont("JetBrains Mono"); f.setPointSizeF(8); p.setFont(f)
        p.setPen(t.c("muted"))
        for fq in GRID_F:
            p.drawText(QRectF(self.fx(fq) - 20, r.bottom() + 4, 40, 14), Qt.AlignCenter, LABEL_F[fq])
        for v in steps:
            p.drawText(QRectF(0, self.gy(v) - 7, 48, 14), Qt.AlignRight | Qt.AlignVCenter, f"{v:+d}" if v else ("0°" if self.phase_mode else "0 dB"))
        if not self.out:
            return
        p.setClipRect(r.adjusted(-2, -2, 2, 2))
        # RTA
        if self.rta is not None and self.rta_freqs is not None and not self.phase_mode:
            path = QPainterPath()
            w = r.width() / max(1, len(self.rta_freqs))
            for fq, v in zip(self.rta_freqs, self.rta, strict=False):
                y = self.gy(float(v)); x = self.fx(float(fq))
                path.addRect(QRectF(x - w * 0.42, y, w * 0.84, r.bottom() - y))
            p.setPen(Qt.NoPen); p.setBrush(t.c("accent", 40)); p.drawPath(path)
        if self.target is not None and not self.phase_mode:
            p.setPen(QPen(t.c("warn"), 1.5, Qt.DashLine)); p.setBrush(Qt.NoBrush)
            p.drawPath(self._curve(self.target))
        # courbes superposées (mesure avant / après correction…) + légende
        if not self.phase_mode:
            lx = r.left() + 10
            for vals, col, wdt, dashed, _lab in self.overlays:
                p.setPen(QPen(QColor(col), wdt, Qt.DashLine if dashed else Qt.SolidLine)); p.setBrush(Qt.NoBrush)
                p.drawPath(self._curve(vals))
            fl = QFont(); fl.setPointSizeF(8); p.setFont(fl)
            for _vals, col, _wdt, dashed, lab in self.overlays:
                if lab:
                    p.setPen(QPen(QColor(col), 2.5, Qt.DashLine if dashed else Qt.SolidLine))
                    p.drawLine(QPointF(lx, r.top() + 12), QPointF(lx + 18, r.top() + 12))
                    p.setPen(t.c("text"))
                    tw = p.fontMetrics().horizontalAdvance(lab)
                    p.drawText(QRectF(lx + 22, r.top() + 4, tw + 4, 16), Qt.AlignLeft | Qt.AlignVCenter, lab)
                    lx += 34 + tw
        if not self.show_main:
            return
        # autres sorties / somme
        if self.show_others:
            for k, o in enumerate(self.others):
                if o is self.out:
                    continue
                h = R.output_response(o)
                col = QColor(CHANNEL_COLORS[4 + k]); col.setAlpha(110)
                p.setPen(QPen(col, 1.4)); p.setBrush(Qt.NoBrush)
                p.drawPath(self._curve(R.phase_deg(h) if self.phase_mode else R.mag_db(h)))
        live = [o for o in self.others if not o.mute]
        if self.show_sum and live:
            h = sum(R.output_response(o) for o in live)
            p.setPen(QPen(t.c("text"), 1.6, Qt.DotLine)); p.setBrush(Qt.NoBrush)
            p.drawPath(self._curve(R.phase_deg(h) if self.phase_mode else R.mag_db(h)))
        # bande sélectionnée (remplissage)
        if isinstance(self.selected, int) and not self.phase_mode:
            b = self.out.peq[self.selected]
            hb = R.mag_db(R.band_response(b))
            path = self._curve(hb)
            path.lineTo(QPointF(r.right(), self.gy(0))); path.lineTo(QPointF(r.left(), self.gy(0)))
            col = QColor(BAND_COLORS[self.selected]); col.setAlpha(45)
            p.setPen(Qt.NoPen); p.setBrush(col); p.drawPath(path)
        # courbe principale
        h = R.output_response(self.out, include_gain=False)
        vals = R.phase_deg(h) if self.phase_mode else R.mag_db(h)
        path = self._curve(vals)
        fill = QPainterPath(path)
        fill.lineTo(QPointF(r.right(), self.gy(0))); fill.lineTo(QPointF(r.left(), self.gy(0)))
        p.setPen(Qt.NoPen); p.setBrush(t.c("accent", 22)); p.drawPath(fill)
        p.setPen(QPen(t.c("accent"), 2.4)); p.setBrush(Qt.NoBrush); p.drawPath(path)
        # points
        p.setClipping(False)
        fnt = QFont(); fnt.setPointSizeF(8); fnt.setBold(True); p.setFont(fnt)
        for key, fq, g, off in self.nodes():
            x, y = self.fx(fq), self.gy(0 if self.phase_mode else g)
            if isinstance(key, int):
                col = QColor(BAND_COLORS[key]); lab = str(key + 1)
            else:
                col = t.c("text"); lab = "HP" if key == "hpf" else "LP"
            if off:
                col.setAlpha(90)
            sel = key == self.selected
            p.setPen(QPen(col, 3 if sel else 2)); p.setBrush(t.c("bg"))
            p.drawEllipse(QPointF(x, y), 9 if sel else 7, 9 if sel else 7)
            p.setPen(col)
            p.drawText(QRectF(x - 15, y - 26, 30, 14), Qt.AlignCenter, lab)
