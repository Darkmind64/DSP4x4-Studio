"""Mise en page : chaque page, chaque style, 3 tailles de fenÃªtre â€” pas de chevauchement, de texte tronquÃ©,
d'Ã©lÃ©ment coupÃ© ou Ã©crasÃ© (le dÃ©filement d'une page trop haute est permis)."""
import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import (QApplication, QWidget, QLabel, QPushButton, QAbstractButton, QComboBox, QScrollArea,
                               QAbstractScrollArea, QLineEdit, QAbstractSpinBox, QCheckBox, QStackedWidget, QTabWidget)
from PySide6.QtCore import QRect, QSettings
app = QApplication.instance() or QApplication([])
import tests.test_offline as T
from studio.theme import load_fonts, THEMES; load_fonts()
import studio.mainwindow as MW
from studio.widgets import Themed
MW.SETTINGS = ("AAMI-test", "DSP4x4 Studio layout tests")
PAGES = ["console", "outputs", "inputs", "routing", "presets", "tools", "measure", "diag", "settings"]
themes = list(THEMES)
sizes = [(1180, 760), (1440, 900), (1920, 1080)]


def inside_scroll(w):
    p = w.parentWidget()
    while p:
        if isinstance(p, QAbstractScrollArea) and p.objectName() != "pagescroll":
            return True
        p = p.parentWidget()
    return False

def text_of(w):
    if isinstance(w, QLabel) and not w.wordWrap() and w.textFormat() != 1 and w.pixmap().isNull():
        t = w.text()
        return t if "<" not in t else None
    if isinstance(w, QPushButton) and not isinstance(w, QCheckBox):
        return w.text()
    if isinstance(w, QCheckBox):
        return w.text()
    return None

def check(root, tag):
    issues = []
    for w in root.findChildren(QWidget):
        if not w.isVisibleTo(root) or w.width() <= 0:
            continue
        if not w.isVisible():
            continue
        name = f"{type(w).__name__}('{(text_of(w) or w.objectName() or '')[:30]}')"
        p = w.parentWidget()
        # sortie du parent (coupÃ©)
        if p and not isinstance(p, (QAbstractScrollArea,)) and p.objectName() != "qt_scrollarea_viewport" and not inside_scroll(w) and w.isWindow() is False:
            pr = p.rect(); g = w.geometry()
            if g.right() > pr.right() + 1 or g.bottom() > pr.bottom() + 1 or g.left() < -1 or g.top() < -1:
                if type(p).__name__ not in ("QWidget",) or True:
                    issues.append(f"COUPÃ‰ {name} {g.getRect()} hors de {type(p).__name__} {pr.getRect()}")
        # texte tronquÃ©
        t = text_of(w)
        if t:
            fm = w.fontMetrics()
            lines = t.split("\n")
            need = max(fm.horizontalAdvance(l) for l in lines)
            avail = w.contentsRect().width()
            if isinstance(w, QPushButton):
                avail -= 6 + (w.iconSize().width() + 4 if not w.icon().isNull() else 0)
            if isinstance(w, QCheckBox):
                avail -= 22
            if need > avail + 2:
                issues.append(f"TEXTE TRONQUÃ‰ {name} besoin {need}px dispo {avail}px")
            hneed = fm.height() * len(lines)
            if w.contentsRect().height() + 2 < hneed and not isinstance(w, QAbstractButton):
                issues.append(f"TEXTE COUPÃ‰ EN HAUTEUR {name} besoin {hneed}px dispo {w.contentsRect().height()}px")
        if isinstance(w, QComboBox) and w.count() and not inside_scroll(w):  # une liste du panneau latéral à largeur fixe peut élider (normal)
            need = max(w.fontMetrics().horizontalAdvance(w.itemText(i)) for i in range(w.count()))
            if need > w.width() - 28:
                issues.append(f"LISTE TRONQUÃ‰E {name}='{w.currentText()[:20]}' besoin {need}px dispo {w.width()-28}px")
        # taille minimale non respectÃ©e (Ã©crasÃ©)
        ms = w.minimumSizeHint()
        fixed = w.minimumHeight() == w.maximumHeight()
        if ms.isValid() and not fixed and (w.height() + 2 < ms.height()) and not inside_scroll(w):
            issues.append(f"Ã‰CRASÃ‰ {name} h={w.height()} < min {ms.height()}")
    # chevauchement entre frÃ¨res visibles
    for p in [root] + root.findChildren(QWidget):
        if not p.isVisible():
            continue
        kids = [c for c in p.children() if isinstance(c, QWidget) and c.isVisible() and not c.isWindow()]
        for i, a in enumerate(kids):
            for b in kids[i + 1:]:
                if isinstance(p, (QStackedWidget,)):
                    continue
                inter = a.geometry().intersected(b.geometry())
                if inter.width() > 2 and inter.height() > 2:
                    if b is getattr(root, "toast_lbl", None) or a is getattr(root, "toast_lbl", None):
                        continue
                    issues.append(f"CHEVAUCHEMENT {type(a).__name__}('{(text_of(a) or a.objectName())[:20]}') / "
                                  f"{type(b).__name__}('{(text_of(b) or b.objectName())[:20]}') {inter.getRect()}")
    return issues

problems = {}
for th in themes:
    QSettings(*MW.SETTINGS).clear(); QSettings(*MW.SETTINGS).setValue("theme", th)
    w = MW.MainWindow(); w.show(); T.pump(1500); w.ctl.metering = False
    for (W, H) in sizes:
        w.resize(W, H); T.pump(150)
        for pg in PAGES:
            w.go(pg); T.pump(100); w.toast_lbl.hide()
            iss = [i for i in check(w, pg) if "ElidedLabel" not in i]
            if iss:
                problems[f"{th} | {W}x{H} | {pg}"] = sorted(set(iss))
    w.ctl.shutdown(); w.knob.stop(); w.hide(); w.deleteLater(); T.pump(100)
QSettings(*MW.SETTINGS).clear()
for k, v in problems.items():
    print(k, v)
assert not problems, f"{len(problems)} page(s) avec dÃ©fauts de mise en page"
print("MISE EN PAGE OK")


