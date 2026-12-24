"""Mesure acoustique : générateur du DSP, analyseur temps réel (micro), égalisation automatique."""
from __future__ import annotations

import contextlib
import json
import math
import threading
import time
from pathlib import Path

import numpy as np
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from dsp4x4 import protocol as P
from dsp4x4 import response as R

from .eqgraph import EqGraph
from .pages_main import Page
from .widgets import Themed, card, label


def measures_dir() -> Path:
    from . import pages_tools
    return pages_tools.DOCS / "Mesures"


def cibles_dir() -> Path:
    from . import pages_tools
    return pages_tools.DOCS / "Cibles"


def _read_points(path) -> list[tuple[float, float]]:
    pts = []
    for line in Path(path).read_text(errors="ignore").splitlines():
        parts = line.replace(",", " ").replace(";", " ").split()
        try:
            pts.append((float(parts[0]), float(parts[1])))
        except (ValueError, IndexError):
            continue
    return sorted(pts)


def save_result(res: dict, folder: Path | None = None) -> Path:
    d = folder or measures_dir(); d.mkdir(parents=True, exist_ok=True)
    f = d / f"Out{res['out'] + 1}.json"
    f.write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    return f


def load_results(folder: Path | None = None) -> dict[int, dict]:
    out = {}
    d = folder or measures_dir()
    for o in range(4):
        f = d / f"Out{o + 1}.json"
        try:
            r = json.loads(f.read_text(encoding="utf-8"))
            if len(r.get("measured", [])) == len(R.FREQS):
                out[o] = r
        except (OSError, ValueError):
            pass
    return out


def result_overlays(res: dict, theme, with_target=False) -> list[tuple]:
    ov = [(np.array(res["measured"]), theme.muted, 1.6, False, "Mesuré"),
          (np.array(res["corrected"]), theme.ok, 2.0, False, "Après correction (calculé)")]
    if with_target:
        ov.append((np.array(res["target"]), theme.warn, 1.5, True, "Cible"))
    return ov

try:
    import sounddevice as sd
except Exception:  # noqa: BLE001
    sd = None

FS = 48000
NFFT = 16384


def third_octave_centers():
    return np.array([1000 * 2 ** (n / 3) for n in range(-17, 14)])   # 20 Hz .. 20 kHz


def smooth_fraction(freqs, mag_db, frac=6):
    """Lissage en 1/frac d'octave sur une grille FFT linéaire -> valeurs sur R.FREQS."""
    p = 10 ** (mag_db / 10)
    out = np.empty_like(R.FREQS)
    for i, f in enumerate(R.FREQS):
        lo, hi = f * 2 ** (-0.5 / frac), f * 2 ** (0.5 / frac)
        sel = (freqs >= lo) & (freqs <= hi)
        out[i] = 10 * np.log10(p[sel].mean()) if sel.any() else np.nan
    mask = np.isnan(out)
    if mask.any():
        out[mask] = np.interp(R.FREQS[mask], R.FREQS[~mask], out[~mask])
    return out


class Analyzer:
    """Capture micro + FFT moyennée (thread audio sounddevice)."""

    def __init__(self):
        self.stream = None
        self.lock = threading.Lock()
        self.buf = np.zeros(NFFT, dtype=np.float32)
        self.acc = None
        self.n = 0
        self.win = np.hanning(NFFT).astype(np.float32)
        self.freqs = np.fft.rfftfreq(NFFT, 1 / FS)
        self.channel = 0
        self.cal = None   # (freqs, dB) de calibration du micro

    def start(self, device, channel):
        self.stop()
        self.channel = channel
        self.stream = sd.InputStream(device=device, channels=channel + 1, samplerate=FS, blocksize=4096,
                                     dtype="float32", callback=self._cb)
        self.stream.start()

    def stop(self):
        if self.stream:
            self.stream.stop(); self.stream.close(); self.stream = None

    def reset(self):
        with self.lock:
            self.acc, self.n = None, 0

    def _cb(self, indata, frames, t, status):
        x = indata[:, self.channel]
        with self.lock:
            self.buf = np.roll(self.buf, -frames); self.buf[-frames:] = x
            spec = np.abs(np.fft.rfft(self.buf * self.win)) ** 2
            self.acc = spec if self.acc is None else self.acc + spec
            self.n += 1

    def spectrum_db(self):
        with self.lock:
            if self.acc is None:
                return None
            s = self.acc / self.n
        db = 10 * np.log10(s + 1e-20) - 10 * np.log10((self.win ** 2).sum() * FS / 2)
        if self.cal is not None:
            db = db - np.interp(self.freqs, *self.cal)
        return db

    def level_dbfs(self):
        with self.lock:
            return 20 * np.log10(np.sqrt(np.mean(self.buf ** 2)) + 1e-9)


def auto_eq(measured: np.ndarray, target: np.ndarray, f_lo: float, f_hi: float, n_bands: int,
            max_boost: float = 3.0, max_cut: float = 12.0):
    """Ajuste jusqu'à n_bands filtres en cloche pour rapprocher `measured` de `target` (dB sur R.FREQS).
    Renvoie [(freq_idx, gain_raw, q_idx)]."""
    sel = (R.FREQS >= f_lo) & (R.FREQS <= f_hi)
    err = measured - target
    err = err - np.median(err[sel])           # recalage de niveau
    corr = np.zeros_like(err)
    bands = []
    for _ in range(n_bands):
        resid = np.where(sel, err + corr, 0)
        i = int(np.argmax(np.abs(resid)))
        dev = resid[i]
        if abs(dev) < 1.0:
            break
        g = float(np.clip(-dev, -max_cut, max_boost))
        # largeur : points où l'écart retombe à la moitié
        half = abs(dev) / 2
        lo = i
        while lo > 0 and abs(resid[lo]) > half and np.sign(resid[lo]) == np.sign(dev):
            lo -= 1
        hi = i
        while hi < len(resid) - 1 and abs(resid[hi]) > half and np.sign(resid[hi]) == np.sign(dev):
            hi += 1
        bw_oct = max(0.1, math.log2(R.FREQS[hi] / R.FREQS[max(lo, 0)]))
        q = float(np.clip(math.sqrt(2 ** bw_oct) / (2 ** bw_oct - 1), 0.5, 12))
        f = float(R.FREQS[i])
        fi, qi, gi = P.freq_to_idx(f), P.q_to_idx(q), P.db_to_peq_gain(round(g * 2) / 2)
        h = R.mag_db(R.rbj("peak", P.idx_to_freq(fi), P.idx_to_q(qi), P.peq_gain_to_db(gi)))
        corr += h
        bands.append((fi, gi, qi))
    return bands


TARGETS = {
    "Plate": lambda f: np.zeros_like(f),
    "Maison (pente douce, +4 dB grave)": lambda f: np.interp(np.log10(f), np.log10([20, 100, 1000, 20000]), [4, 3, 0, -3]),
    "Club (+8 dB grave)": lambda f: np.interp(np.log10(f), np.log10([20, 80, 200, 1000, 20000]), [8, 8, 2, 0, -2]),
    "Voix / conférence": lambda f: np.interp(np.log10(f), np.log10([20, 120, 300, 3000, 20000]), [-12, -3, 0, 1, -4]),
}


class MeasurePage(Page):
    def __init__(self, ed, win):
        super().__init__(ed, win)
        self.an = Analyzer() if sd else None
        self.sd = sd
        self.targets = dict(TARGETS)
        self._load_custom_targets()
        off = self.win.settings.value("spl/offset", "")
        self.spl_offset = float(off) if str(off) not in ("", "None") else None
        v = QVBoxLayout(self); v.setContentsMargins(16, 16, 16, 16); v.setSpacing(14)
        v.addWidget(label("Mesure et égalisation automatique", "h1"))
        row = QHBoxLayout(); row.setSpacing(14)
        gc = card(); gl = QVBoxLayout(gc); gl.setContentsMargins(14, 12, 14, 10)
        hd = QHBoxLayout(); self.gt = label("Analyseur temps réel", "title"); hd.addWidget(self.gt); hd.addStretch()
        self.lvl = label("", "chip"); hd.addWidget(self.lvl)
        gl.addLayout(hd)
        self.graph = EqGraph(); self.graph.db_range = 24; gl.addWidget(self.graph, 1)
        row.addWidget(gc, 1)
        side = QVBoxLayout(); side.setSpacing(14); side.setContentsMargins(0, 0, 6, 0)
        # générateur
        tc = card(); tl = QGridLayout(tc); tl.setContentsMargins(16, 14, 16, 14)
        tl.addWidget(label("Générateur du DSP", "title"), 0, 0, 1, 2)
        self.t_mode = QComboBox(); self.t_mode.addItems(P.TONE_MODES)
        self.t_freq = QComboBox(); self.t_freq.addItems([f"{f:g} Hz" for f in P.TONE_FREQS]); self.t_freq.setCurrentIndex(17)
        tl.addWidget(label("Signal"), 1, 0); tl.addWidget(self.t_mode, 1, 1)
        tl.addWidget(label("Fréquence"), 2, 0); tl.addWidget(self.t_freq, 2, 1)
        tl.addWidget(label("⚠ Baisse l'ampli avant d'envoyer du bruit.", "muted"), 3, 0, 1, 2)
        self.b_sweep = QPushButton("Balayage ▶"); self.b_sweep.setCheckable(True)
        self.b_sweep.setToolTip("Envoie un sinus qui parcourt les fréquences tiers d'octave, pour repérer les résonances à l'oreille")
        tl.addWidget(self.b_sweep, 4, 0, 1, 2)
        glv = QHBoxLayout()
        b_gdn = QPushButton("−"); b_gup = QPushButton("+")
        for b in (b_gdn, b_gup):
            b.setMaximumWidth(Themed.theme.px(46))
        self.gen_lvl = label("", "muted")
        b_gdn.clicked.connect(lambda: self.win.master.nudge(-1)); b_gup.clicked.connect(lambda: self.win.master.nudge(1))
        glv.addWidget(label("Niveau")); glv.addWidget(b_gdn); glv.addWidget(self.gen_lvl, 1); glv.addWidget(b_gup)
        gw = QWidget(); gw.setLayout(glv); tl.addWidget(gw, 5, 0, 1, 2)
        side.addWidget(tc)
        # micro
        mc = card(); ml = QGridLayout(mc); ml.setContentsMargins(16, 14, 16, 14)
        ml.addWidget(label("Micro de mesure", "title"), 0, 0, 1, 2)
        self.m_dev = QComboBox(); self.m_ch = QSpinBox(); self.m_ch.setRange(1, 8)
        ml.addWidget(label("Entrée"), 1, 0); ml.addWidget(self.m_dev, 1, 1)
        ml.addWidget(label("Canal"), 2, 0); ml.addWidget(self.m_ch, 2, 1)
        self.b_rta = QPushButton("Démarrer l'analyseur"); self.b_rta.setCheckable(True); self.b_rta.setObjectName("primary")
        b_cal = QPushButton("Fichier de calibration…")
        ml.addWidget(self.b_rta, 3, 0, 1, 2); ml.addWidget(b_cal, 4, 0, 1, 2)
        self.spl_ref = QDoubleSpinBox(); self.spl_ref.setRange(40, 130); self.spl_ref.setValue(94); self.spl_ref.setSuffix(" dB SPL")
        b_spl = QPushButton("Caler le SPL"); b_spl.setToolTip("Joue un signal stable, lis le SPL sur un sonomètre, saisis-le ici puis cale :\nl'analyseur affichera ensuite le niveau en dB SPL.")
        ml.addWidget(label("Réf."), 5, 0); ml.addWidget(self.spl_ref, 5, 1); ml.addWidget(b_spl, 6, 0, 1, 2)
        b_spl.clicked.connect(self._cal_spl)
        side.addWidget(mc)
        # auto-EQ
        ac = card(); al = QGridLayout(ac); al.setContentsMargins(16, 14, 16, 14)
        al.addWidget(label("Égalisation automatique", "title"), 0, 0, 1, 2)
        self.a_out = QComboBox(); self.a_out.addItems(P.OUT_NAMES)
        self.a_target = QComboBox(); self.a_target.addItems(list(self.targets))
        self.a_lo = QSpinBox(); self.a_lo.setRange(20, 2000); self.a_lo.setValue(40); self.a_lo.setSuffix(" Hz")
        self.a_hi = QSpinBox(); self.a_hi.setRange(200, 20000); self.a_hi.setValue(8000); self.a_hi.setSuffix(" Hz")
        self.a_n = QSpinBox(); self.a_n.setRange(1, 7); self.a_n.setValue(5)
        self.a_boost = QDoubleSpinBox(); self.a_boost.setRange(0, 6); self.a_boost.setValue(3); self.a_boost.setSuffix(" dB max")
        self.a_pos = QSpinBox(); self.a_pos.setRange(1, 9); self.a_pos.setValue(1)
        self.a_pos.setToolTip("Nombre de positions du micro : les mesures sont moyennées (en énergie)\n"
                              "pour corriger la pièce plutôt qu'un seul point.")
        for i, (t, w) in enumerate((("Sortie", self.a_out), ("Cible", self.a_target), ("De", self.a_lo), ("À", self.a_hi),
                                    ("Bandes", self.a_n), ("Remontée", self.a_boost), ("Positions micro", self.a_pos)), 1):
            al.addWidget(label(t), i, 0); al.addWidget(w, i, 1)
        self.a_prog = QProgressBar(); self.a_prog.setRange(0, 100); self.a_prog.setValue(0)
        self.b_auto = QPushButton("Mesurer et corriger"); self.b_auto.setObjectName("primary")
        al.addWidget(self.a_prog, 8, 0, 1, 2); al.addWidget(self.b_auto, 9, 0, 1, 2)
        al.addWidget(label("La sortie est mise en solo, le bruit rose joue 6 s par position,\npuis les bandes libres sont réglées.", "muted"), 10, 0, 1, 2)
        self.b_target = QPushButton("Cible perso…"); self.b_target.setToolTip("Charger une courbe cible (fréquence  dB par ligne)")
        self.b_csv = QPushButton("Exporter les mesures (CSV)")
        al.addWidget(self.b_target, 11, 0); al.addWidget(self.b_csv, 11, 1)
        side.addWidget(ac)
        lc = card(); ll = QVBoxLayout(lc); ll.setContentsMargins(16, 14, 16, 14)
        ll.addWidget(label("Alignement automatique", "title"))
        ll.addWidget(label("Délais et polarité de chaque sortie mesurés au micro.", "muted"))
        self.b_align = QPushButton("Aligner les haut-parleurs…"); ll.addWidget(self.b_align)
        side.addWidget(lc)
        side.addStretch()
        holder = QWidget(); holder.setLayout(side)
        # le panneau latéral a une largeur fixe : les textes d'aide (non coupés) et les combos au
        # contenu long (nom du périphérique) imposaient sinon leur largeur et débordaient à droite.
        for lb in holder.findChildren(QLabel):
            lb.setWordWrap(True)
        for cb in holder.findChildren(QComboBox):
            cb.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            cb.setMinimumContentsLength(8)
        sc = QScrollArea(); sc.setWidget(holder); sc.setWidgetResizable(True); sc.setFrameShape(QFrame.NoFrame)
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); sc.setFixedWidth(Themed.theme.px(430))
        sc.viewport().setAutoFillBackground(False)
        row.addWidget(sc)
        v.addLayout(row, 1)
        self.t_mode.activated.connect(self._tone)
        self.t_freq.activated.connect(self._tone)
        self.b_rta.toggled.connect(self._rta)
        b_cal.clicked.connect(self._cal)
        self.b_auto.clicked.connect(self._auto)
        self.b_align.clicked.connect(self._align)
        self.a_out.currentIndexChanged.connect(self._out_changed)
        self.a_target.currentIndexChanged.connect(self._out_changed)
        self.b_target.clicked.connect(self._load_target)
        self.b_csv.clicked.connect(self._export_csv)
        self.timer = QTimer(self, interval=100, timeout=self._tick)
        self.sweep_timer = QTimer(self, interval=350, timeout=self._sweep_step); self._sweep_i = 0
        self.b_sweep.toggled.connect(self._sweep)
        self.win.ctl.connectionChanged.connect(self._on_conn)
        self.win.master.changed.connect(lambda db, m: self.gen_lvl.setText(f"{db:+.1f} dB" + (" · coupé" if m else "")))
        self.gen_lvl.setText(f"{self.win.master.db:+.1f} dB")
        self._fill_devices()
        self._auto_state = None
        self.results = load_results()
        if not sd:
            self.b_rta.setEnabled(False); self.b_auto.setEnabled(False); self.b_align.setEnabled(False)
            self.gt.setText("Analyseur indisponible (module sounddevice absent)")

    def _fill_devices(self):
        self.m_dev.clear()
        if not sd:
            return
        default = None
        for i, d in enumerate(sd.query_devices()):
            if d["max_input_channels"] > 0 and sd.query_hostapis(d["hostapi"])["name"] in ("Windows WASAPI", "MME", "Core Audio", "ALSA"):
                self.m_dev.addItem(f"{d['name']} ({sd.query_hostapis(d['hostapi'])['name']})", i)
                if default is None and ("UR22" in d["name"] or "Steinberg" in d["name"]):
                    default = self.m_dev.count() - 1
        if default is not None:
            self.m_dev.setCurrentIndex(default)

    def _sweep(self, on):
        if on:
            self._sweep_i = 0
            self.t_mode.setCurrentIndex(3)                  # Sinus
            self.ctl.tone_active = True
            self.sweep_timer.start(); self.b_sweep.setText("Balayage ■")
        else:
            self.sweep_timer.stop()
            self.ctl.tone_active = False
            self.ctl.write(("tone",), "test_tone", 0, 17)
            self.b_sweep.setText("Balayage ▶")

    def _sweep_step(self):
        self._sweep_i = (self._sweep_i + 1) % len(P.TONE_FREQS)
        self.t_freq.setCurrentIndex(self._sweep_i)
        self.ctl.write(("tone",), "test_tone", 3, self._sweep_i)

    def _tone(self, *_):
        if self.b_sweep.isChecked():                        # un réglage manuel arrête le balayage
            self.b_sweep.setChecked(False)
        self.ctl.tone_active = self.t_mode.currentIndex() != 0
        self.ctl.write(("tone",), "test_tone", self.t_mode.currentIndex(), self.t_freq.currentIndex())

    def _rta(self, on):
        if on:
            try:
                self.an.start(self.m_dev.currentData(), self.m_ch.value() - 1)
            except Exception as e:  # noqa: BLE001
                self.b_rta.setChecked(False)
                self.win.toast("error", f"Micro inaccessible : {e}")
                return
            self.b_rta.setText("Arrêter l'analyseur")
            self.timer.start()
        else:
            self.an.stop(); self.timer.stop()
            self.b_rta.setText("Démarrer l'analyseur")

    def _cal(self):
        fn, _ = QFileDialog.getOpenFileName(self, "Calibration du micro (fréquence  dB par ligne)", "", "Texte (*.txt *.cal *.frd)")
        if fn and self.an:
            pts = []
            for line in Path(fn).read_text(errors="ignore").splitlines():
                parts = line.replace(",", " ").replace(";", " ").split()
                try:
                    pts.append((float(parts[0]), float(parts[1])))
                except (ValueError, IndexError):
                    continue
            if pts:
                a = np.array(pts)
                self.an.cal = (a[:, 0], a[:, 1])
                self.win.toast("ok", f"Calibration chargée ({len(pts)} points)")

    def _load_custom_targets(self):
        d = cibles_dir()
        if not d.exists():
            return
        for f in sorted(d.glob("*.txt")):
            pts = _read_points(f)
            if len(pts) >= 2:
                a = np.array(pts); fp, dbp = a[:, 0], a[:, 1]
                self.targets[f.stem] = lambda ff, fp=fp, dbp=dbp: np.interp(np.log10(ff), np.log10(fp), dbp)

    def _load_target(self):
        fn, _ = QFileDialog.getOpenFileName(self, "Courbe cible (fréquence  dB par ligne)", str(cibles_dir()),
                                            "Texte (*.txt *.csv *.frd)")
        if not fn:
            return
        pts = _read_points(fn)
        if len(pts) < 2:
            self.win.toast("error", "Cible illisible : il faut au moins 2 lignes « fréquence dB »")
            return
        a = np.array(pts); fp, dbp = a[:, 0], a[:, 1]
        name = Path(fn).stem
        self.targets[name] = lambda ff, fp=fp, dbp=dbp: np.interp(np.log10(ff), np.log10(fp), dbp)
        d = cibles_dir(); d.mkdir(parents=True, exist_ok=True)
        (d / f"{name}.txt").write_text("\n".join(f"{x:g} {y:g}" for x, y in pts), encoding="utf-8")
        if self.a_target.findText(name) < 0:
            self.a_target.addItem(name)
        self.a_target.setCurrentText(name)
        self.win.toast("ok", f"Cible « {name} » chargée et ajoutée")

    def _export_csv(self):
        res = load_results()
        if not res:
            self.win.toast("warn", "Aucune mesure enregistrée à exporter")
            return
        import csv
        d = measures_dir(); d.mkdir(parents=True, exist_ok=True)
        fn = d / f"mesures_{time.strftime('%Y-%m-%d_%H-%M')}.csv"
        cols = ["freq_hz"]
        for o in sorted(res):
            cols += [f"Out{o + 1}_mesure_dB", f"Out{o + 1}_corrige_dB", f"Out{o + 1}_cible_dB"]
        with open(fn, "w", newline="", encoding="utf-8") as fp:
            wr = csv.writer(fp); wr.writerow(cols)
            for i, fr in enumerate(R.FREQS):
                row = [f"{fr:.1f}"]
                for o in sorted(res):
                    r = res[o]; row += [f"{r['measured'][i]:.2f}", f"{r['corrected'][i]:.2f}", f"{r['target'][i]:.2f}"]
                wr.writerow(row)
        self.win.toast("ok", f"Mesures exportées : {fn.name}")

    def _cal_spl(self):
        if not (self.an and self.b_rta.isChecked()):
            self.win.toast("warn", "Démarre l'analyseur et joue un signal stable avant de caler le SPL")
            return
        self.spl_offset = self.spl_ref.value() - self.an.level_dbfs()
        self.win.settings.setValue("spl/offset", self.spl_offset)
        self.win.toast("ok", f"SPL calibré (décalage {self.spl_offset:+.1f} dB) — niveau affiché en dB SPL")

    def _out_changed(self, *_):
        o = self.ctl.prog.outputs[self.a_out.currentIndex()]
        self.graph.out = o
        self.graph.others = self.ctl.prog.outputs
        self.graph.target = self.targets[self.a_target.currentText()](R.FREQS)
        res = self.results.get(self.a_out.currentIndex())
        self.graph.overlays = result_overlays(res, Themed.theme) if res else []
        if res:
            self.gt.setText(f"Mesure du {res['date'][8:10]}/{res['date'][5:7]} à {res['date'][11:]} · "
                            f"{res['positions']} position(s) · cible {res['target_name']}")
        elif self.an:
            self.gt.setText("Analyseur temps réel")
        self.graph.update()

    def _tick(self):
        db = self.an.spectrum_db()
        lvl = self.an.level_dbfs()
        self.lvl.setText(f"{lvl + self.spl_offset:.0f} dB SPL" if self.spl_offset is not None else f"Micro {lvl:.0f} dBFS")
        if db is None:
            return
        cf = third_octave_centers()
        vals = []
        for f in cf:
            sel = (self.an.freqs >= f * 2 ** (-1 / 6)) & (self.an.freqs < f * 2 ** (1 / 6))
            vals.append(10 * np.log10((10 ** (db[sel] / 10)).sum() + 1e-20) if sel.any() else -120)
        vals = np.array(vals)
        vals = vals - np.median(vals[(cf > 200) & (cf < 2000)])
        self.graph.rta_freqs, self.graph.rta = cf, np.clip(vals, -24, 24)
        self.graph.update()
        if self._auto_state:
            self._auto_step()
        else:
            self.an.reset() if self.an.n > 40 else None

    # -------------------------------------------------------------- auto-EQ
    def _auto(self):
        if QMessageBox.question(self, "Égalisation automatique",
                                "Le DSP va jouer du bruit rose sur la sortie choisie (les autres sont coupées).\n"
                                "Règle l'ampli à un niveau modéré et place le micro à la position d'écoute.\n\nContinuer ?") != QMessageBox.Yes:
            return
        out = self.a_out.currentIndex()
        o = self.ctl.prog.outputs[out]
        free = [k for k, b in enumerate(o.peq) if b.gain == 120 and b.type == 0] or list(range(7))
        if not self.b_rta.isChecked():
            self.b_rta.setChecked(True)
            if not self.b_rta.isChecked():
                return
        self.ctl.set_solo(out)
        self.ctl.tone_active = True
        self.ctl.write(("tone",), "test_tone", 1, 17)
        self.an.reset()
        self._auto_state = dict(out=out, free=free[: self.a_n.value()], t=0, pos=1, npos=self.a_pos.value(), acc=None)
        self.b_auto.setEnabled(False)

    def _auto_step(self):
        st = self._auto_state
        st["t"] += 1
        done = (st["pos"] - 1) * 75 + st["t"]
        self.a_prog.setValue(min(100, done * 100 // (75 * st["npos"])))
        if st["t"] < 15:
            if st["t"] == 14:
                self.an.reset()          # on jette le début (stabilisation)
            return
        if st["t"] < 75:
            return
        p = 10 ** (self.an.spectrum_db() / 10)
        st["acc"] = p if st["acc"] is None else st["acc"] + p
        if st["pos"] < st["npos"]:
            st["pos"] += 1
            self._auto_state = None                    # pause pendant la question
            self.ctl.write(("tone",), "test_tone", 0, 17)
            QMessageBox.information(self, "Égalisation automatique",
                                    f"Déplace le micro à la position {st['pos']} / {st['npos']}\n"
                                    "(environ 30 à 60 cm autour de la position d'écoute), puis valide.")
            self.ctl.write(("tone",), "test_tone", 1, 17)
            st["t"] = 0
            self.an.reset()
            self._auto_state = st
            return
        self._auto_state = None
        self.ctl.tone_active = False
        self.t_mode.setCurrentIndex(0)
        self.ctl.write(("tone",), "test_tone", 0, 17)
        self.ctl.set_solo(None)
        self.b_auto.setEnabled(True)
        db = 10 * np.log10(st["acc"] / st["npos"] + 1e-20)
        meas = smooth_fraction(self.an.freqs, db, 6)
        o = self.ctl.prog.outputs[st["out"]]
        target = self.targets[self.a_target.currentText()](R.FREQS) + R.mag_db(
            R.xover_response(o.hpf_freq, o.hpf_type, True) * R.xover_response(o.lpf_freq, o.lpf_type, False))
        bands = auto_eq(meas, target, self.a_lo.value(), self.a_hi.value(), len(st["free"]),
                        max_boost=self.a_boost.value())
        sel = (R.FREQS >= self.a_lo.value()) & (R.FREQS <= self.a_hi.value())
        meas_n = meas - np.median((meas - target)[sel])         # mesure recalée sur la cible
        corr = meas_n + sum((R.mag_db(R.rbj("peak", P.idx_to_freq(fi), P.idx_to_q(qi), P.peq_gain_to_db(gi)))
                             for fi, gi, qi in bands), np.zeros_like(meas_n))
        res = dict(out=st["out"], date=time.strftime("%Y-%m-%d %H:%M"), target_name=self.a_target.currentText(),
                   positions=st["npos"], lo=self.a_lo.value(), hi=self.a_hi.value(),
                   measured=[round(float(x), 2) for x in meas_n], corrected=[round(float(x), 2) for x in corr],
                   target=[round(float(x), 2) for x in target])
        self.results[st["out"]] = res
        with contextlib.suppress(OSError):
            save_result(res)
        for k, (fi, gi, qi) in zip(st["free"], bands, strict=True):
            self.ed.peq(st["out"], k, freq=fi, gain=gi, q=qi, type=0, bypass=False)
        self.a_prog.setValue(100)
        self.win.refresh_all()
        self._out_changed()
        pos = f" ({st['npos']} positions moyennées)" if st["npos"] > 1 else ""
        self.win.toast("ok", f"{len(bands)} correction(s) appliquée(s) sur {P.OUT_NAMES[st['out']]}{pos} (Ctrl+Z pour annuler)")

    def _align(self):
        from .align import AlignDialog
        AlignDialog(self).exec()

    def refresh(self):
        for o in range(4):
            self.a_out.setItemText(o, self.win.display_name(4 + o))
        self._out_changed()

    def _stop_signal(self):
        """Coupe le balayage et le générateur (hors mesure auto en cours)."""
        if self._auto_state:
            return
        if self.b_sweep.isChecked():
            self.b_sweep.setChecked(False)              # arrête le balayage et remet le générateur à 0
        elif self.t_mode.currentIndex() != 0:
            self.t_mode.setCurrentIndex(0); self._tone()  # coupe le signal de test

    def _on_conn(self, ok, _info):
        if not ok and self.sweep_timer.isActive():
            self.sweep_timer.stop(); self.b_sweep.setChecked(False)

    def leave(self):
        self._stop_signal()
        if self.an and not self._auto_state:
            self.b_rta.setChecked(False)
