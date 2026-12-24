"""Journal et rapports de plantage.

- journal tournant `dsp4x4studio.log` (évènements, avertissements du contrôleur, erreurs) ;
- toute exception non rattrapée (fil Qt ou autre fil) est écrite dans `crash-AAAAMMJJ-HHMMSS.txt`
  avec la version, Windows, Python/Qt et la fin du journal, puis une fenêtre propose de copier le rapport ;
- un plantage dur (erreur native) est consigné par faulthandler dans `fatal.txt`.
"""
from __future__ import annotations

import contextlib
import faulthandler
import logging
import os
import platform
import sys
import threading
import time
import traceback
from logging.handlers import RotatingFileHandler
from pathlib import Path

from . import __version__

log = logging.getLogger("dsp4x4studio")
_fatal_file = None
_showing = False


def log_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~/.local/share")
    d = Path(base) / "DSP4x4 Studio" / "logs"
    d.mkdir(parents=True, exist_ok=True)
    return d


def setup(folder: Path | None = None) -> Path:
    """Installe le journal et les crochets d'exception. Renvoie le dossier des journaux."""
    global _fatal_file
    d = folder or log_dir()
    d.mkdir(parents=True, exist_ok=True)
    if not any(isinstance(h, RotatingFileHandler) for h in log.handlers):
        h = RotatingFileHandler(d / "dsp4x4studio.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8")
        h.setFormatter(logging.Formatter("%(asctime)s %(levelname)-7s %(threadName)s  %(message)s"))
        log.addHandler(h)
        log.setLevel(logging.INFO)
    log.info("DSP4x4 Studio %s démarré (%s, Python %s)", __version__, platform.platform(), platform.python_version())
    try:
        _fatal_file = open(d / "fatal.txt", "a", encoding="utf-8")
        faulthandler.enable(_fatal_file)
    except OSError:
        pass
    sys.excepthook = _hook
    threading.excepthook = lambda a: _hook(a.exc_type, a.exc_value, a.exc_traceback, a.thread.name if a.thread else "?")
    _cleanup(d)
    return d


def _cleanup(d: Path, keep=20):
    reports = sorted(d.glob("crash-*.txt"))
    for f in reports[:-keep]:
        with contextlib.suppress(OSError):
            f.unlink()


def report_text(exc_type, exc, tb, thread="MainThread") -> str:
    try:
        from PySide6 import __version__ as pyside
    except Exception:  # noqa: BLE001
        pyside = "?"
    tail = ""
    for h in log.handlers:
        if isinstance(h, RotatingFileHandler):
            try:
                h.flush()
                lines = Path(h.baseFilename).read_text(encoding="utf-8", errors="replace").splitlines()
                tail = "\n".join(lines[-40:])
            except OSError:
                pass
    return (f"Rapport de plantage DSP4x4 Studio {__version__}\n"
            f"Date : {time.strftime('%Y-%m-%d %H:%M:%S')}\n"
            f"Système : {platform.platform()} · Python {platform.python_version()} · PySide6 {pyside}\n"
            f"Fil : {thread}\n\n"
            + "".join(traceback.format_exception(exc_type, exc, tb))
            + "\n--- Fin du journal ---\n" + tail + "\n")


def write_report(exc_type, exc, tb, thread="MainThread", folder: Path | None = None) -> Path:
    text = report_text(exc_type, exc, tb, thread)
    f = (folder or log_dir()) / f"crash-{time.strftime('%Y%m%d-%H%M%S')}.txt"
    f.write_text(text, encoding="utf-8")
    return f


def _hook(exc_type, exc, tb, thread=None):
    if issubclass(exc_type, KeyboardInterrupt):
        if sys.stderr:
            sys.__excepthook__(exc_type, exc, tb)
        return
    thread = thread or threading.current_thread().name
    log.error("Exception non rattrapée (%s) : %s", thread, "".join(traceback.format_exception_only(exc_type, exc)).strip())
    try:
        path = write_report(exc_type, exc, tb, thread)
    except Exception:  # noqa: BLE001
        path = None
    if sys.stderr:                                  # absent dans l'exe fenêtré
        sys.__excepthook__(exc_type, exc, tb)
    _show(path)


def _show(path):
    """Fenêtre d'erreur (fil Qt uniquement ; depuis un autre fil, elle est reportée)."""
    global _showing
    from PySide6.QtCore import QThread, QTimer
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    if not app or path is None:
        return
    if QThread.currentThread() is not app.thread():
        QTimer.singleShot(0, app, lambda: _show(path))
        return
    if _showing:
        return
    _showing = True
    try:
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        from PySide6.QtWidgets import QMessageBox
        box = QMessageBox(QMessageBox.Warning, "DSP4x4 Studio — erreur",
                          "Une erreur inattendue est survenue. L'appli continue de fonctionner, mais "
                          "un rapport a été enregistré.\n\nTu peux le copier pour me l'envoyer.")
        box.setDetailedText(Path(path).read_text(encoding="utf-8"))
        b_copy = box.addButton("Copier le rapport", QMessageBox.ActionRole)
        b_dir = box.addButton("Ouvrir le dossier", QMessageBox.ActionRole)
        box.addButton("Fermer", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is b_copy:
            QApplication.clipboard().setText(Path(path).read_text(encoding="utf-8"))
        elif box.clickedButton() is b_dir:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(path).parent)))
    finally:
        _showing = False
