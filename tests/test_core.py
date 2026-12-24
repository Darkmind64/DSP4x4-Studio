# -*- coding: utf-8 -*-
"""Tests du cœur (DSP simulé) : round-trips, annuler/refaire, mutes solo+volume,
écoute d'une paire G/D, vérificateur de config, cible perso, export CSV, sauvegarde NAS."""
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication([])

import tests.test_offline as T          # installe le DSP simulé
from dsp4x4 import protocol as P
from dsp4x4 import response as R
from dsp4x4.model import Program
from studio import check

# --- round-trips du modèle ---
p = Program()
assert Program.from_dump(p.to_dump()).to_dump() == p.to_dump(), "round-trip dump"
assert Program.from_json(p.to_json()).to_dump() == p.to_dump(), "round-trip JSON"
assert Program.from_prs(p.to_prs()).outputs[0].gain == p.outputs[0].gain, "round-trip .prs"

# --- vérificateur de configuration (hors fenêtre) ---
names = list(P.IN_NAMES) + list(P.OUT_NAMES)
bad = Program(); bad.outputs[0].matrix = 1; bad.outputs[0].mute = True
assert any("coupée" in m for _, m in check.check_config(bad, names)), "vérificateur: sortie routée+mutée"

# --- logique liée à la fenêtre ---
import studio.pages_tools as PT
PT.DOCS = Path(tempfile.mkdtemp())
import studio.mainwindow as MW
MW.SETTINGS = ("AAMI-test", "DSP4x4 core tests")
QSettings(*MW.SETTINGS).clear()
from studio.mainwindow import MainWindow

w = MainWindow(); w.show(); T.pump(1600)
assert w.ctl.connected, "DSP simulé connecté"
ctl, ed = w.ctl, w.ed
op = lambda: ctl.prog.outputs            # annuler/refaire remplacent le programme : toujours relire

# annuler / refaire
g0 = op()[0].gain
ed.gain(4, g0 + 40); T.pump(ctl._snap_timer.interval() + 300)
ctl.undo(); assert op()[0].gain == g0, "annuler"
ctl.redo(); assert op()[0].gain == g0 + 40, "refaire"

# solo + mute général coordonnés
for o in op():
    o.mute = False
base = [o.mute for o in op()]
ctl.set_solo(1); assert [o.mute for o in op()] == [True, False, True, True], "solo"
w.master.set_mute(True); assert all(o.mute for o in op()), "mute général par-dessus le solo"
w.master.set_mute(False); assert [o.mute for o in op()] == [True, False, True, True], "retour au solo"
ctl.set_solo(None); assert [o.mute for o in op()] == base, "retour à la base"

# écoute : paire G/D seulement si même crossover
w.go("console"); T.pump(50)
band = w.pages["console"].band
o0, o1 = op()[0], op()[1]
o0.hpf_freq = o1.hpf_freq = 10; o0.lpf_freq = o1.lpf_freq = 300
o0.hpf_type = o1.hpf_type = 0; o0.lpf_type = o1.lpf_type = 0
band.show_key(0, 0); assert band._audition_outs() == [0, 1], "écoute paire"
op()[1].lpf_freq = 50; assert band._audition_outs() == [0], "écoute sortie seule si crossover différent"

# cible personnalisée
from studio import measure
cd = measure.cibles_dir(); cd.mkdir(parents=True, exist_ok=True)
(cd / "CibleTest.txt").write_text("20 6\n20000 -4\n", encoding="utf-8")
mp = w.pages["measure"]; mp._load_custom_targets()
assert "CibleTest" in mp.targets, "cible perso chargée"

# export CSV des mesures
md = measure.measures_dir(); md.mkdir(parents=True, exist_ok=True)
res = dict(out=0, date="x", target_name="Plate", positions=1,
           measured=list(np.zeros(len(R.FREQS))),
           corrected=list(np.ones(len(R.FREQS))),
           target=list(np.zeros(len(R.FREQS))))
(md / "Out1.json").write_text(json.dumps(res), encoding="utf-8")
before = set(md.glob("mesures_*.csv")); mp._export_csv()
assert set(md.glob("mesures_*.csv")) - before, "export CSV"

# copie de sauvegarde vers un dossier réseau
nas = Path(tempfile.mkdtemp()); w.settings.setValue("backup/nas", str(nas))
src = Path(tempfile.gettempdir()) / "bak_core.json"; src.write_text("{}", encoding="utf-8")
w.backup_to_nas(src); assert (nas / "bak_core.json").exists(), "copie NAS"
w.settings.setValue("backup/nas", "")

w.close()
print("CORE OK")
