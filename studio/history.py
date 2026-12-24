"""Historique automatique : chaque enregistrement dans le DSP est aussi archivé, daté, sur le PC."""
from __future__ import annotations

import contextlib
import json
import re
import time
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from dsp4x4.model import Program

KEEP = 300


def save(folder: Path, prog: Program, slot: int, display_names: list[str], when: float | None = None) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    t = time.localtime(when or time.time())
    safe = re.sub(r"[^\w .-]", "", prog.name).strip() or "preset"
    f = folder / f"{time.strftime('%Y-%m-%d %H-%M-%S', t)} U{slot:02d} {safe}.json"
    data = json.loads(prog.to_json())
    data["display_names"] = display_names
    data["history"] = {"slot": slot, "date": time.strftime("%Y-%m-%d %H:%M:%S", t)}
    f.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    entries = entries_of(folder)
    for old in entries[KEEP:]:
        with contextlib.suppress(OSError):
            old["path"].unlink()
    return f


def entries_of(folder: Path) -> list[dict]:
    """Entrées les plus récentes d'abord : date, emplacement, nom, chemin."""
    out = []
    for f in folder.glob("*.json") if folder.exists() else []:
        m = re.match(r"(\d{4}-\d\d-\d\d) (\d\d)-(\d\d)-(\d\d) U(\d\d) (.*)", f.stem)
        if m:
            out.append(dict(date=f"{m[1]} {m[2]}:{m[3]}:{m[4]}", slot=int(m[5]), name=m[6], path=f))
    return sorted(out, key=lambda e: e["date"], reverse=True)


class HistoryDialog(QDialog):
    def __init__(self, win, folder: Path, lib_dir: Path):
        super().__init__(win)
        self.win, self.folder, self.lib_dir = win, folder, lib_dir
        self.setWindowTitle("Historique des enregistrements")
        self.resize(640, 480)
        v = QVBoxLayout(self)
        v.addWidget(QLabel("Chaque « Enregistrer dans le DSP » est archivé ici avec sa date "
                           f"({KEEP} derniers conservés)."))
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Date", "Emplacement", "Nom"])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.verticalHeader().hide()
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        v.addWidget(self.table, 1)
        h = QHBoxLayout(); v.addLayout(h)
        b_load = QPushButton("Charger dans le DSP"); b_load.setObjectName("primary")
        b_cmp = QPushButton("Comparer avec l'actuel"); b_dir = QPushButton("Ouvrir le dossier"); b_c = QPushButton("Fermer")
        for b in (b_load, b_cmp, b_dir):
            h.addWidget(b)
        h.addStretch(); h.addWidget(b_c)
        b_load.clicked.connect(self._load); b_cmp.clicked.connect(self._cmp)
        b_dir.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.folder))))
        b_c.clicked.connect(self.close)
        self.table.doubleClicked.connect(lambda _: self._cmp())
        self.entries = entries_of(folder)
        self.table.setRowCount(len(self.entries))
        for r, e in enumerate(self.entries):
            for c, val in enumerate((e["date"], f"U{e['slot']:02d}", e["name"])):
                it = QTableWidgetItem(val); it.setData(Qt.UserRole, str(e["path"])); self.table.setItem(r, c, it)
        self.table.resizeColumnsToContents()
        if self.entries:
            self.table.selectRow(0)

    def _sel(self) -> Path | None:
        r = self.table.currentRow()
        return self.entries[r]["path"] if 0 <= r < len(self.entries) else None

    def _load(self):
        f = self._sel()
        if not f:
            return
        e = self.entries[self.table.currentRow()]
        p = Program.from_json(f.read_text(encoding="utf-8"))
        self.win.ctl.apply_program(p)
        self.win.refresh_all()
        d, hm = e["date"].split(" ")
        self.win.toast("ok", f"Réglage du {d[8:10]}/{d[5:7]}/{d[:4]} à {hm[:5]} chargé (Ctrl+Z pour annuler, "
                             "« Enregistrer dans le DSP » pour le garder)")

    def _cmp(self):
        f = self._sel()
        if f:
            from .diff import DiffDialog
            DiffDialog(self.win, self.lib_dir, extra=[(f"Historique · {f.stem}", f)], select_b=True).exec()
