"""Vérificateur de configuration : repère les erreurs probables avant de livrer une installation.

Purement logiciel (aucune écriture DSP). `check_config` est testable hors ligne.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QListWidget, QListWidgetItem, QVBoxLayout

from dsp4x4 import protocol as P

LEVELS = {"err": ("✕", "danger"), "warn": ("⚠", "warn"), "info": ("•", "muted")}  # (icône, attribut couleur du thème)


def _band_active(b) -> bool:
    return (not b.bypass) and b.type in (0, 1, 2) and b.gain != 120


def check_config(prog, names: list[str]) -> list[tuple[str, str]]:
    """Renvoie une liste (niveau, message). niveau ∈ {err, warn, info}. `names` = 8 noms affichés."""
    issues: list[tuple[str, str]] = []
    add = lambda lvl, msg: issues.append((lvl, msg))
    outs = prog.outputs

    used = 0
    for o in outs:
        used |= o.matrix
    for i in range(4):
        if not (used >> i & 1):
            add("info", f"{names[i]} n'alimente aucune sortie.")

    for k, o in enumerate(outs):
        name = names[4 + k]
        routed = o.matrix != 0
        if routed and o.mute:
            add("warn", f"{name} est routée mais coupée (muette) : aucun son ne sortira.")
        if not routed and not o.mute:
            add("info", f"{name} n'est routée sur aucune entrée (silencieuse).")
        if o.eq_bypass and any(_band_active(b) for b in o.peq):
            add("warn", f"{name} : EQ bypassé alors que des bandes sont réglées (l'égalisation est sans effet).")
        if o.comp.ratio != 0 and P.thr_to_db(o.comp.threshold) >= 0:
            add("info", f"{name} : seuil du compresseur/limiteur au-dessus de 0 dB — il n'agira jamais.")
        ms = o.delay / 48.0
        if ms > 20:
            add("info", f"{name} : délai important ({ms:.0f} ms).")
        g = P.gain_to_db(o.gain)
        if routed and not o.mute and g < -40:
            add("info", f"{name} : niveau de sortie très bas ({g:.0f} dB).")
        if routed and o.hpf_type == 0 and o.lpf_type == 0:
            add("info", f"{name} : aucun filtre de coupure (pleine bande).")

    for k in (0, 2):
        a, b = outs[k], outs[k + 1]
        same = (a.hpf_freq, a.hpf_type, a.lpf_freq, a.lpf_type) == (b.hpf_freq, b.hpf_type, b.lpf_freq, b.lpf_type)
        if same and a.phase != b.phase:
            add("warn", f"Phase inversée sur une seule voie de la paire {names[4 + k]} / {names[5 + k]}.")

    return issues


class ConfigCheckDialog(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.setWindowTitle("Vérification de la configuration")
        self.resize(560, 420)
        th = win.theme
        v = QVBoxLayout(self)
        names = [win.display_name(ch) for ch in range(8)]
        issues = check_config(win.ctl.prog, names)
        n_err = sum(1 for lv, _ in issues if lv == "err")
        n_warn = sum(1 for lv, _ in issues if lv == "warn")
        if not issues:
            head = "✓  Aucun problème détecté."
        else:
            head = f"{n_err} erreur(s), {n_warn} avertissement(s), {len(issues) - n_err - n_warn} info(s)."
        lbl = QLabel(head); lbl.setStyleSheet("font-weight:600; padding:4px")
        v.addWidget(lbl)
        lst = QListWidget(); lst.setWordWrap(True); lst.setAlternatingRowColors(True)
        for lvl, msg in sorted(issues, key=lambda x: ["err", "warn", "info"].index(x[0])):
            icon, attr = LEVELS[lvl]
            it = QListWidgetItem(f"{icon}  {msg}")
            try:
                it.setForeground(QColor(getattr(th, attr)))
            except Exception:  # noqa: BLE001
                pass
            lst.addItem(it)
        v.addWidget(lst, 1)
        note = QLabel("Les « infos » ne sont pas des erreurs : à confirmer selon l'installation voulue.")
        note.setObjectName("muted"); note.setWordWrap(True); v.addWidget(note)
        bb = QDialogButtonBox(QDialogButtonBox.Close); bb.rejected.connect(self.reject); bb.accepted.connect(self.accept)
        v.addWidget(bb)
