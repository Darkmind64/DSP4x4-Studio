"""Import de filtres REW / Equalizer APO (texte « Filter N: ON PK Fc 63 Hz Gain -5.0 dB Q 4.00 »)."""
from __future__ import annotations

import math
import re
from pathlib import Path

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)

from dsp4x4 import protocol as P

# type texte -> type DSP (Peak, LS, HS, LP, HP, AP1, AP2)
TYPES = {"PK": 0, "PEQ": 0, "MODAL": 0, "LS": 1, "LSC": 1, "LSQ": 1, "LS6": 1, "LS12": 1, "HS": 2, "HSC": 2, "HSQ": 2,
         "HS6": 2, "HS12": 2, "LP": 3, "LPQ": 3, "HP": 4, "HPQ": 4, "AP": 6}

_NUM = r"([-+]?\d+(?:[.,]\d+)?)"
_LINE = re.compile(r"filter\s*\d*\s*:\s*(ON|OFF)\s+([A-Z0-9]+)(.*)", re.IGNORECASE)


def _f(x):
    return float(x.replace(",", "."))


def parse(text: str) -> tuple[list[dict], list[str]]:
    """Renvoie (filtres, avertissements). Chaque filtre : type, freq, gain, q, on."""
    filters, warns = [], []
    preamp = None
    for raw in text.splitlines():
        line = raw.strip()
        m = re.match(r"preamp\s*:\s*" + _NUM, line, re.IGNORECASE)
        if m:
            preamp = _f(m.group(1)); continue
        m = _LINE.search(line)
        if not m:
            continue
        on, typ, rest = m.group(1).upper() == "ON", m.group(2).upper(), m.group(3)
        if typ in ("NONE", "NO"):
            continue
        if typ not in TYPES:
            warns.append(f"Type « {typ} » non pris en charge : ignoré"); continue
        fm = re.search(r"Fc\s*" + _NUM + r"\s*(k?)Hz", rest, re.IGNORECASE)
        if not fm:
            warns.append(f"Fréquence absente : « {line} »"); continue
        freq = _f(fm.group(1)) * (1000 if fm.group(2) else 1)
        gm = re.search(r"Gain\s*" + _NUM, rest, re.IGNORECASE)
        gain = _f(gm.group(1)) if gm else 0.0
        qm = re.search(r"\bQ\s*" + _NUM, rest, re.IGNORECASE)
        bm = re.search(r"BW\s*(?:Oct)?\s*" + _NUM, rest, re.IGNORECASE)
        if qm:
            q = _f(qm.group(1))
        elif bm:
            n = 2 ** _f(bm.group(1))
            q = math.sqrt(n) / (n - 1)
        else:
            q = 0.707
        if abs(gain) > 12:
            warns.append(f"{freq:g} Hz : gain {gain:+.1f} dB limité à ±12 dB")
        filters.append(dict(type=TYPES[typ], freq=freq, gain=max(-12.0, min(12.0, gain)), q=q, on=on))
    if preamp:
        warns.append(f"Preamp {preamp:+.1f} dB non importé (règle le gain de la sortie si besoin)")
    if len(filters) > 7:
        warns.append(f"{len(filters)} filtres : seuls les 7 premiers sont importés")
    return filters[:7], warns


def to_raw(f: dict) -> dict:
    return dict(type=f["type"], freq=P.freq_to_idx(f["freq"]), gain=P.db_to_peq_gain(f["gain"]),
                q=P.q_to_idx(f["q"]), bypass=not f["on"])


class RewDialog(QDialog):
    def __init__(self, win, out=0):
        super().__init__(win)
        self.win, self.ed = win, win.ed
        self.setWindowTitle("Importer des filtres REW / Equalizer APO")
        self.resize(640, 520)
        v = QVBoxLayout(self)
        v.addWidget(QLabel("Colle le texte exporté par REW (« Export filter settings as text ») ou ouvre le fichier."))
        self.txt = QPlainTextEdit(); self.txt.setPlaceholderText("Filter 1: ON PK Fc 63.0 Hz Gain -5.0 dB Q 4.00\n…")
        v.addWidget(self.txt, 1)
        g = QGridLayout(); v.addLayout(g)
        b_open = QPushButton("Ouvrir un fichier…"); g.addWidget(b_open, 0, 0)
        self.out = QComboBox(); self.out.addItems([win.display_name(4 + o) for o in range(4)]); self.out.setCurrentIndex(out)
        g.addWidget(QLabel("Sortie"), 0, 1); g.addWidget(self.out, 0, 2)
        self.clear = QCheckBox("Remettre à plat les bandes non utilisées"); self.clear.setChecked(True)
        g.addWidget(self.clear, 1, 0, 1, 3)
        self.preview = QLabel(); self.preview.setObjectName("muted"); self.preview.setWordWrap(True); v.addWidget(self.preview)
        h = QHBoxLayout(); h.addStretch(); v.addLayout(h)
        self.b_ok = QPushButton("Importer"); self.b_ok.setObjectName("primary"); b_c = QPushButton("Annuler")
        h.addWidget(self.b_ok); h.addWidget(b_c)
        b_open.clicked.connect(self._open)
        self.txt.textChanged.connect(self._update)
        self.b_ok.clicked.connect(self._apply)
        b_c.clicked.connect(self.reject)
        self._update()

    def _open(self):
        fn, _ = QFileDialog.getOpenFileName(self, "Filtres REW", "", "Texte (*.txt *.cfg);;Tous (*.*)")
        if fn:
            self.txt.setPlainText(Path(fn).read_text(errors="ignore"))

    def _update(self):
        flt, warns = parse(self.txt.toPlainText())
        lines = [f"{k + 1}. {P.PEQ_TYPES[f['type']]} {P.fmt_freq(f['freq'])} {f['gain']:+.1f} dB Q {f['q']:.2f}"
                 + ("" if f["on"] else " (désactivé)") for k, f in enumerate(flt)]
        self.preview.setText(("\n".join(lines) or "Aucun filtre reconnu.") + ("\n⚠ " + "\n⚠ ".join(warns) if warns else ""))
        self.b_ok.setEnabled(bool(flt))

    def _apply(self):
        flt, _ = parse(self.txt.toPlainText())
        apply_filters(self.ed, self.out.currentIndex(), flt, self.clear.isChecked())
        self.win.refresh_all()
        self.win.toast("ok", f"{len(flt)} filtre(s) importé(s) sur {self.out.currentText()} (Ctrl+Z pour annuler)")
        self.accept()


def apply_filters(ed, out: int, filters: list[dict], clear_rest=True):
    for k in range(7):
        if k < len(filters):
            ed.peq(out, k, **to_raw(filters[k]))
        elif clear_rest:
            ed.peq(out, k, type=0, gain=120, bypass=False)
