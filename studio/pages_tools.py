"""Pages Presets, Assistants (crossover, alignement, limiteur)."""
from __future__ import annotations

import json
import math
import os
import time
from pathlib import Path

from PySide6.QtCore import QStandardPaths, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
)

from dsp4x4 import Program
from dsp4x4 import protocol as P

from .eqgraph import EqGraph
from .pages_main import Page
from .widgets import card, label

DOCS = Path(QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation) or os.path.expanduser("~/Documents")) / "DSP4x4 Studio"


def slot_name(slot: int) -> str:
    return "F00" if slot == 0 else f"U{slot:02d}"


# =================================================================== Presets
class PresetsPage(Page):
    def __init__(self, ed, win):
        super().__init__(ed, win)
        self.lib_dir = DOCS / "Presets"
        self.bak_dir = DOCS / "Sauvegardes"
        for d in (self.lib_dir, self.bak_dir):
            d.mkdir(parents=True, exist_ok=True)
        self.names = [""] * 31
        v = QVBoxLayout(self); v.setContentsMargins(14, 12, 14, 12); v.setSpacing(12)
        hd = QHBoxLayout(); hd.addWidget(label("Presets et sauvegardes", "h1")); hd.addStretch()
        b_diff = QPushButton("Comparer deux réglages…"); b_pdf = QPushButton("Fiche d'installation PDF…")
        b_hist = QPushButton("Historique…")
        b_check = QPushButton("Vérifier la config")
        b_check.clicked.connect(lambda: __import__("studio.check", fromlist=["x"]).ConfigCheckDialog(self.win).exec())
        hd.addWidget(b_check); hd.addWidget(b_hist); hd.addWidget(b_diff); hd.addWidget(b_pdf)
        b_hist.clicked.connect(lambda: __import__("studio.history", fromlist=["x"]).HistoryDialog(
            self.win, self.win.history_dir(), self.lib_dir).exec())
        b_diff.clicked.connect(self._diff); b_pdf.clicked.connect(self._pdf)
        v.addLayout(hd)
        row = QHBoxLayout(); row.setSpacing(14)
        # --- mémoire du DSP
        dc = card(); dl = QVBoxLayout(dc); dl.setContentsMargins(16, 14, 16, 14)
        dl.addWidget(label("Mémoire du DSP", "title"))
        dl.addWidget(label("F00 = preset d'usine · U01 à U30 = presets utilisateur", "muted"))
        self.dev_list = QListWidget(); self.dev_list.setAlternatingRowColors(True)
        dl.addWidget(self.dev_list, 1)
        br = QHBoxLayout()
        b_recall = QPushButton("Rappeler"); b_recall.setObjectName("primary")
        b_store = QPushButton("Enregistrer ici…")
        b_ref = QPushButton("Actualiser")
        for b in (b_recall, b_store, b_ref):
            br.addWidget(b)
        dl.addLayout(br)
        row.addWidget(dc, 1)
        # --- bibliothèque PC
        pc = card(); pl = QVBoxLayout(pc); pl.setContentsMargins(16, 14, 16, 14)
        pl.addWidget(label("Bibliothèque sur ce PC", "title"))
        self.lib_path = label(str(self.lib_dir), "muted"); pl.addWidget(self.lib_path)
        self.lib = QListWidget(); self.lib.setAlternatingRowColors(True)
        pl.addWidget(self.lib, 1)
        g = QGridLayout()
        b_load = QPushButton("Charger dans le DSP"); b_load.setObjectName("primary")
        b_save = QPushButton("Enregistrer l'actuel…")
        b_imp = QPushButton("Importer .prs"); b_imp.setToolTip("Importer un fichier .prs de l'éditeur d'origine")
        b_exp = QPushButton("Exporter .prs")
        b_open = QPushButton("Ouvrir le dossier")
        for i, b in enumerate((b_load, b_save, b_imp, b_exp, b_open)):
            g.addWidget(b, i // 2, i % 2)
        pl.addLayout(g)
        row.addWidget(pc, 1)
        # --- sauvegardes
        sc = card(); sl = QVBoxLayout(sc); sl.setContentsMargins(16, 14, 16, 14)
        sl.addWidget(label("Sauvegardes complètes", "title"))
        sl.addWidget(label("Configuration courante + les 30 presets du DSP,\ndans un seul fichier.", "muted"))
        self.bak = QListWidget(); sl.addWidget(self.bak, 1)
        self.bak_prog = label("", "muted"); sl.addWidget(self.bak_prog)
        b_bak = QPushButton("Sauvegarder le DSP maintenant"); b_bak.setObjectName("primary")
        b_rest = QPushButton("Restaurer cette sauvegarde…")
        sl.addWidget(b_bak); sl.addWidget(b_rest)
        row.addWidget(sc, 1)
        v.addLayout(row, 1)
        b_recall.clicked.connect(self._recall)
        self.dev_list.itemDoubleClicked.connect(lambda _: self._recall())
        b_store.clicked.connect(self._store)
        b_ref.clicked.connect(self.ctl.refresh_names)
        b_load.clicked.connect(self._load)
        self.lib.itemDoubleClicked.connect(lambda _: self._load())
        b_save.clicked.connect(self._save)
        b_imp.clicked.connect(self._import)
        b_exp.clicked.connect(self._export)
        b_open.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(DOCS))))
        b_bak.clicked.connect(self._backup)
        b_rest.clicked.connect(self._restore)
        self.ctl.presetNames.connect(self._names)
        self.ctl.currentSlot.connect(lambda s: setattr(self, "cur", s) or self._fill_dev())
        self.cur = 0

    # ---------------------------------------------------------------- DSP
    def _names(self, names):
        self.names = names
        self._fill_dev()

    def _fill_dev(self):
        self.dev_list.clear()
        for s in range(31):
            n = "Preset d'usine" if s == 0 else (self.names[s] if s < len(self.names) else "")
            it = QListWidgetItem(f"{slot_name(s)}   {n}" + ("   ◀ actif" if s == self.cur else ""))
            it.setData(Qt.UserRole, s)
            self.dev_list.addItem(it)

    def _slot(self):
        it = self.dev_list.currentItem()
        return it.data(Qt.UserRole) if it else None

    def _recall(self):
        s = self._slot()
        if s is None:
            return
        if QMessageBox.question(self, "Rappeler", f"Charger {slot_name(s)} ? Les réglages actuels non enregistrés seront remplacés "
                                "(annulable avec Ctrl+Z).") == QMessageBox.Yes:
            self.ctl.recall(s)

    def _store(self):
        s = self._slot()
        if not s:
            self.win.toast("warn", "Choisis un emplacement U01 à U30 (F00 est en lecture seule)")
            return
        name, ok = QInputDialog.getText(self, "Enregistrer dans le DSP", f"Nom du preset {slot_name(s)} (14 caractères) :",
                                        text=self.ctl.prog.name[:14])
        if ok and name.strip():
            if self.names[s] not in ("", "Default Preset") and QMessageBox.question(
                    self, "Remplacer", f"{slot_name(s)} contient « {self.names[s]} ». Le remplacer ?") != QMessageBox.Yes:
                return
            self.ctl.store(s, name.strip()[:14])

    # -------------------------------------------------------------- PC
    def _fill_lib(self):
        self.lib.clear()
        for f in sorted(self.lib_dir.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
            it = QListWidgetItem(f"{f.stem}   ·   {time.strftime('%d/%m/%Y %H:%M', time.localtime(f.stat().st_mtime))}")
            it.setData(Qt.UserRole, str(f))
            self.lib.addItem(it)
        self.bak.clear()
        for f in sorted(self.bak_dir.glob("*.json"), reverse=True):
            it = QListWidgetItem(f.stem); it.setData(Qt.UserRole, str(f)); self.bak.addItem(it)

    def _diff(self):
        from .diff import DiffDialog
        DiffDialog(self.win, self.lib_dir).exec()

    def _pdf(self):
        from .report import ReportDialog
        ReportDialog(self.win, DOCS).exec()

    def _load(self):
        it = self.lib.currentItem()
        if not it:
            return
        try:
            p = Program.from_json(Path(it.data(Qt.UserRole)).read_text(encoding="utf-8"))
        except Exception as e:  # noqa: BLE001
            self.win.toast("error", f"Fichier illisible : {e}")
            return
        self.ctl.apply_program(p)
        names = json.loads(Path(it.data(Qt.UserRole)).read_text(encoding="utf-8")).get("display_names")
        if names:
            for ch, n in enumerate(names):
                self.win.set_display_name(ch, n, refresh=False)
        self.win.refresh_all()
        self.win.toast("ok", f"« {it.data(Qt.UserRole).split(os.sep)[-1][:-5]} » chargé (Ctrl+Z pour annuler)")

    def _save(self):
        name, ok = QInputDialog.getText(self, "Enregistrer sur le PC", "Nom du preset :", text=self.ctl.prog.name)
        if not ok or not name.strip():
            return
        safe = "".join(c for c in name if c.isalnum() or c in " ._-").strip() or "preset"
        data = json.loads(self.ctl.prog.to_json())
        data["display_names"] = [self.win.display_name(ch) for ch in range(8)]
        (self.lib_dir / f"{safe}.json").write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        self._fill_lib()
        self.win.toast("ok", f"Preset « {safe} » enregistré sur le PC")

    def _import(self):
        fn, _ = QFileDialog.getOpenFileName(self, "Importer un preset de l'éditeur d'origine", str(DOCS), "Presets t.racks (*.prs)")
        if fn:
            try:
                p = Program.from_prs(Path(fn).read_bytes())
            except Exception as e:  # noqa: BLE001
                self.win.toast("error", f"Fichier .prs invalide : {e}"); return
            out = self.lib_dir / (Path(fn).stem + ".json")
            out.write_text(p.to_json(), encoding="utf-8")
            self._fill_lib()
            self.win.toast("ok", f"{Path(fn).name} importé dans la bibliothèque")

    def _export(self):
        fn, _ = QFileDialog.getSaveFileName(self, "Exporter au format de l'éditeur d'origine", str(DOCS / f"{self.ctl.prog.name}.prs"), "Presets t.racks (*.prs)")
        if fn:
            Path(fn).write_bytes(self.ctl.prog.to_prs())
            self.win.toast("ok", "Preset exporté (.prs)")

    # ---------------------------------------------------------- sauvegardes
    def _backup(self):

        def done(data):
            if isinstance(data, Exception):
                return
            fn = self.bak_dir / f"DSP4x4 {time.strftime('%Y-%m-%d %H-%M-%S')}.json"
            fn.write_text(json.dumps(data, indent=1), encoding="utf-8")
            self._fill_lib()
            self.ctl.reload()
            self.win.toast("ok", f"Sauvegarde complète enregistrée : {fn.name}")
            self.win.backup_to_nas(fn)
        self.win.toast("info", "Sauvegarde du DSP en cours…")
        self.ctl.job(lambda dev: dev.full_backup(lambda n, t: self.ctl.progress.emit(n, t, "Lecture des presets")), done)

    def _restore(self):
        it = self.bak.currentItem()
        if not it:
            return
        data = json.loads(Path(it.data(Qt.UserRole)).read_text(encoding="utf-8"))
        choice = QMessageBox(self)
        choice.setWindowTitle("Restaurer")
        choice.setText(f"Sauvegarde du {data.get('date', '?')}.\nQue veux-tu restaurer ?")
        b_cur = choice.addButton("Configuration courante seulement", QMessageBox.AcceptRole)
        b_all = choice.addButton("Tout (courante + 30 presets)", QMessageBox.DestructiveRole)
        choice.addButton("Annuler", QMessageBox.RejectRole)
        choice.exec()
        btn = choice.clickedButton()
        cur = Program.from_dump(bytes.fromhex(data["current"]))
        if btn is b_cur:
            self.ctl.apply_program(cur)
            self.win.toast("ok", "Configuration courante restaurée")
        elif btn is b_all:
            stored = data.get("stored", [])

            def work(dev):
                for n, s in enumerate(stored, 1):
                    self.ctl.progress.emit(n, len(stored) + 1, "Restauration des presets")
                    p = Program.from_dump(bytes.fromhex(s["dump"]))
                    dev.write_program(p)
                    dev.store(s["slot"], s["name"] or "Default Preset")
                dev.write_program(cur)
                return True

            def done(r):
                if r is True:
                    self.ctl.reload(); self.ctl.refresh_names()
                    self.win.toast("ok", "Sauvegarde complète restaurée")
            self.ctl.job(work, done)

    def refresh(self):
        self._fill_lib()
        self._fill_dev()


# =================================================================== Assistants
TOPOLOGIES = {  # nom: (sorties [(nom, matrice, indice coupure HPF ou None, indice coupure LPF ou None)], nb coupures)
    "2.1 · 2 satellites + caisson (Out1 G, Out2 D, Out3 et Out4 caisson)": dict(
        outs=[("Sat G", 0b0001, 0, None), ("Sat D", 0b0010, 0, None), ("Sub", 0b0011, None, 0), ("Sub 2", 0b0011, None, 0)], n=1),
    "Stéréo 2 voies (Out1 grave G, Out2 aigu G, Out3 grave D, Out4 aigu D)": dict(
        outs=[("Grave G", 0b0001, None, 0), ("Aigu G", 0b0001, 0, None), ("Grave D", 0b0010, None, 0), ("Aigu D", 0b0010, 0, None)], n=1),
    "Stéréo + 2 caissons (Out1 G, Out2 D, Out3 sub G, Out4 sub D)": dict(
        outs=[("Sat G", 0b0001, 0, None), ("Sat D", 0b0010, 0, None), ("Sub G", 0b0001, None, 0), ("Sub D", 0b0010, None, 0)], n=1),
    "Mono 3 voies + caisson (Out1 sub, Out2 grave, Out3 médium, Out4 aigu)": dict(
        outs=[("Sub", 0b0011, None, 0), ("Grave", 0b0011, 0, 1), ("Médium", 0b0011, 1, 2), ("Aigu", 0b0011, 2, None)], n=3),
}


class ToolsPage(Page):
    def __init__(self, ed, win):
        super().__init__(ed, win)
        v = QVBoxLayout(self); v.setContentsMargins(16, 16, 16, 16); v.setSpacing(10)
        v.addWidget(label("Assistants", "h1"))
        tabs = QTabWidget(); v.addWidget(tabs, 1)
        tabs.addTab(self._xover_tab(), "Crossover")
        tabs.addTab(self._align_tab(), "Alignement par distance")
        tabs.addTab(self._limit_tab(), "Limiteur de protection")
        self._preview()

    # ---------------------------------------------------------- crossover
    def _xover_tab(self):
        w = card(); l = QVBoxLayout(w); l.setContentsMargins(18, 16, 18, 16); l.setSpacing(10)
        l.addWidget(label("Configure les 4 sorties en un clic : routage, filtres, noms.", "muted"))
        g = QGridLayout(); g.setHorizontalSpacing(12); g.setVerticalSpacing(10)
        self.topo = QComboBox(); self.topo.addItems(list(TOPOLOGIES))
        g.addWidget(label("Système"), 0, 0); g.addWidget(self.topo, 0, 1, 1, 3)
        self.fc = []
        for i, (lab, val) in enumerate((("Coupure 1", 80), ("Coupure 2", 500), ("Coupure 3", 3000))):
            s = QSpinBox(); s.setRange(20, 20000); s.setValue(val); s.setSuffix(" Hz"); s.setSingleStep(10)
            g.addWidget(label(lab), 1 + i, 0); g.addWidget(s, 1 + i, 1); self.fc.append(s)
        self.slope = QComboBox(); self.slope.addItems(P.XO_TYPES[1:]); self.slope.setCurrentText("LK-24")
        g.addWidget(label("Pente"), 4, 0); g.addWidget(self.slope, 4, 1)
        self.subsonic = QCheckBox("Filtre subsonique sur le caisson / grave"); self.subsonic.setChecked(True)
        self.sub_f = QSpinBox(); self.sub_f.setRange(15, 60); self.sub_f.setValue(25); self.sub_f.setSuffix(" Hz")
        g.addWidget(self.subsonic, 5, 0, 1, 2); g.addWidget(self.sub_f, 5, 2)
        self.names_too = QCheckBox("Renommer les sorties"); self.names_too.setChecked(True)
        g.addWidget(self.names_too, 6, 0, 1, 2)
        l.addLayout(g)
        self.topo.currentIndexChanged.connect(self._topo_changed); self._topo_changed()
        b = QPushButton("Appliquer au DSP"); b.setObjectName("primary"); b.clicked.connect(self._apply_xover)
        l.addWidget(label("Linkwitz-Riley 24 dB/oct (LK-24) donne une somme plate entre les voies. "
                          "Pense à baisser le volume de l'ampli avant d'appliquer.", "muted"))
        l.addWidget(b, 0, Qt.AlignLeft)
        self.preview = EqGraph(); self.preview.show_others = True; self.preview.show_nodes = False; self.preview.setMinimumHeight(160)
        self.preview.setAttribute(Qt.WA_TransparentForMouseEvents)
        l.addWidget(label("Aperçu des 4 sorties", "title")); l.addWidget(self.preview, 1)
        for wdg in self.fc + [self.sub_f]:
            wdg.valueChanged.connect(self._preview)
        self.slope.currentIndexChanged.connect(self._preview); self.subsonic.toggled.connect(self._preview)
        return w

    def _topo_changed(self):
        t = TOPOLOGIES[self.topo.currentText()]
        for i, s in enumerate(self.fc):
            s.setEnabled(i < t["n"])
        if hasattr(self, "preview"):
            self._preview()

    def _apply_xover(self):
        p = self._build_xover(names=True)
        self.ctl.apply_program(p)
        self.win.refresh_all()
        self.win.toast("ok", "Crossover appliqué (Ctrl+Z pour annuler)")

    def _preview(self, *_):
        p = self._build_xover(names=False)
        for o in p.outputs:
            o.peq = [type(b)() for b in o.peq]; o.eq_bypass = True; o.gain = 280; o.delay = 0; o.mute = False
        self.preview.out = p.outputs[0]; self.preview.others = p.outputs; self.preview.selected = None
        self.preview.update()

    def _build_xover(self, names):
        t = TOPOLOGIES[self.topo.currentText()]
        typ = P.XO_TYPES.index(self.slope.currentText())
        f = [P.freq_to_idx(s.value()) for s in self.fc]
        p = self.ctl.prog.clone()
        for o, (name, mask, hp, lp) in enumerate(t["outs"]):
            c = p.outputs[o]
            c.matrix = mask
            c.hpf_type = c.lpf_type = 0
            c.hpf_freq, c.lpf_freq = 0, P.FREQ_MAX
            if hp is not None:
                c.hpf_freq, c.hpf_type = f[hp], typ
            if lp is not None:
                c.lpf_freq, c.lpf_type = f[lp], typ
                if hp is None and self.subsonic.isChecked():
                    c.hpf_freq, c.hpf_type = P.freq_to_idx(self.sub_f.value()), 3
            if names and self.names_too.isChecked():
                self.win.set_display_name(4 + o, name, refresh=False)
        return p

    # ---------------------------------------------------------- alignement
    def _align_tab(self):
        w = card(); l = QVBoxLayout(w); l.setContentsMargins(18, 16, 18, 16); l.setSpacing(10)
        l.addWidget(label("Mesure la distance entre chaque enceinte et la position d'écoute (ou le micro). "
                          "Le DSP retarde les enceintes les plus proches pour que tous les sons arrivent ensemble.", "muted"))
        self.tbl = QTableWidget(4, 4)
        self.tbl.setHorizontalHeaderLabels(["Sortie", "Inclure", "Distance (m)", "Délai calculé"])
        self.tbl.verticalHeader().setVisible(False)
        self.tbl.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.dist = []
        self.incl = []
        for o in range(4):
            self.tbl.setItem(o, 0, QTableWidgetItem(P.OUT_NAMES[o]))
            cb = QCheckBox(); cb.setChecked(True); self.tbl.setCellWidget(o, 1, cb); self.incl.append(cb)
            d = QDoubleSpinBox(); d.setRange(0, 200); d.setDecimals(2); d.setSingleStep(0.05); d.setValue(2.5); d.setSuffix(" m")
            self.tbl.setCellWidget(o, 2, d); self.dist.append(d)
            self.tbl.setItem(o, 3, QTableWidgetItem(""))
            d.valueChanged.connect(self._calc); cb.toggled.connect(self._calc)
        self.tbl.horizontalHeader().setStretchLastSection(True)
        self.tbl.setColumnWidth(0, 140); self.tbl.setColumnWidth(2, 140)
        self.tbl.setFixedHeight(190)
        l.addWidget(self.tbl)
        r = QHBoxLayout()
        self.temp = QDoubleSpinBox(); self.temp.setRange(-10, 45); self.temp.setValue(20); self.temp.setSuffix(" °C")
        self.temp.valueChanged.connect(self._calc)
        r.addWidget(label("Température")); r.addWidget(self.temp)
        self.speed = label("", "muted"); r.addWidget(self.speed); r.addStretch()
        l.addLayout(r)
        b = QPushButton("Appliquer les délais"); b.setObjectName("primary"); b.clicked.connect(self._apply_align)
        l.addWidget(b, 0, Qt.AlignLeft)
        l.addWidget(label("Astuce : pour une tour de délai, mets sa vraie distance à la scène (jusqu'à 233 m / 680 ms).", "muted"))
        l.addStretch()
        self._calc()
        return w

    def _delays(self):
        c = 331.3 + 0.606 * self.temp.value()
        ds = [d.value() for d in self.dist]
        inc = [cb.isChecked() for cb in self.incl]
        dmax = max([d for d, i in zip(ds, inc, strict=True) if i] or [0])
        return c, [((dmax - d) / c * 1000 if i else None) for d, i in zip(ds, inc, strict=True)]

    def _calc(self):
        c, dl = self._delays()
        self.speed.setText(f"Vitesse du son : {c:.1f} m/s")
        for o, ms in enumerate(dl):
            self.tbl.item(o, 0).setText(self.win.display_name(4 + o))
            self.tbl.item(o, 3).setText("—" if ms is None else f"{ms:.2f} ms  ({P.ms_to_samples(ms)} éch.)")

    def _apply_align(self):
        _, dl = self._delays()
        for o, ms in enumerate(dl):
            if ms is not None:
                self.ed.delay(o, P.ms_to_samples(ms))
        self.win.refresh_all()
        self.win.toast("ok", "Délais appliqués")

    # ------------------------------------------------------------ limiteur
    def _limit_tab(self):
        w = card(); l = QVBoxLayout(w); l.setContentsMargins(18, 16, 18, 16); l.setSpacing(10)
        l.addWidget(label("Calcule le seuil du limiteur de chaque sortie pour que l'ampli n'envoie jamais plus que ce que le "
                          "haut-parleur supporte.", "muted"))
        g = QGridLayout(); g.setHorizontalSpacing(12); g.setVerticalSpacing(8)
        self.l_out = QComboBox(); self.l_out.addItems(P.OUT_NAMES)
        self.p_amp = QDoubleSpinBox(); self.p_amp.setRange(1, 10000); self.p_amp.setValue(200); self.p_amp.setSuffix(" W")
        self.z = QDoubleSpinBox(); self.z.setRange(1, 32); self.z.setValue(8); self.z.setSuffix(" Ω")
        self.sens = QDoubleSpinBox(); self.sens.setRange(0.1, 10); self.sens.setDecimals(2); self.sens.setValue(1.0); self.sens.setSuffix(" V")
        self.p_hp = QDoubleSpinBox(); self.p_hp.setRange(1, 10000); self.p_hp.setValue(100); self.p_hp.setSuffix(" W RMS")
        self.margin = QDoubleSpinBox(); self.margin.setRange(0, 12); self.margin.setValue(1); self.margin.setSuffix(" dB")
        rows = [("Sortie", self.l_out), ("Puissance ampli (sous cette impédance)", self.p_amp), ("Impédance HP", self.z),
                ("Sensibilité d'entrée de l'ampli (pleine puissance)", self.sens), ("Puissance admissible du HP (RMS / AES)", self.p_hp),
                ("Marge de sécurité", self.margin)]
        for i, (t, wdg) in enumerate(rows):
            g.addWidget(label(t), i, 0); g.addWidget(wdg, i, 1)
            if isinstance(wdg, (QDoubleSpinBox,)):
                wdg.valueChanged.connect(self._lim_calc)
        l.addLayout(g)
        self.lim_res = label("", "title"); self.lim_res.setWordWrap(True); l.addWidget(self.lim_res)
        l.addWidget(label("Hypothèse : le seuil du DSP est exprimé en dBu (0 dBu = 0,775 V). Vérifie toujours à faible "
                          "volume, puis monte progressivement.", "muted"))
        b = QPushButton("Appliquer le limiteur à la sortie"); b.setObjectName("primary"); b.clicked.connect(self._apply_lim)
        l.addWidget(b, 0, Qt.AlignLeft); l.addStretch()
        self._lim_calc()
        return w

    def _lim_calc(self):
        p = min(self.p_amp.value(), self.p_hp.value())
        v_hp = math.sqrt(p * self.z.value())
        v_full = math.sqrt(self.p_amp.value() * self.z.value())
        gain = v_full / self.sens.value()
        v_in = v_hp / gain
        dbu = 20 * math.log10(v_in / 0.775) - self.margin.value()
        self._lim_dbu = dbu
        self.lim_res.setText(f"Tension max sur le HP : {v_hp:.1f} V · gain ampli {20*math.log10(gain):.1f} dB · "
                             f"seuil limiteur ≈ {dbu:+.1f} dBu")

    def _apply_lim(self):
        o = self.l_out.currentIndex()
        thr = P.db_to_thr(self._lim_dbu, comp=True)
        self.ed.comp(o, ratio=15, knee=0, attack=4, release=199, threshold=thr)
        self.win.refresh_all()
        self.win.toast("ok", f"Limiteur réglé sur {P.OUT_NAMES[o]} : {P.thr_to_db(thr):+.1f} dB, attaque 5 ms, relâchement 200 ms")

    def refresh(self):
        for o in range(4):
            self.l_out.setItemText(o, self.win.display_name(4 + o))
        self._calc()


# =============================================================== Diagnostic
def _hexdump(data: bytes, base: int = 0) -> str:
    out = []
    for i in range(0, len(data), 16):
        row = data[i:i + 16]
        hexs = " ".join(f"{b:02x}" for b in row)
        asc = "".join(chr(b) if 32 <= b < 127 else "." for b in row)
        out.append(f"{base + i:04x}  {hexs:<47}  {asc}")
    return "\n".join(out)


class DiagnosticPage(Page):
    """Outils de lecture bas niveau (lecture seule). Aucune commande d'écriture n'est émise :
    les opcodes utilisés (0x52, 0x50, 0x19) sont ceux que le firmware traite comme de simples lectures."""

    def __init__(self, ed, win):
        super().__init__(ed, win)
        v = QVBoxLayout(self); v.setContentsMargins(16, 16, 16, 16); v.setSpacing(10)
        v.addWidget(label("Diagnostic", "h1"))
        v.addWidget(label("Lecture seule : interroge le DSP avec les commandes d'information du firmware "
                          "(0x52, 0x50, 0x19) non exploitées par l'éditeur d'origine. Rien n'est écrit sur l'appareil.",
                          "muted"))
        v.addWidget(self._ext_card())
        v.addWidget(self._status_card())
        v.addWidget(self._sys_card())
        v.addStretch()

    def _mono(self, h=96):
        t = QPlainTextEdit(); t.setReadOnly(True); t.setFixedHeight(h)
        f = t.font(); f.setFamily("Consolas"); f.setStyleHint(f.StyleHint.Monospace); t.setFont(f)
        return t

    def _busy(self, btn):
        if not self.ctl.dev.connected:
            self.win.toast("warn", "DSP non connecté"); return False
        btn.setEnabled(False); return True

    # ---- 0x52 : bloc étendu 23 octets
    def _ext_card(self):
        w = card(); l = QVBoxLayout(w); l.setContentsMargins(18, 16, 18, 16); l.setSpacing(8)
        l.addWidget(label("Bloc d'information étendu — commande 0x52 (23 octets)", "title"))
        l.addWidget(label("Donne la version exacte du firmware (modèle + date de compilation).", "muted"))
        self.ext_build = label("—", "title")
        self.ext_out = self._mono(48)
        b = QPushButton("Lire 0x52"); b.setObjectName("primary")
        b.clicked.connect(lambda: self._busy(b) and self.ctl.job(
            lambda d: d.diag_ext(), lambda r: self._ext_done(b, r)))
        l.addWidget(b, 0, Qt.AlignLeft); l.addWidget(self.ext_build); l.addWidget(self.ext_out)
        return w

    def _ext_done(self, btn, r):
        btn.setEnabled(True)
        if isinstance(r, Exception):
            self.ext_build.setText("erreur : " + str(r)); self.ext_out.setPlainText(""); return
        data = bytes(r)
        self.ext_build.setText(data.decode("ascii", "ignore").strip(" \x00") or "(vide)")
        self.ext_out.setPlainText(_hexdump(data))

    # ---- 0x50 : octet d'état indexé
    def _status_card(self):
        w = card(); l = QVBoxLayout(w); l.setContentsMargins(18, 16, 18, 16); l.setSpacing(8)
        l.addWidget(label("Octet d'état indexé — commande 0x50", "title"))
        r = QHBoxLayout()
        self.st_idx = QSpinBox(); self.st_idx.setRange(0, 255); self.st_idx.setPrefix("index ")
        b = QPushButton("Lire 0x50"); b.setObjectName("primary")
        self.st_out = label("—", "title")
        def go_status():
            idx = self.st_idx.value()
            if self._busy(b):
                self.ctl.job(lambda d: d.diag_status(idx), lambda v: self._status_done(b, v))
        b.clicked.connect(go_status)
        r.addWidget(self.st_idx); r.addWidget(b); r.addSpacing(12); r.addWidget(self.st_out); r.addStretch()
        l.addLayout(r)
        return w

    def _status_done(self, btn, v):
        btn.setEnabled(True)
        self.st_out.setText("erreur" if isinstance(v, Exception)
                            else f"0x{v:02x}  ({v}, {v:08b})")

    # ---- 0x19 : mémoire système
    def _sys_card(self):
        w = card(); l = QVBoxLayout(w); l.setContentsMargins(18, 16, 18, 16); l.setSpacing(8)
        l.addWidget(label("Mémoire système — commande 0x19 (EEPROM 32 Ko)", "title"))
        r = QHBoxLayout()
        self.sys_addr = QSpinBox(); self.sys_addr.setRange(0, 0x7FFF); self.sys_addr.setDisplayIntegerBase(16)
        self.sys_addr.setPrefix("0x"); self.sys_addr.setSingleStep(0x100)
        self.sys_len = QSpinBox(); self.sys_len.setRange(1, 32); self.sys_len.setValue(32); self.sys_len.setPrefix("len ")
        b = QPushButton("Lire 0x19"); b.setObjectName("primary")
        def go_sys():
            a, n = self.sys_addr.value(), self.sys_len.value()
            if self._busy(b):
                self.ctl.job(lambda d: (a, d.sys_read(a, n)), lambda r: self._sys_done(b, r))
        b.clicked.connect(go_sys)
        r.addWidget(label("Adresse")); r.addWidget(self.sys_addr)
        r.addWidget(self.sys_len); r.addWidget(b); r.addStretch()
        l.addLayout(r)
        self.sys_out = self._mono(120); l.addWidget(self.sys_out)
        return w

    def _sys_done(self, btn, r):
        btn.setEnabled(True)
        if isinstance(r, Exception):
            self.sys_out.setPlainText("erreur : " + str(r)); return
        addr, data = r
        self.sys_out.setPlainText(_hexdump(bytes(data), addr))

    def _done(self, btn, out, r):
        btn.setEnabled(True)
        out.setPlainText("erreur : " + str(r) if isinstance(r, Exception) else _hexdump(bytes(r)))
