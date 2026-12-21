"""Fumée : ouvre toutes les pages et déclenche les actions principales avec le DSP simulé."""
import os, sys, time, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QSettings as _QS
import tempfile as _tf
_QS.setDefaultFormat(_QS.IniFormat)                       # réglages de test isolés : ne touche pas
_QS.setPath(_QS.IniFormat, _QS.UserScope, _tf.mkdtemp())   # aux réglages réels de l'utilisateur
from PySide6.QtWidgets import QApplication, QMessageBox, QInputDialog
app = QApplication.instance() or QApplication([])
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
for _n in ("information", "warning", "critical"):
    setattr(QMessageBox, _n, staticmethod(lambda *a, **k: print("DIALOG", a[1:3]) or QMessageBox.Ok))
QInputDialog.getText = staticmethod(lambda *a, **k: ("Essai GUI", True))
from PySide6.QtCore import QSettings
import tests.test_offline as T  # noqa  (installe le DSP simulé, exécute les tests de base)
import studio.controller as C
from dsp4x4 import protocol as P
import studio.pages_tools as PT
PT.DOCS = __import__("pathlib").Path(tempfile.mkdtemp())
import studio.mainwindow as MW
MW.SETTINGS = ("AAMI-test", "DSP4x4 Studio GUI tests")
QSettings(*MW.SETTINGS).clear()
from studio.mainwindow import MainWindow
w = MainWindow(); w.resize(1440, 900); w.show(); T.pump(2600)
assert w.ctl.connected
for k in w.pages:
    w.go(k); T.pump(120)
tools = w.pages["tools"]
tools._apply_xover(); T.pump(300)
o = w.ctl.prog.outputs
assert o[2].lpf_type == 10 and o[0].hpf_type == 10, "crossover 2.1"
tools._apply_align(); tools._apply_lim(); T.pump(300)
assert o[0].comp.ratio == 15
pr = w.pages["presets"]; pr.lib_dir = PT.DOCS; pr._save(); pr._fill_lib()
assert pr.lib.count() == 1
pr.lib.setCurrentRow(0); pr._load(); T.pump(200)
con = w.pages["console"]; w.go("console"); con.pick_band(3); con.band.kg.setValue(150, emit=True); T.pump(300)
assert w.ctl.prog.outputs[con.sel_out].peq[3].gain == 150
con.band.show_key(0, "hpf"); con.band.byp.setChecked(True); con.band.byp.setChecked(False); T.pump(200)
assert w.ctl.prog.outputs[0].hpf_type == 10, "pente HPF restaurée"
# --- import REW
from studio import rew
flt, warns = rew.parse("""Filter Settings file
Preamp: -3.5 dB
Filter  1: ON  PK       Fc   63.0 Hz  Gain  -5.0 dB  Q  4.00
Filter  2: ON  LSC      Fc   80 Hz  Gain  3.0 dB
Filter  3: OFF HS       Fc   8.0 kHz  Gain  -2.5 dB  Q 0.71
Filter  4: ON  None
Filter  5: ON  PK       Fc   1200 Hz  Gain  -15.0 dB  BW Oct 1.0
""")
assert [f["type"] for f in flt] == [0, 1, 2, 0] and flt[2]["freq"] == 8000 and not flt[2]["on"], flt
assert flt[3]["gain"] == -12 and abs(flt[3]["q"] - 1.414) < 0.01 and len(warns) == 2, warns
rew.apply_filters(w.ed, 1, flt); T.pump(300)
b0 = w.ctl.prog.outputs[1].peq[0]
assert abs(P.idx_to_freq(b0.freq) - 63) < 2 and b0.gain == P.db_to_peq_gain(-5) and w.ctl.prog.outputs[1].peq[5].gain == 120
# --- comparaison
from studio import diff
a_ = w.ctl.prog.clone(); b_ = a_.clone(); b_.outputs[2].delay = 480; b_.inputs[0].gain = 300
d = diff.diff_programs(a_, b_)
assert len(d) == 2 and d[0][1] == "Gain" and "10.00 ms" in d[1][3], d
dlg = diff.DiffDialog(w, PT.DOCS); dlg.b.setCurrentIndex(2); dlg.compare(); T.pump(3000)
assert dlg.summary.text(), "diff DSP"
# --- fiche PDF
from studio import report
pdf = PT.DOCS / "fiche.pdf"
report.make_report(w, pdf, dict(client="Essai", place="Salle", date="21/12/2026", notes="Test"))
assert pdf.exists() and pdf.stat().st_size > 20000, pdf.stat().st_size
# --- alerte saturation
got = []
w.clip.alert.connect(lambda ch, lv: got.append(ch))
w.clip.feed([-20, -0.5, -30, -40, -10, -10, -10, -10, -10]); w.clip.feed([-20, -0.2] + [-30] * 7)
assert got == [1], got
# --- écoute d'une bande
con.go_band = None
w.go("console"); con.select(5); con.pick_band(2); T.pump(100)
orig = w.ctl.prog.outputs[1].peq[2].freq
con.band.b_listen.setChecked(True); T.pump(200)
con.band.kf.setValue(150, emit=True); T.pump(200)
assert w.ctl.prog.outputs[1].peq[2].freq == orig, "l'écoute ne modifie pas le réglage"
con.band.b_cut.click(); T.pump(300)
b2 = w.ctl.prog.outputs[1].peq[2]
assert b2.freq == 150 and b2.gain == P.db_to_peq_gain(-6) and con.band.aud is None
restarts = []
w.restart = lambda: restarts.append(1)
for name in list(__import__("studio.theme", fromlist=["THEMES"]).THEMES):
    w.set_theme(name); T.pump(50)
assert restarts, "changement de style = redémarrage de l'interface"
w.set_theme("Nocturne")
w.master.nudge(2); T.pump(200)
w.close(); T.pump(200)
print("GUI OK")
