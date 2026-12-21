"""Fumée : ouvre toutes les pages et déclenche les actions principales avec le DSP simulé."""
import os, sys, time, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication, QMessageBox, QInputDialog
app = QApplication.instance() or QApplication([])
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
QInputDialog.getText = staticmethod(lambda *a, **k: ("Essai GUI", True))
import tests.test_offline as T  # noqa  (installe le DSP simulé, exécute les tests de base)
import studio.controller as C
import studio.pages_tools as PT
PT.DOCS = __import__("pathlib").Path(tempfile.mkdtemp())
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
for name in list(__import__("studio.theme", fromlist=["THEMES"]).THEMES):
    w.set_theme(name); T.pump(50)
w.master.nudge(2); T.pump(200)
w.close(); T.pump(200)
print("GUI OK")
