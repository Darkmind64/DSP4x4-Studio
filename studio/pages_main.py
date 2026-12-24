"""Pages principales : Console, Sorties, Entrées, Routage."""
from __future__ import annotations

import copy

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from dsp4x4 import protocol as P
from dsp4x4.model import PeqBand

from .banners import TouchBanner, make_banner
from .edit import PAIR_NAMES, Editor
from .eqgraph import EqGraph
from .theme import BAND_COLORS
from .widgets import (
    ChannelStrip,
    CompCurve,
    ElidedLabel,
    Knob,
    Meter,
    Themed,
    card,
    label,
)

CH_NAMES = P.IN_NAMES + P.OUT_NAMES


def gain_fmt(v):
    return f"{P.gain_to_db(v):+.1f} dB"


def parse_db(fn):
    return lambda s: fn(float(s.lower().replace("db", "").replace(",", ".").strip()))


def freq_parse(s):
    s = s.lower().replace("hz", "").replace(",", ".").strip()
    mul = 1000 if s.endswith("k") else 1
    return P.freq_to_idx(float(s.rstrip("k")) * mul)


def ms_parse(s):
    return round(float(s.lower().replace("ms", "").replace(",", ".").strip()) + 0) - 1


FMT_FREQ = lambda v: P.fmt_freq(P.idx_to_freq(v))
FMT_Q = lambda v: f"{P.idx_to_q(v):.2f}"
FMT_PEQ = lambda v: f"{P.peq_gain_to_db(v):+.1f} dB"
FMT_MS = lambda v: f"{v + 1} ms"
FMT_THR = lambda v: f"{P.thr_to_db(v):+.1f} dB"


class Page(QWidget):
    def __init__(self, ed: Editor, win):
        super().__init__()
        self.ed, self.win = ed, win
        self.ctl = ed.ctl

    def refresh(self):
        pass


# =================================================================== Band panel
class BandPanel(QFrame):
    """Réglages de la bande sélectionnée (ou du HPF/LPF) de la sortie courante."""

    def __init__(self, page):
        super().__init__()
        self.setObjectName("card")
        self.page = page
        self.out = 0
        self.key = 0
        lay = QVBoxLayout(self); lay.setContentsMargins(16, 14, 16, 14); lay.setSpacing(10)
        top = QHBoxLayout()
        self.title = label("Bande 1", "title"); top.addWidget(self.title); top.addStretch()
        self.byp = QPushButton("Bypass"); self.byp.setCheckable(True); self.byp.setObjectName("small")
        top.addWidget(self.byp)
        lay.addLayout(top)
        row = QHBoxLayout()
        self.kf = Knob("Fréquence", 0, P.FREQ_MAX, 31, FMT_FREQ, parse=freq_parse)
        self.kg = Knob("Gain", 0, P.PEQ_GAIN_MAX, 120, FMT_PEQ, default=120, parse=parse_db(P.db_to_peq_gain))
        self.kq = Knob("Q", 0, P.Q_MAX, 25, FMT_Q, default=25, parse=lambda s: P.q_to_idx(float(s.replace(",", "."))))
        for k in (self.kf, self.kg, self.kq):
            row.addWidget(k)
        lay.addLayout(row)
        ar = QHBoxLayout()
        self.b_listen = QPushButton("Écouter cette bande"); self.b_listen.setCheckable(True); self.b_listen.setObjectName("small")
        self.b_listen.setToolTip("Accentue fortement la bande (+10 dB, Q 4) et baisse la sortie de 10 dB :\n"
                                 "tourne la fréquence pour trouver une résonance, puis « Couper ici ».")
        self.b_cut = QPushButton("Couper ici (−6 dB)"); self.b_cut.setObjectName("small"); self.b_cut.setEnabled(False)
        ar.addWidget(self.b_listen); ar.addWidget(self.b_cut)
        lay.addLayout(ar)
        self.aud = None             # (sortie, bande, fréquence) pendant l'écoute
        self.b_listen.toggled.connect(self._listen)
        self.b_cut.clicked.connect(self._cut_here)
        g = QGridLayout(); g.setHorizontalSpacing(8)
        g.addWidget(label("Type", "muted"), 0, 0)
        self.typ = QComboBox(); g.addWidget(self.typ, 0, 1)
        lay.addLayout(g)
        self.list = QGridLayout(); self.list.setHorizontalSpacing(6); self.list.setVerticalSpacing(2)
        self.rows = []
        for k in range(7):
            b = QPushButton(); b.setObjectName("small"); b.setCheckable(True)
            b.setMinimumHeight(Themed.theme.px(22))
            b.setStyleSheet(f"QPushButton{{text-align:left; padding:2px 8px; font-family:'{Themed.theme.mono}','JetBrains Mono','Consolas'; font-weight:500;"
                            f"{'font-size:16px;' if Themed.theme.mono == 'VT323' else ''}}}"
                            f" QPushButton:checked{{border:1px solid {BAND_COLORS[k]}; background:transparent; color:{BAND_COLORS[k]}}}")
            b.clicked.connect(lambda _, k=k: self.page.pick_band(k))
            self.list.addWidget(b, k, 0); self.rows.append(b)
        lay.addLayout(self.list)
        if Themed.theme.scale > 1:          # tactile : les bandes se choisissent directement sur la courbe
            for b in self.rows:
                b.hide()
        self.hint = label("Glisser un point sur la courbe · molette = Q · double-clic = 0 dB · clic droit = bypass", "muted")
        self.hint.setWordWrap(True)
        self.hint.setVisible(Themed.theme.banner == "none")     # place comptée quand un bandeau occupe le haut
        lay.addStretch()
        lay.addWidget(self.hint)
        self.kf.valueChanged.connect(lambda v: self._set(freq=v))
        self.kg.valueChanged.connect(lambda v: self._set(gain=v))
        self.kq.valueChanged.connect(lambda v: self._set(q=v))
        self.typ.activated.connect(lambda i: self._set(type=i))
        self.byp.toggled.connect(self._bypass)
        self._busy = False

    def show_key(self, out, key):
        if self.aud and (out, key) != self.aud[:2]:
            self.stop_listen()
        self.out, self.key = out, key
        self.b_listen.setEnabled(isinstance(key, int))
        o = self.page.ctl.prog.outputs[out]
        self._busy = True
        for k, (b, band) in enumerate(zip(self.rows, o.peq, strict=True)):
            g = f"{P.peq_gain_to_db(band.gain):+5.1f}dB" if band.type in (0, 1, 2) else "       "
            short = ["PK", "LS", "HS", "LP", "HP", "AP1", "AP2"][band.type]
            b.setText(f"{k + 1} {short:<3} {P.fmt_freq(P.idx_to_freq(band.freq)):>9} {g} Q{P.idx_to_q(band.q):.2f}"
                      + (" off" if band.bypass else ""))
            b.setChecked(k == key)
        self.typ.clear()
        if isinstance(key, int):
            b = o.peq[key]
            self.title.setText(f"Bande {key + 1} · {P.PEQ_TYPES[b.type]}")
            self.title.setStyleSheet(f"color:{BAND_COLORS[key]}")
            self.typ.addItems(P.PEQ_TYPES); self.typ.setCurrentIndex(b.type)
            self.kf.setValue(b.freq); self.kg.setValue(b.gain); self.kq.setValue(b.q)
            self.kg.setEnabled(b.type in (0, 1, 2)); self.kq.setEnabled(True)
            self.byp.setChecked(b.bypass)
        else:
            hp = key == "hpf"
            self.title.setText("Passe-haut (HPF)" if hp else "Passe-bas (LPF)")
            self.title.setStyleSheet("")
            self.typ.addItems(P.XO_TYPES)
            t = o.hpf_type if hp else o.lpf_type
            self.typ.setCurrentIndex(t)
            self.kf.setValue(o.hpf_freq if hp else o.lpf_freq)
            self.kg.setEnabled(False); self.kq.setEnabled(False)
            self.byp.setChecked(t == 0)
        self._busy = False
        self.update()

    def set_compact(self, on: bool):
        """Fenêtre basse : la liste des 7 bandes et l'aide sont masquées (les bandes restent sur la courbe)."""
        tactile = Themed.theme.scale > 1
        for b in self.rows:
            b.setVisible(not on and not tactile)
        self.hint.setVisible(not on and Themed.theme.banner == "none")

    # ------------------------------------------------------ écoute d'une bande
    def _listen(self, on):
        if self._busy:
            return
        if not on:
            self.stop_listen(); return
        if not isinstance(self.key, int):
            self.b_listen.setChecked(False); return
        o = self.page.ctl.prog.outputs[self.out]
        if o.eq_bypass:
            self.page.win.toast("warn", "L'EQ de cette sortie est bypassé : l'accentuation ne s'entendra pas")
        outs = self._audition_outs()
        self.aud = (self.out, self.key, o.peq[self.key].freq, outs)
        self._write_aud()
        for oi in outs:
            g = self.page.ctl.prog.outputs[oi].gain
            low = P.db_to_gain(max(-59.5, P.gain_to_db(g) - 10))
            self.page.ctl.write(("gain", 4 + oi), "set_gain", 4 + oi, low)
        self.kg.setEnabled(False); self.kq.setEnabled(False); self.b_cut.setEnabled(True)
        n = " (les deux voies de la paire)" if len(outs) > 1 else ""
        self.page.win.toast("info", f"Écoute{n} : bande accentuée de 10 dB, sortie baissée de 10 dB")

    def _audition_outs(self):
        """Paire G/D si c'en est vraiment une (liaison active, ou sorties voisines au même crossover),
        sinon la sortie seule — on n'apparie pas un grave et un aigu (3 voies) ni un sub et un satellite."""
        out, pair = self.out, self.out ^ 1
        outs = self.page.ctl.prog.outputs
        if self.page.ed.linked(out + 4):
            return sorted({out, pair})
        a, b = outs[out], outs[pair]
        same_xover = (a.hpf_freq, a.hpf_type, a.lpf_freq, a.lpf_type) == (b.hpf_freq, b.hpf_type, b.lpf_freq, b.lpf_type)
        return sorted({out, pair}) if same_xover else [out]

    def _write_aud(self):
        _out, band, freq, outs = self.aud
        for oi in outs:
            self.page.ctl.write(("peq", oi, band), "set_peq", oi, band,
                                PeqBand(gain=P.db_to_peq_gain(10), freq=freq, q=P.q_to_idx(4.0), type=0, bypass=False))

    def stop_listen(self):
        if not self.aud:
            return
        out, band, _, outs = self.aud
        self.aud = None
        for oi in outs:
            o = self.page.ctl.prog.outputs[oi]
            self.page.ctl.write(("peq", oi, band), "set_peq", oi, band, copy.copy(o.peq[band]))
            self.page.ctl.write(("gain", 4 + oi), "set_gain", 4 + oi, o.gain)
        self._busy = True
        self.b_listen.setChecked(False)
        self._busy = False
        self.b_cut.setEnabled(False)
        o = self.page.ctl.prog.outputs[self.out]
        if out == self.out and band == self.key:
            self.kf.setValue(o.peq[band].freq)
            self.kg.setEnabled(o.peq[band].type in (0, 1, 2)); self.kq.setEnabled(True)

    def _cut_here(self):
        if not self.aud:
            return
        out, band, freq, _ = self.aud
        self.stop_listen()
        self.page.ed.peq(out, band, type=0, freq=freq, gain=P.db_to_peq_gain(-6), q=P.q_to_idx(4.0), bypass=False)
        self.page.after_edit(band)
        self.show_key(out, band)

    def _set(self, **kw):
        if self._busy:
            return
        if self.aud and "freq" in kw:               # pendant l'écoute, la fréquence balaie sans toucher au réglage
            self.aud = (self.aud[0], self.aud[1], kw["freq"], self.aud[3])
            self._write_aud()
            return
        ed = self.page.ed
        if isinstance(self.key, int):
            ed.peq(self.out, self.key, **kw)
        else:
            fn = ed.hpf if self.key == "hpf" else ed.lpf
            if "freq" in kw:
                fn(self.out, freq=kw["freq"])
            if "type" in kw:
                fn(self.out, typ=kw["type"])
        self.page.after_edit(self.key)

    def _bypass(self, on):
        if self._busy:
            return
        if isinstance(self.key, int):
            self._set(bypass=on)
            return
        o = self.page.ctl.prog.outputs[self.out]
        cur = o.hpf_type if self.key == "hpf" else o.lpf_type
        mem = self.page.win.settings
        k = f"xo_last/{self.out}/{self.key}"
        if on and cur:
            mem.setValue(k, cur)                     # on retient la pente pour la réactivation
        self._set(type=0 if on else int(mem.value(k, 10)))


# =================================================================== Console
class ConsolePage(Page):
    def __init__(self, ed, win):
        super().__init__(ed, win)
        self.sel_out = 0
        self.sel_ch = 4
        v = QVBoxLayout(self); v.setContentsMargins(14, 12, 14, 12); v.setSpacing(12)
        self.banner = make_banner(Themed.theme.banner)
        if self.banner:
            v.addWidget(self.banner)
            if isinstance(self.banner, TouchBanner):
                self.banner.nudge.connect(lambda d: self.win.master.nudge(int(d)))
                self.banner.setDb.connect(lambda db: self.win.master.set_db(db))
                self.banner.muteToggled.connect(lambda: self.win.master.toggle_mute())
        top = QHBoxLayout(); top.setSpacing(14)
        gcard = card(); gl = QVBoxLayout(gcard); gl.setContentsMargins(14, 12, 14, 10)
        head = QHBoxLayout()
        self.gtitle = label("Out1 · Égaliseur & crossover", "title"); head.addWidget(self.gtitle)
        self.gsub = ElidedLabel(); self.gsub.setObjectName("muted"); head.addWidget(self.gsub, 1)
        self.b_phase = QPushButton("Phase"); self.b_phase.setCheckable(True); self.b_phase.setObjectName("small")
        self.b_all = QPushButton("Toutes les sorties"); self.b_all.setCheckable(True); self.b_all.setObjectName("small")
        self.b_sum = QPushButton("Somme"); self.b_sum.setCheckable(True); self.b_sum.setObjectName("small")
        self.b_eqbyp = QPushButton("EQ bypass"); self.b_eqbyp.setCheckable(True); self.b_eqbyp.setObjectName("small")
        self.b_meas = QPushButton("Mesure"); self.b_meas.setCheckable(True); self.b_meas.setObjectName("small")
        self.b_meas.setToolTip("Superpose la dernière mesure enregistrée de cette sortie (page Mesure)")
        self._results = {}
        for b in (self.b_eqbyp, self.b_meas, self.b_phase, self.b_all, self.b_sum):
            head.addWidget(b)
        gl.addLayout(head)
        self.graph = EqGraph(); self.graph.setMinimumHeight(160); gl.addWidget(self.graph, 1)
        top.addWidget(gcard, 1)
        self.band = BandPanel(self); self.band.setFixedWidth(Themed.theme.px(300))
        top.addWidget(self.band)
        v.addLayout(top, 11)
        scard = card(); sl = QHBoxLayout(scard); sl.setContentsMargins(14, 12, 14, 12); sl.setSpacing(10)
        self.strips = []
        for ch in range(8):
            s = ChannelStrip(ch, CH_NAMES[ch], gain_fmt)
            s.fader.valueChanged.connect(lambda val, c=ch: self.ed.gain(c, val))
            s.mute.toggled.connect(lambda on, c=ch: self._mute(c, on))
            s.phase.toggled.connect(lambda on, c=ch: self._phase(c, on))
            if s.solo:
                s.solo.toggled.connect(lambda on, c=ch: self._solo(c, on))
            s.clicked.connect(self.select)
            self.strips.append(s)
            sl.addWidget(s)
            if ch == 3:
                sep = QFrame(); sep.setFixedWidth(1); sep.setStyleSheet("background:#33ffffff"); sl.addWidget(sep)
        v.addWidget(scard, 9)
        self.graph.bandSelected.connect(lambda k: self.band.show_key(self.sel_out, k))
        self.graph.bandEdited.connect(self._graph_edit)
        self.b_phase.toggled.connect(lambda on: (setattr(self.graph, "phase_mode", on), self.graph.update()))
        self.b_all.toggled.connect(lambda on: (setattr(self.graph, "show_others", on), self.graph.update()))
        self.b_sum.toggled.connect(lambda on: (setattr(self.graph, "show_sum", on), self.graph.update()))
        self.b_eqbyp.toggled.connect(lambda on: self._busy or (self.ed.eq_bypass(self.sel_out, on), self.graph.update()))
        self.b_meas.toggled.connect(self._toggle_meas)
        self._busy = False
        self.ctl.meters.connect(self._meters)
        self.ctl.programChanged.connect(lambda _p: self.band.stop_listen())

    def _toggle_meas(self, on):
        from .measure import load_results
        self._results = load_results() if on else {}
        if on and self.sel_out not in self._results:
            self.win.toast("info", "Aucune mesure enregistrée pour cette sortie (fais-en une dans Mesure)")
        self.refresh()

    def _graph_edit(self, key):
        o = self.ctl.prog.outputs[self.sel_out]
        if isinstance(key, int):
            b = o.peq[key]
            self.ed.peq(self.sel_out, key, gain=b.gain, freq=b.freq, q=b.q, bypass=b.bypass)
        elif key == "hpf":
            self.ed.hpf(self.sel_out, freq=o.hpf_freq)
        else:
            self.ed.lpf(self.sel_out, freq=o.lpf_freq)
        self.band.show_key(self.sel_out, key)
        self._subtitle()

    def pick_band(self, k):
        self.graph.selected = k
        self.graph.update()
        self.band.show_key(self.sel_out, k)

    def after_edit(self, key):
        self.graph.update()
        self.band.show_key(self.sel_out, key)
        self._subtitle()

    def _mute(self, ch, on):
        if not self._busy:
            self.ed.mute(ch, on); self.refresh_strips()

    def _phase(self, ch, on):
        if not self._busy:
            self.ed.phase(ch, on); self.graph.update()

    def _solo(self, ch, on):
        if self._busy:
            return
        self.ctl.set_solo(ch - 4 if on else None)
        self.refresh_strips()

    def select(self, ch):
        self.sel_ch = ch
        if ch >= 4:
            self.sel_out = ch - 4
        else:
            self.win.go("inputs", ch)
            return
        self.refresh()

    def _meters(self, levels):
        lim = getattr(levels, "limit", 0)
        in_clip = getattr(levels, "in_clip", False)
        for s, lv in zip(self.strips, levels, strict=False):
            s.meter.set_level(lv)
            clip = lv >= -0.1 or (s.ch < 4 and in_clip and lv > -3)
            s.set_flags(s.ch >= 4 and bool(lim >> (s.ch - 4) & 1), clip)
        if self.banner:
            self.banner.set_levels(levels)

    def leave(self):
        self.band.stop_listen()

    def banner_info(self, **kw):
        if self.banner and hasattr(self.banner, "set_info"):
            self.banner.set_info(**kw)

    def _subtitle(self):
        o = self.ctl.prog.outputs[self.sel_out]
        hp = "off" if o.hpf_type == 0 else f"{P.XO_TYPES[o.hpf_type]} {P.fmt_freq(P.idx_to_freq(o.hpf_freq))}"
        lp = "off" if o.lpf_type == 0 else f"{P.XO_TYPES[o.lpf_type]} {P.fmt_freq(P.idx_to_freq(o.lpf_freq))}"
        src = "+".join(P.IN_NAMES[i] for i in range(4) if o.matrix >> i & 1) or "aucune source"
        self.gsub.setText(f"Source {src} · HPF {hp} · LPF {lp} · Délai {P.samples_to_ms(o.delay):.2f} ms")

    def refresh_strips(self):
        prog = self.ctl.prog
        self._busy = True
        for s in self.strips:
            c = prog.inputs[s.ch] if s.ch < 4 else prog.outputs[s.ch - 4]
            s.name.setText(self.win.display_name(s.ch))
            s.fader.setValue(c.gain); s.gain.setText(gain_fmt(c.gain))
            s.mute.setChecked(c.mute); s.phase.setChecked(c.phase)
            s.meter.muted = c.mute
            if s.solo:
                s.solo.setChecked(self.ctl.solo == s.ch - 4)
            badges = []
            if s.ch < 4:
                badges.append("GATE" if c.gate.threshold > 0 else "")
            else:
                if c.comp.ratio:
                    badges.append("LIM" if c.comp.ratio == 15 else "COMP")
                if c.hpf_type or c.lpf_type:
                    badges.append("XO")
                if c.delay:
                    badges.append("DLY")
            if self.ed.linked(s.ch):
                badges.append("LINK")
            s.badges.setText(" · ".join(b for b in badges if b) or " ")
            s.set_selected(s.ch == self.sel_ch)
        self._busy = False

    def refresh(self):
        prog = self.ctl.prog
        o = prog.outputs[self.sel_out]
        self.graph.out = o
        self.graph.others = prog.outputs
        if self.b_meas.isChecked() and self.sel_out in getattr(self, "_results", {}):
            from .measure import result_overlays
            self.graph.overlays = result_overlays(self._results[self.sel_out], Themed.theme)
        else:
            self.graph.overlays = []
        self.gtitle.setText(f"{self.win.display_name(4 + self.sel_out)} · Égaliseur & crossover")
        self._busy = True
        self.b_eqbyp.setChecked(o.eq_bypass)
        self._busy = False
        self.graph.update()
        key = self.graph.selected
        self.band.show_key(self.sel_out, key)
        self._subtitle()
        self.refresh_strips()


# =================================================================== Sorties
class OutputsPage(Page):
    """Détail d'une sortie : crossover, dynamique/limiteur, délai, gain, routage."""

    def __init__(self, ed, win):
        super().__init__(ed, win)
        self.out = 0
        v = QVBoxLayout(self); v.setContentsMargins(14, 12, 14, 12); v.setSpacing(12)
        bar = QHBoxLayout()
        self.sel = QButtonGroup(self)
        for k in range(4):
            b = QPushButton(P.OUT_NAMES[k]); b.setCheckable(True); self.sel.addButton(b, k); bar.addWidget(b)
        self.sel.button(0).setChecked(True)
        self.sel.idClicked.connect(self.set_out)
        bar.addSpacing(16)
        self.name = QLineEdit(); self.name.setMaxLength(8); self.name.setFixedWidth(150); self.name.setPlaceholderText("Nom")
        bar.addWidget(label("Nom", "muted")); bar.addWidget(self.name)
        self.link = QCheckBox("Lier en stéréo"); bar.addWidget(self.link)
        bar.addStretch()
        b_rew = QPushButton("Importer filtres REW…"); bar.addWidget(b_rew)
        b_rew.clicked.connect(self._rew)
        v.addLayout(bar)
        grid = QGridLayout(); grid.setSpacing(10)
        # crossover
        xo = card(); xl = QVBoxLayout(xo); xl.setContentsMargins(16, 14, 16, 14)
        xl.addWidget(label("Crossover", "title"))
        xr = QHBoxLayout()
        self.k_hpf = Knob("HPF", 0, P.FREQ_MAX, 0, FMT_FREQ, parse=freq_parse)
        self.c_hpf = QComboBox(); self.c_hpf.addItems(P.XO_TYPES)
        self.k_lpf = Knob("LPF", 0, P.FREQ_MAX, 300, FMT_FREQ, parse=freq_parse)
        self.c_lpf = QComboBox(); self.c_lpf.addItems(P.XO_TYPES)
        for k, c in ((self.k_hpf, self.c_hpf), (self.k_lpf, self.c_lpf)):
            col = QVBoxLayout(); col.addWidget(k, 0, Qt.AlignHCenter); col.addWidget(c); xr.addLayout(col)
        xl.addLayout(xr)
        xl.addWidget(label("BW = Butterworth · BL = Bessel · LK = Linkwitz-Riley (somme plate entre voies)", "muted"))
        grid.addWidget(xo, 0, 0)
        # dynamique
        dy = card(); dl = QVBoxLayout(dy); dl.setContentsMargins(16, 14, 16, 14)
        dh = QHBoxLayout(); dh.addWidget(label("Compresseur / limiteur", "title")); dh.addStretch()
        self.lim_badge = label("", "chip"); self.lim_badge.setFixedHeight(Themed.theme.px(26)); dh.addWidget(self.lim_badge)
        dl.addLayout(dh)
        dr = QHBoxLayout()
        self.k_thr = Knob("Seuil", 0, P.THR_COMP_MAX, 220, FMT_THR, default=220, parse=parse_db(lambda d: P.db_to_thr(d, True)))
        self.k_ratio = Knob("Ratio", 0, 15, 0, P.fmt_ratio, default=0)
        self.k_knee = Knob("Knee", 0, P.KNEE_MAX, 0, lambda v: f"{v} dB", default=0)
        self.k_att = Knob("Attaque", 0, P.ATTACK_MAX, 49, FMT_MS, default=49, parse=ms_parse)
        self.k_rel = Knob("Relâchement", 0, P.RELEASE_MAX, 499, FMT_MS, default=499, parse=ms_parse)
        kg = QGridLayout()
        for i, k in enumerate((self.k_thr, self.k_ratio, self.k_knee, self.k_att, self.k_rel)):
            kg.addWidget(k, i // 3, i % 3)
        dr.addLayout(kg)
        self.curve = CompCurve(); dr.addWidget(self.curve, 1)
        dl.addLayout(dr)
        grid.addWidget(dy, 0, 1)
        # délai
        de = card(); el = QVBoxLayout(de); el.setContentsMargins(16, 14, 16, 14)
        el.addWidget(label("Délai", "title"))
        er = QHBoxLayout()
        self.k_delay = Knob("Délai", 0, P.DELAY_MAX, 0, self._fmt_delay, default=0,
                            parse=lambda s: P.ms_to_samples(float(s.lower().replace("ms", "").replace(",", "."))))
        er.addWidget(self.k_delay)
        form = QGridLayout()
        self.ms = QDoubleSpinBox(); self.ms.setRange(0, 680); self.ms.setDecimals(3); self.ms.setSuffix(" ms")
        self.m = QDoubleSpinBox(); self.m.setRange(0, 233); self.m.setDecimals(3); self.m.setSuffix(" m")
        form.addWidget(label("Temps", "muted"), 0, 0); form.addWidget(self.ms, 0, 1)
        form.addWidget(label("Distance", "muted"), 1, 0); form.addWidget(self.m, 1, 1)
        self.unit = QComboBox(); self.unit.addItems(["ms", "mètres", "pieds"])
        self.unit.setToolTip("Unité d'affichage du délai, aussi enregistrée dans le DSP")
        form.addWidget(label("Unité", "muted"), 2, 0); form.addWidget(self.unit, 2, 1)
        form.addWidget(label("1 échantillon = 20,8 µs ≈ 7 mm", "muted"), 3, 0, 1, 2)
        er.addLayout(form)
        el.addLayout(er)
        grid.addWidget(de, 1, 0)
        # routage + gain
        ro = card(); rl = QVBoxLayout(ro); rl.setContentsMargins(16, 14, 16, 14)
        rl.addWidget(label("Sources et niveau", "title"))
        rr = QHBoxLayout()
        self.src = []
        for i in range(4):
            b = QPushButton(P.IN_NAMES[i]); b.setCheckable(True); self.src.append(b); rr.addWidget(b)
            b.toggled.connect(self._matrix)
        rl.addLayout(rr)
        gr = QHBoxLayout()
        self.k_gain = Knob("Gain", 0, P.GAIN_MAX, 280, gain_fmt, default=280, parse=parse_db(P.db_to_gain))
        gr.addWidget(self.k_gain)
        self.ph = QPushButton("Phase inversée"); self.ph.setCheckable(True)
        self.mu = QPushButton("Mute"); self.mu.setCheckable(True); self.mu.setObjectName("mute")
        cl = QVBoxLayout(); cl.addWidget(self.ph); cl.addWidget(self.mu); gr.addLayout(cl); gr.addStretch()
        rl.addLayout(gr)
        grid.addWidget(ro, 1, 1)
        v.addLayout(grid)
        gc = card(); gl = QVBoxLayout(gc); gl.setContentsMargins(14, 10, 14, 8)
        gh = QHBoxLayout(); gh.addWidget(label("Réponse de la sortie", "title")); gh.addStretch()
        gh.addWidget(label("Les points se déplacent aussi ici · l'EQ détaillé est dans la Console", "muted"))
        gl.addLayout(gh)
        self.graph = EqGraph(); self.graph.setMinimumHeight(100); gl.addWidget(self.graph, 1)
        v.addWidget(gc, 1)
        self.graph.bandEdited.connect(self._graph_edit)
        self._busy = False
        self.k_hpf.valueChanged.connect(lambda x: self._do(lambda: self.ed.hpf(self.out, freq=x)))
        self.k_lpf.valueChanged.connect(lambda x: self._do(lambda: self.ed.lpf(self.out, freq=x)))
        self.c_hpf.activated.connect(lambda i: self._do(lambda: self.ed.hpf(self.out, typ=i)))
        self.c_lpf.activated.connect(lambda i: self._do(lambda: self.ed.lpf(self.out, typ=i)))
        for k, f in ((self.k_thr, "threshold"), (self.k_ratio, "ratio"), (self.k_knee, "knee"), (self.k_att, "attack"), (self.k_rel, "release")):
            k.valueChanged.connect(lambda x, f=f: self._do(lambda: self.ed.comp(self.out, **{f: x})))
        self.k_delay.valueChanged.connect(lambda x: self._do(lambda: self.ed.delay(self.out, x)))
        self.ms.valueChanged.connect(lambda x: self._do(lambda: self.ed.delay(self.out, P.ms_to_samples(x))))
        self.m.valueChanged.connect(lambda x: self._do(lambda: self.ed.delay(self.out, P.ms_to_samples(x / self._dfac() / 343.42 * 1000))))
        self.unit.activated.connect(lambda i: (self.ed.delay_unit(i), self.refresh()))
        self.k_gain.valueChanged.connect(lambda x: self._do(lambda: self.ed.gain(4 + self.out, x)))
        self.ph.toggled.connect(lambda on: self._do(lambda: self.ed.phase(4 + self.out, on)))
        self.mu.toggled.connect(lambda on: self._do(lambda: self.ed.mute(4 + self.out, on)))
        self.name.editingFinished.connect(lambda: self.win.set_display_name(4 + self.out, self.name.text()))
        self.link.toggled.connect(lambda on: self._busy or (self.ed.set_link(4 + self.out, on), self.win.refresh_all()))

    def _do(self, fn):
        if not self._busy:
            fn()
            self.refresh()

    def _matrix(self):
        if self._busy:
            return
        mask = sum(1 << i for i, b in enumerate(self.src) if b.isChecked())
        self.ed.matrix(self.out, mask)

    def _graph_edit(self, key):
        o = self.ctl.prog.outputs[self.out]
        if isinstance(key, int):
            b = o.peq[key]
            self.ed.peq(self.out, key, gain=b.gain, freq=b.freq, q=b.q, bypass=b.bypass)
        elif key == "hpf":
            self.ed.hpf(self.out, freq=o.hpf_freq)
        else:
            self.ed.lpf(self.out, freq=o.lpf_freq)
        self.refresh()

    def _dfac(self):
        return 3.28084 if self.ctl.prog.delay_unit == 2 else 1.0

    def _fmt_delay(self, v):
        ms = P.samples_to_ms(v)
        u = self.ctl.prog.delay_unit
        if u == 1:
            return f"{ms / 1000 * 343.42:.2f} m"
        if u == 2:
            return f"{ms / 1000 * 343.42 * 3.28084:.2f} ft"
        return f"{ms:.2f} ms"

    def _rew(self):
        from .rew import RewDialog
        RewDialog(self.win, self.sel.checkedId()).exec()

    def set_out(self, k):
        self.out = k
        self.refresh()

    def refresh(self):
        o = self.ctl.prog.outputs[self.out]
        self._busy = True
        self.sel.button(self.out).setChecked(True)
        for k in range(4):
            self.sel.button(k).setText(self.win.display_name(4 + k))
        self.name.setText(self.win.display_name(4 + self.out))
        self.link.setText(f"Lier en stéréo ({PAIR_NAMES[2 + self.out // 2]})")
        self.link.setChecked(self.ed.linked(4 + self.out))
        self.k_hpf.setValue(o.hpf_freq); self.c_hpf.setCurrentIndex(o.hpf_type)
        self.k_lpf.setValue(o.lpf_freq); self.c_lpf.setCurrentIndex(o.lpf_type)
        c = o.comp
        self.k_thr.setValue(c.threshold); self.k_ratio.setValue(c.ratio); self.k_knee.setValue(c.knee)
        self.k_att.setValue(c.attack); self.k_rel.setValue(c.release)
        self.lim_badge.setText("LIMITEUR" if c.ratio == 15 else ("ACTIF" if c.ratio and c.threshold < 220 else "inactif"))
        self.curve.set(P.thr_to_db(c.threshold), P.RATIOS[c.ratio], c.knee)
        self.graph.out = o; self.graph.others = self.ctl.prog.outputs; self.graph.update()
        self.k_delay.setValue(o.delay)
        ms = P.samples_to_ms(o.delay)
        u = self.ctl.prog.delay_unit
        self.unit.setCurrentIndex(u)
        self.m.setSuffix(" ft" if u == 2 else " m"); self.m.setRange(0, 233 * self._dfac())
        self.ms.setValue(ms); self.m.setValue(ms / 1000 * 343.42 * self._dfac())
        self.k_delay.update()
        for i, b in enumerate(self.src):
            b.setChecked(bool(o.matrix >> i & 1)); b.setText(self.win.display_name(i))
        self.k_gain.setValue(o.gain); self.ph.setChecked(o.phase); self.mu.setChecked(o.mute)
        self._busy = False


# =================================================================== Entrées
class InputsPage(Page):
    def __init__(self, ed, win):
        super().__init__(ed, win)
        v = QVBoxLayout(self); v.setContentsMargins(14, 12, 14, 12); v.setSpacing(12)
        v.addWidget(label("Entrées · noise gate et niveau", "h1"))
        row = QHBoxLayout(); row.setSpacing(14)
        self.cols = []
        for ch in range(4):
            c = card(); l = QVBoxLayout(c); l.setContentsMargins(14, 12, 14, 12)
            hdr = QHBoxLayout()
            name = QLineEdit(); name.setMaxLength(10); hdr.addWidget(name)
            l.addLayout(hdr)
            link = QCheckBox(f"Lier ({PAIR_NAMES[ch // 2]})") if ch % 2 == 0 else None
            if link:
                l.addWidget(link)
            g = QGridLayout()
            kt = Knob("Seuil gate", 0, P.THR_GATE_MAX, 0, lambda v: "off" if v == 0 else FMT_THR(v), default=0, parse=parse_db(P.db_to_thr))
            ka = Knob("Attaque", 0, P.ATTACK_MAX, 49, FMT_MS, default=49, parse=ms_parse)
            kh = Knob("Maintien", P.HOLD_MIN, P.HOLD_MAX, 99, FMT_MS, default=99, parse=ms_parse)
            kr = Knob("Relâchement", 0, P.RELEASE_MAX, 499, FMT_MS, default=499, parse=ms_parse)
            for i, k in enumerate((kt, ka, kh, kr)):
                g.addWidget(k, i // 2, i % 2)
            l.addLayout(g)
            kg = Knob("Gain", 0, P.GAIN_MAX, 280, gain_fmt, default=280, parse=parse_db(P.db_to_gain), size=76)
            gm = QHBoxLayout(); gm.addStretch(); gm.addWidget(kg)
            mt = Meter(10); mt.setFixedHeight(110); gm.addWidget(mt); gm.addStretch()
            l.addLayout(gm)
            br = QHBoxLayout()
            mu = QPushButton("Mute"); mu.setCheckable(True); mu.setObjectName("mute")
            ph = QPushButton("Phase Ø"); ph.setCheckable(True)
            br.addWidget(mu); br.addWidget(ph); l.addLayout(br)
            l.addStretch()
            row.addWidget(c)
            w = dict(name=name, link=link, kt=kt, ka=ka, kh=kh, kr=kr, kg=kg, mu=mu, ph=ph, mt=mt)
            self.cols.append(w)
            kt.valueChanged.connect(lambda x, c=ch: self._do(lambda: self.ed.gate(c, threshold=x)))
            ka.valueChanged.connect(lambda x, c=ch: self._do(lambda: self.ed.gate(c, attack=x)))
            kh.valueChanged.connect(lambda x, c=ch: self._do(lambda: self.ed.gate(c, hold=x)))
            kr.valueChanged.connect(lambda x, c=ch: self._do(lambda: self.ed.gate(c, release=x)))
            kg.valueChanged.connect(lambda x, c=ch: self._do(lambda: self.ed.gain(c, x)))
            mu.toggled.connect(lambda on, c=ch: self._do(lambda: self.ed.mute(c, on)))
            ph.toggled.connect(lambda on, c=ch: self._do(lambda: self.ed.phase(c, on)))
            name.editingFinished.connect(lambda c=ch, n=name: self.win.set_display_name(c, n.text()))
            if link:
                link.toggled.connect(lambda on, c=ch: self._busy or (self.ed.set_link(c, on), self.win.refresh_all()))
        v.addLayout(row)
        v.addWidget(label("Le noise gate coupe le bruit de fond quand le signal passe sous le seuil (off = désactivé). "
                          "Les vumètres montrent le niveau d'entrée.", "muted"))
        v.addStretch()
        self._busy = False
        self.ctl.meters.connect(lambda lv: [w["mt"].set_level(lv[i]) for i, w in enumerate(self.cols)])

    def focus(self, ch):
        self.cols[ch]["kg"].setFocus()

    def _do(self, fn):
        if not self._busy:
            fn(); self.refresh()

    def refresh(self):
        self._busy = True
        for ch, w in enumerate(self.cols):
            c = self.ctl.prog.inputs[ch]
            w["name"].setText(self.win.display_name(ch))
            if w["link"]:
                w["link"].setChecked(self.ed.linked(ch))
            w["kt"].setValue(c.gate.threshold); w["ka"].setValue(c.gate.attack)
            w["kh"].setValue(c.gate.hold); w["kr"].setValue(c.gate.release)
            w["kg"].setValue(c.gain); w["mu"].setChecked(c.mute); w["ph"].setChecked(c.phase); w["mt"].muted = c.mute
        self._busy = False


# =================================================================== Routage
class RoutingPage(Page):
    def __init__(self, ed, win):
        super().__init__(ed, win)
        v = QVBoxLayout(self); v.setContentsMargins(14, 12, 14, 12); v.setSpacing(12)
        v.addWidget(label("Routage, liaisons stéréo et copie", "h1"))
        row = QHBoxLayout(); row.setSpacing(14)
        mc = card(); ml = QVBoxLayout(mc); ml.setContentsMargins(16, 14, 16, 14)
        ml.addWidget(label("Matrice entrées → sorties", "title"))
        ml.addWidget(label("Chaque sortie peut mélanger plusieurs entrées.", "muted"))
        g = QGridLayout(); g.setSpacing(8)
        self.hdr_in, self.hdr_out, self.cells = [], [], {}
        for i in range(4):
            l = label(P.IN_NAMES[i], "muted"); l.setAlignment(Qt.AlignCenter); g.addWidget(l, 0, i + 1); self.hdr_in.append(l)
        for o in range(4):
            l = label(P.OUT_NAMES[o], "title"); g.addWidget(l, o + 1, 0); self.hdr_out.append(l)
            for i in range(4):
                b = QPushButton(""); b.setCheckable(True); b.setFixedSize(64, 44)
                b.toggled.connect(lambda on, o=o: self._matrix(o))
                g.addWidget(b, o + 1, i + 1); self.cells[o, i] = b
        ml.addLayout(g); ml.addStretch()
        row.addWidget(mc)
        lc = card(); ll = QVBoxLayout(lc); ll.setContentsMargins(16, 14, 16, 14)
        ll.addWidget(label("Paires stéréo liées", "title"))
        ll.addWidget(label("Un réglage fait sur un canal est reproduit sur son voisin\n(gain, mute, gate, EQ, crossover, compresseur). Le délai et la phase restent indépendants.", "muted"))
        self.links = []
        for k, ch in enumerate((0, 2, 4, 6)):
            cb = QCheckBox(PAIR_NAMES[k]); cb.toggled.connect(lambda on, c=ch: self._busy or (self.ed.set_link(c, on), self.win.refresh_all()))
            ll.addWidget(cb); self.links.append(cb)
        ll.addSpacing(16)
        ll.addWidget(label("Copier les réglages d'un canal", "title"))
        cr = QHBoxLayout()
        self.c_src = QComboBox(); self.c_dst = QComboBox()
        for c in (self.c_src, self.c_dst):
            c.addItems(CH_NAMES)
        self.c_src.setCurrentIndex(4); self.c_dst.setCurrentIndex(5)
        bc = QPushButton("Copier"); bc.setObjectName("primary")
        bc.clicked.connect(self._copy)
        cr.addWidget(self.c_src); cr.addWidget(label("→")); cr.addWidget(self.c_dst); cr.addWidget(bc)
        ll.addLayout(cr)
        ll.addWidget(label("Entrée → entrée ou sortie → sortie. Le routage de la sortie cible est conservé.", "muted"))
        ll.addSpacing(12)
        ll.addWidget(label("Copier une enceinte stéréo entière", "title"))
        ll.addWidget(label("Duplique les deux voies d'un côté vers l'autre (Out1→Out3 et Out2→Out4),\npour un système multivoie. Le routage des sorties cibles est conservé.", "muted"))
        sp = QHBoxLayout()
        b_gd = QPushButton("Gauche → Droite"); b_dg = QPushButton("Droite → Gauche")
        b_gd.clicked.connect(lambda: self._copy_speaker(0)); b_dg.clicked.connect(lambda: self._copy_speaker(1))
        sp.addWidget(b_gd); sp.addWidget(b_dg); ll.addLayout(sp)
        ll.addStretch()
        row.addWidget(lc, 1)
        v.addLayout(row)
        v.addStretch()
        self._busy = False

    def _copy(self):
        s, d = self.c_src.currentIndex(), self.c_dst.currentIndex()
        if s == d or (s < 4) != (d < 4):
            self.win.toast("warn", "Choisis deux entrées ou deux sorties différentes")
            return
        self.ed.copy_channel(s, d)
        self.win.toast("ok", f"{CH_NAMES[s]} copié vers {CH_NAMES[d]}")

    def _copy_speaker(self, side):
        """side 0 : Out1,Out2 (G) → Out3,Out4 (D) ; side 1 : l'inverse. Routage des cibles conservé."""
        pairs = [(4, 6), (5, 7)] if side == 0 else [(6, 4), (7, 5)]
        for src, dst in pairs:
            self.ed.copy_channel(src, dst)
        self.win.refresh_all()
        self.win.toast("ok", "Enceinte copiée " + ("Gauche → Droite" if side == 0 else "Droite → Gauche"))

    def _matrix(self, o):
        if self._busy:
            return
        mask = sum(1 << i for i in range(4) if self.cells[o, i].isChecked())
        self.ed.matrix(o, mask)
        self.refresh()

    def refresh(self):
        self._busy = True
        for i, l in enumerate(self.hdr_in):
            l.setText(self.win.display_name(i))
        for o, l in enumerate(self.hdr_out):
            l.setText(self.win.display_name(4 + o))
            m = self.ctl.prog.outputs[o].matrix
            for i in range(4):
                b = self.cells[o, i]; on = bool(m >> i & 1)
                b.setChecked(on); b.setText("●" if on else "")
        for cb, ch in zip(self.links, (0, 2, 4, 6), strict=True):
            cb.setChecked(self.ed.linked(ch))
        self._busy = False
