"""Comparaison lisible de deux programmes (presets)."""
from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QComboBox, QDialog, QFileDialog, QGridLayout, QHBoxLayout, QLabel, QMessageBox,
                               QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout)

from dsp4x4 import protocol as P
from dsp4x4.model import Program


def _xo(typ, freq):
    return "off" if typ == 0 else f"{P.XO_TYPES[typ]} {P.fmt_freq(P.idx_to_freq(freq))}"


def _band(b):
    s = f"{P.PEQ_TYPES[b.type]} {P.fmt_freq(P.idx_to_freq(b.freq))}"
    if b.type in (0, 1, 2):
        s += f" {P.peq_gain_to_db(b.gain):+.1f} dB"
    s += f" Q {P.idx_to_q(b.q):.2f}"
    return s + (" (bypass)" if b.bypass else "")


def _flat(b):
    return b.type == 0 and b.gain == 120


def _srcs(mask):
    return "+".join(P.IN_NAMES[i] for i in range(4) if mask >> i & 1) or "aucune"


def _yn(v):
    return "oui" if v else "non"


def describe(p: Program, names=None) -> dict[tuple[str, str], str]:
    """Programme -> {(section, paramètre): valeur lisible}."""
    names = names or (P.IN_NAMES + P.OUT_NAMES)
    d: dict[tuple[str, str], str] = {("Général", "Nom du programme"): p.name}
    for i, c in enumerate(p.inputs):
        s = names[i]
        d[(s, "Nom")] = c.name
        d[(s, "Gain")] = f"{P.gain_to_db(c.gain):+.1f} dB"
        d[(s, "Mute")] = _yn(c.mute)
        d[(s, "Phase inversée")] = _yn(c.phase)
        d[(s, "Gate seuil")] = f"{P.thr_to_db(c.gate.threshold):.1f} dB"
        d[(s, "Gate temps")] = f"A {c.gate.attack + 1} / M {c.gate.hold + 1} / R {c.gate.release + 1} ms"
    for o, c in enumerate(p.outputs):
        s = names[4 + o]
        d[(s, "Nom")] = c.name
        d[(s, "Sources")] = _srcs(c.matrix)
        d[(s, "Passe-haut")] = _xo(c.hpf_type, c.hpf_freq)
        d[(s, "Passe-bas")] = _xo(c.lpf_type, c.lpf_freq)
        d[(s, "EQ bypass")] = _yn(c.eq_bypass)
        for k, b in enumerate(c.peq):
            d[(s, f"Bande {k + 1}")] = "plate" if _flat(b) and not b.bypass else _band(b)
        cp = c.comp
        d[(s, "Compresseur")] = (f"seuil {P.thr_to_db(cp.threshold):+.1f} dB, ratio {P.fmt_ratio(cp.ratio)}, knee {cp.knee} dB, "
                                 f"A {cp.attack + 1} / R {cp.release + 1} ms")
        d[(s, "Gain")] = f"{P.gain_to_db(c.gain):+.1f} dB"
        d[(s, "Mute")] = _yn(c.mute)
        d[(s, "Phase inversée")] = _yn(c.phase)
        d[(s, "Délai")] = f"{P.samples_to_ms(c.delay):.2f} ms ({P.ms_to_meters(P.samples_to_ms(c.delay)):.2f} m)"
    return d


def diff_programs(a: Program, b: Program, names=None) -> list[tuple[str, str, str, str]]:
    da, db = describe(a, names), describe(b, names)
    return [(k[0], k[1], da[k], db[k]) for k in da if da[k] != db[k]]


# =========================================================================== dialogue
class DiffDialog(QDialog):
    def __init__(self, win, lib_dir: Path, extra: list[tuple[str, Path]] | None = None, select_b=False):
        super().__init__(win)
        self.win, self.ctl, self.lib_dir = win, win.ctl, lib_dir
        self.extra = extra or []
        self.setWindowTitle("Comparer deux réglages")
        self.resize(900, 620)
        self.cache: dict[str, Program] = {}
        v = QVBoxLayout(self)
        g = QGridLayout(); v.addLayout(g)
        self.a, self.b = QComboBox(), QComboBox()
        for c in (self.a, self.b):
            self._fill(c)
        self.b.setCurrentIndex(min(1, self.b.count() - 1))
        if select_b and self.extra:
            self.b.setCurrentIndex(self.b.findText(self.extra[0][0]))
            self.compare()
        g.addWidget(QLabel("Réglage A"), 0, 0); g.addWidget(self.a, 0, 1)
        g.addWidget(QLabel("Réglage B"), 1, 0); g.addWidget(self.b, 1, 1)
        b_go = QPushButton("Comparer"); b_go.setObjectName("primary"); g.addWidget(b_go, 0, 2, 2, 1)
        g.setColumnStretch(1, 1)
        self.note = QLabel("Lire un preset du DSP le charge un instant : le son change pendant ~1 s, puis le réglage "
                           "actuel est remis en place.")
        self.note.setObjectName("muted"); self.note.setWordWrap(True); v.addWidget(self.note)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Voie", "Paramètre", "A", "B"])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        v.addWidget(self.table, 1)
        self.summary = QLabel(); v.addWidget(self.summary)
        h = QHBoxLayout(); h.addStretch(); v.addLayout(h)
        self.b_apply = QPushButton("Charger B dans le DSP"); h.addWidget(self.b_apply)
        b_c = QPushButton("Fermer"); h.addWidget(b_c)
        b_go.clicked.connect(self.compare)
        b_c.clicked.connect(self.close)
        self.b_apply.clicked.connect(self._apply_b)
        self.b_apply.setEnabled(False)

    def _fill(self, c: QComboBox):
        c.addItem("Réglage actuel", ("cur",))
        for slot in ("A", "B"):
            if self.ctl._ab.get(slot) is not None and self.ctl.ab_slot != slot:
                c.addItem(f"Mémoire de comparaison {slot}", ("ab", slot))
        for s in range(1, P.PRESET_SLOTS + 1):
            n = self.win.names[s] if s < len(self.win.names) else ""
            c.addItem(f"DSP · U{s:02d} {n}".rstrip(), ("dsp", s))
        for lbl, f in self.extra:
            c.addItem(lbl, ("file", str(f)))
        for f in sorted(self.lib_dir.glob("*.json")):
            c.addItem(f"PC · {f.stem}", ("file", str(f)))
        c.addItem("Fichier… (.json, .prs, sauvegarde complète)", ("pick",))

    def _load(self, src):
        """Programme pour une source ; None si une lecture DSP est nécessaire (asynchrone)."""
        kind = src[0]
        if kind == "cur":
            return self.ctl.prog
        if kind == "ab":
            return self.ctl._ab[src[1]]
        key = repr(src)
        if key in self.cache:
            return self.cache[key]
        if kind == "file":
            return self._read_file(Path(src[1]))
        if kind == "pick":
            fn, _ = QFileDialog.getOpenFileName(self, "Réglage à comparer", str(self.lib_dir),
                                                "Réglages (*.json *.prs);;Tous (*.*)")
            if not fn:
                raise ValueError("aucun fichier choisi")
            p = self._read_file(Path(fn))
            self.cache[key] = p
            return p
        return None

    def _read_file(self, f: Path) -> Program:
        if f.suffix.lower() == ".prs":
            return Program.from_prs(f.read_bytes())
        data = json.loads(f.read_text(encoding="utf-8"))
        if data.get("format", "").startswith("dsp4x4studio-backup"):
            return Program.from_dump(bytes.fromhex(data["current"]))
        return Program.from_json(json.dumps(data))

    def compare(self):
        srcs = [self.a.currentData(), self.b.currentData()]
        need = [s[1] for s in srcs if s[0] == "dsp" and repr(s) not in self.cache]
        if need:
            if QMessageBox.question(self, "Lecture du DSP", "Le DSP va charger brièvement le(s) preset(s) à lire, "
                                    "puis le réglage actuel sera remis en place. Continuer ?") != QMessageBox.Yes:
                return
            self.setEnabled(False)
            self.ctl.job(lambda d: d.peek_stored(need), self._got)
            return
        self._show(srcs)

    def _got(self, res):
        self.setEnabled(True)
        if isinstance(res, Exception) or not isinstance(res, dict):
            QMessageBox.warning(self, "Lecture du DSP", f"Échec : {res}"); return
        self.ctl.refresh_names()
        for s, p in res.items():
            self.cache[repr(("dsp", s))] = p
        self._show([self.a.currentData(), self.b.currentData()])

    def _show(self, srcs):
        try:
            pa, pb = (self._load(s) for s in srcs)
        except Exception as e:      # noqa: BLE001
            self.summary.setText(f"Impossible de lire : {e}"); return
        self.pb = pb
        names = [self.win.display_name(ch) for ch in range(8)]
        rows = diff_programs(pa, pb, names)
        self.table.setRowCount(len(rows))
        prev = None
        for r, (sec, par, va, vb) in enumerate(rows):
            for c, val in enumerate((sec if sec != prev else "", par, va, vb)):
                it = QTableWidgetItem(val)
                if c == 3:
                    it.setForeground(QColor(self.win.theme.accent))
                self.table.setItem(r, c, it)
            prev = sec
        self.table.resizeColumnsToContents()
        self.summary.setText("Réglages identiques." if not rows else f"{len(rows)} différence(s).")
        self.b_apply.setEnabled(srcs[1][0] != "cur" and bool(rows))

    def _apply_b(self):
        self.ctl.apply_program(self.pb.clone())
        self.win.refresh_all()
        self.win.toast("ok", "Réglage B chargé (Ctrl+Z pour annuler)")
