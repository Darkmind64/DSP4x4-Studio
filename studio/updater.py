"""Mise à jour automatique depuis les releases GitHub.

Au démarrage (au plus une fois par jour), l'appli lit la dernière release publiée. Si elle est plus récente,
elle propose de l'installer : l'installeur est téléchargé, l'appli se ferme proprement, l'installation se fait
sans questions puis l'appli redémarre. Réglages et presets sont conservés (même AppId Inno Setup).
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from . import __version__

REPO = "Darkmind64/DSP4x4-Studio"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
UA = {"User-Agent": f"DSP4x4-Studio/{__version__}", "Accept": "application/vnd.github+json"}


def parse_version(v: str) -> tuple[int, ...]:
    nums = re.findall(r"\d+", v.split("-")[0])
    return tuple(int(n) for n in nums[:3]) + (0,) * (3 - len(nums[:3]))


def is_newer(remote: str, local: str = __version__) -> bool:
    return parse_version(remote) > parse_version(local)


def pick_asset(release: dict) -> dict | None:
    for a in release.get("assets", []):
        if a.get("name", "").lower().endswith("-setup.exe"):
            return a
    return None


def fetch_latest(timeout=8.0) -> dict:
    req = urllib.request.Request(API, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


class Updater(QObject):
    available = Signal(str, str, dict)     # version, notes (markdown), asset
    upToDate = Signal(str)
    failed = Signal(str)
    progress = Signal(int, int)            # octets reçus, total
    downloaded = Signal(str)               # chemin de l'installeur

    def __init__(self, settings):
        super().__init__()
        self.settings = settings

    @property
    def enabled(self) -> bool:
        return self.settings.value("update/auto", True, type=bool)

    def check(self, manual=False):
        """Vérification en tâche de fond ; sans `manual`, au plus une fois par 24 h."""
        if not manual:
            if not self.enabled or not getattr(sys, "frozen", False):
                return
            if time.time() - float(self.settings.value("update/last", 0)) < 86400:
                return
        threading.Thread(target=self._check, args=(manual,), daemon=True).start()

    def _check(self, manual):
        try:
            rel = fetch_latest()
        except Exception as e:      # noqa: BLE001
            if manual:
                self.failed.emit(f"Impossible de joindre GitHub : {e}")
            return
        self.settings.setValue("update/last", time.time())
        ver = rel.get("tag_name", "").lstrip("v")
        asset = pick_asset(rel)
        skipped = self.settings.value("update/skip", "")
        if ver and asset and is_newer(ver) and (manual or ver != skipped):
            self.available.emit(ver, rel.get("body", "") or "", asset)
        elif manual:
            self.upToDate.emit(__version__)

    def download(self, asset: dict):
        threading.Thread(target=self._download, args=(asset,), daemon=True).start()

    def _download(self, asset):
        try:
            dest = Path(tempfile.gettempdir()) / asset["name"]
            req = urllib.request.Request(asset["browser_download_url"], headers={"User-Agent": UA["User-Agent"]})
            with urllib.request.urlopen(req, timeout=30) as r, open(dest, "wb") as f:
                total = int(r.headers.get("Content-Length") or asset.get("size") or 0)
                got = 0
                while True:
                    chunk = r.read(256 * 1024)
                    if not chunk:
                        break
                    f.write(chunk); got += len(chunk)
                    self.progress.emit(got, total)
            if asset.get("size") and dest.stat().st_size != asset["size"]:
                raise OSError("téléchargement incomplet")
            self.downloaded.emit(str(dest))
        except Exception as e:      # noqa: BLE001
            self.failed.emit(f"Téléchargement impossible : {e}")


def run_installer(path: str) -> None:
    """Lance l'installeur en mode silencieux ; il attend la fermeture de l'appli puis la relance."""
    flags = 0x00000008 | 0x00000200 if os.name == "nt" else 0       # DETACHED_PROCESS | NEW_PROCESS_GROUP
    subprocess.Popen([path, "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS"],
                     creationflags=flags, close_fds=True)
