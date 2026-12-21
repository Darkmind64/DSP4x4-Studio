"""Alignement automatique des sorties (délais + polarité) par mesure au micro.

Mode « balayage » : la carte son du PC envoie un balayage sinusoïdal dans une entrée du DSP. Chaque sortie
est jouée seule et le micro enregistre en même temps (lecture/enregistrement synchrones) : la déconvolution donne
la réponse impulsionnelle, donc l'instant d'arrivée et la polarité de chaque haut-parleur. La latence de la carte
son est la même pour toutes les mesures : seules les différences comptent.

Mode « sans câble » : le DSP joue son bruit rose sur deux sorties à la fois. L'autocorrélation du signal du
micro présente un pic secondaire au décalage entre les deux arrivées ; un second passage avec un délai connu
ajouté à l'une des sorties indique laquelle arrive en retard. Utile entre deux enceintes de même bande.
"""
from __future__ import annotations

import threading

import numpy as np
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QHeaderView, QDialogButtonBox, QGridLayout, QHBoxLayout, QLabel,
                               QMessageBox, QProgressBar, QPushButton, QSpinBox, QTableWidget, QTableWidgetItem,
                               QVBoxLayout)

from dsp4x4 import protocol as P

FS = 48000


# ============================================================ traitement du signal (testable hors ligne)
def log_sweep(f1=20.0, f2=20000.0, T=2.0, fs=FS, amp=0.3) -> np.ndarray:
    t = np.arange(int(T * fs)) / fs
    K = T / np.log(f2 / f1)
    x = np.sin(2 * np.pi * f1 * K * (np.exp(t / K) - 1))
    n = int(0.02 * fs)
    w = np.ones_like(x); w[:n] = np.sin(np.linspace(0, np.pi / 2, n)) ** 2; w[-n:] = w[:n][::-1]
    return (amp * x * w).astype(np.float32)


def _next_pow2(n):
    return 1 << (int(n) - 1).bit_length()


def impulse_response(rec: np.ndarray, ref: np.ndarray, fs=FS, band=(30.0, 18000.0)) -> np.ndarray:
    """Déconvolution régularisée : rec = ref ∗ h  →  h (indice 0 = même instant que le début de ref)."""
    n = _next_pow2(len(rec) + len(ref))
    R, X = np.fft.rfft(rec, n), np.fft.rfft(ref, n)
    f = np.fft.rfftfreq(n, 1 / fs)
    mag2 = np.abs(X) ** 2
    H = R * np.conj(X) / (mag2 + 1e-3 * mag2.max())
    H[(f < band[0]) | (f > band[1])] = 0
    return np.fft.irfft(H, n)[: len(rec)]


def envelope(x: np.ndarray) -> np.ndarray:
    n = len(x)
    X = np.fft.fft(x)
    h = np.zeros(n); h[0] = 1
    if n % 2 == 0:
        h[n // 2] = 1; h[1:n // 2] = 2
    else:
        h[1:(n + 1) // 2] = 2
    return np.abs(np.fft.ifft(X * h))


def arrival(h: np.ndarray, fs=FS, max_s=0.5) -> tuple[float, int, float]:
    """Instant d'arrivée du son direct (s), polarité (+1/-1), rapport crête/bruit (dB)."""
    h = h[: int(max_s * fs)]
    env = envelope(h)
    pk = float(env.max()) or 1e-12
    first = int(np.argmax(env >= 0.5 * pk))                  # premier front (évite une réflexion plus forte)
    lo, hi = first, min(len(h), first + int(0.002 * fs))
    i = lo + int(np.argmax(env[lo:hi]))
    # polarité : signe de l'échantillon le plus fort autour du front
    w = h[max(0, i - int(0.0005 * fs)): i + int(0.0005 * fs) + 1]
    pol = 1 if w[np.argmax(np.abs(w))] >= 0 else -1
    # interpolation parabolique de la crête d'enveloppe
    if 0 < i < len(env) - 1:
        a, b, c = env[i - 1], env[i], env[i + 1]
        d = 0.5 * (a - c) / (a - 2 * b + c) if (a - 2 * b + c) != 0 else 0.0
    else:
        d = 0.0
    noise = np.median(env[int(0.6 * len(env)):]) + 1e-12 if len(env) > 10 else 1e-12
    return (i + d) / fs, pol, 20 * np.log10(pk / noise)


def autocorr_peak(sig: np.ndarray, fs=FS, band=(80.0, 4000.0), min_ms=0.4, max_ms=30.0) -> tuple[float, float]:
    """Pic secondaire de l'autocorrélation (bande limitée) : (décalage ms, valeur normalisée signée)."""
    n = _next_pow2(2 * len(sig))
    S = np.fft.rfft(sig - sig.mean(), n)
    f = np.fft.rfftfreq(n, 1 / fs)
    S[(f < band[0]) | (f > band[1])] = 0
    r = np.fft.irfft(np.abs(S) ** 2, n)
    r = r / (r[0] or 1)
    a, b = int(min_ms * fs / 1000), int(max_ms * fs / 1000)
    seg = r[a:b]
    # le lobe principal décroît : on cherche le plus fort extremum local en valeur absolue
    k = int(np.argmax(np.abs(seg)))
    return (a + k) * 1000 / fs, float(seg[k])


def plan_delays(arrivals: dict[int, float], current: dict[int, int]) -> dict[int, int]:
    """Délais (échantillons) pour que toutes les sorties arrivent en même temps que la plus tardive."""
    latest = max(arrivals.values())
    out = {}
    for o, t in arrivals.items():
        add = int(round((latest - t) * P.SAMPLE_RATE))
        out[o] = int(np.clip(current.get(o, 0) + add, 0, P.DELAY_MAX))
    # on retire le délai commun inutile
    m = min(out.values())
    return {o: v - m for o, v in out.items()}


# ================================================================================= dialogue
class AlignDialog(QDialog):
    def __init__(self, page):
        super().__init__(page)
        self.page, self.ctl, self.ed = page, page.ctl, page.ed
        self.setWindowTitle("Alignement automatique des haut-parleurs")
        self.resize(720, 560)
        v = QVBoxLayout(self)
        g = QGridLayout(); v.addLayout(g)
        self.mode = QComboBox(); self.mode.addItems(["Balayage (câble carte son → entrée du DSP)", "Sans câble (bruit rose du DSP, 2 sorties)"])
        g.addWidget(QLabel("Méthode"), 0, 0); g.addWidget(self.mode, 0, 1, 1, 3)
        self.pc_out = QComboBox(); self.pc_out_ch = QSpinBox(); self.pc_out_ch.setRange(1, 8)
        g.addWidget(QLabel("Sortie carte son"), 1, 0); g.addWidget(self.pc_out, 1, 1); g.addWidget(QLabel("canal"), 1, 2); g.addWidget(self.pc_out_ch, 1, 3)
        self.outs = []
        h = QHBoxLayout()
        for o in range(4):
            c = QCheckBox(page.win.display_name(4 + o)); c.setChecked(True); self.outs.append(c); h.addWidget(c)
        g.addWidget(QLabel("Sorties"), 2, 0); g.addLayout(h, 2, 1, 1, 3)
        self.info = QLabel(); self.info.setWordWrap(True); self.info.setObjectName("muted"); v.addWidget(self.info)
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["Sortie", "Arrivée", "Polarité", "Qualité", "Délai proposé", "Appliquer"])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        v.addWidget(self.table, 1)
        self.prog = QProgressBar(); v.addWidget(self.prog)
        bb = QHBoxLayout(); v.addLayout(bb)
        self.b_run = QPushButton("Mesurer"); self.b_run.setObjectName("primary")
        self.b_apply = QPushButton("Appliquer"); self.b_apply.setEnabled(False)
        b_close = QPushButton("Fermer")
        bb.addStretch(); bb.addWidget(self.b_run); bb.addWidget(self.b_apply); bb.addWidget(b_close)
        self.b_run.clicked.connect(self.run)
        self.b_apply.clicked.connect(self.apply)
        b_close.clicked.connect(self.close)
        self.mode.currentIndexChanged.connect(self._mode)
        self._fill_out_devices()
        self._mode()
        self.results: dict[int, dict] = {}
        self.steps = []
        self._worker = None
        self.timer = QTimer(self, interval=60, timeout=self._poll)

    # ------------------------------------------------------------------ ui
    def _fill_out_devices(self):
        sd = self.page.sd
        if not sd:
            return
        for i, d in enumerate(sd.query_devices()):
            api = sd.query_hostapis(d["hostapi"])["name"]
            if d["max_output_channels"] > 0 and api in ("Windows WASAPI", "MME", "Core Audio", "ALSA"):
                self.pc_out.addItem(f"{d['name']} ({api})", i)

    def _mode(self, *_):
        sweep = self.mode.currentIndex() == 0
        self.pc_out.setEnabled(sweep); self.pc_out_ch.setEnabled(sweep)
        if sweep:
            self.info.setText("Relie une sortie de la carte son à une entrée du DSP routée vers les sorties choisies. "
                              "Chaque sortie joue un balayage de 2 s seule ; le micro reste à la position d'écoute. "
                              "Volume de l'ampli modéré.")
        else:
            self.info.setText("Coche exactement deux sorties (ex. Sat G + Sub). Le DSP joue du bruit rose sur les deux, "
                              "deux fois (la seconde avec 3 ms de délai ajouté) : on en déduit l'écart et la polarité. "
                              "Méthode approximative, idéale entre deux enceintes qui se recouvrent en fréquence.")

    def _chosen(self):
        return [o for o, c in enumerate(self.outs) if c.isChecked()]

    # ------------------------------------------------------------ séquence
    def run(self):
        outs = self._chosen()
        sd = self.page.sd
        if not sd:
            QMessageBox.warning(self, "Alignement", "Module audio indisponible."); return
        sweep = self.mode.currentIndex() == 0
        if (sweep and len(outs) < 2) or (not sweep and len(outs) != 2):
            QMessageBox.information(self, "Alignement", "Choisis au moins deux sorties (exactement deux sans câble).")
            return
        if self.page.b_rta.isChecked():
            self.page.b_rta.setChecked(False)
        self.results = {}
        self.table.setRowCount(0)
        self.b_run.setEnabled(False); self.b_apply.setEnabled(False)
        mic_dev, mic_ch = self.page.m_dev.currentData(), self.page.m_ch.value() - 1
        self.steps = []
        if sweep:
            ref = log_sweep()
            out_dev, out_ch = self.pc_out.currentData(), self.pc_out_ch.value() - 1
            for o in outs:
                self.steps.append(("solo", o))
                self.steps.append(("audio", o, lambda o=o: self._sweep_once(sd, ref, out_dev, out_ch, mic_dev, mic_ch)))
        else:
            a, b = outs
            self.saved_delay = self.ctl.prog.outputs[b].delay
            self.steps += [("solo", (a, b)), ("tone", 1),
                           ("audio", "d0", lambda: self._rec(sd, mic_dev, mic_ch, 4.0)),
                           ("delay", b, min(P.DELAY_MAX, self.saved_delay + P.ms_to_samples(3.0))),
                           ("audio", "d3", lambda: self._rec(sd, mic_dev, mic_ch, 4.0)),
                           ("delay", b, self.saved_delay), ("tone", 0)]
        self.steps.append(("end",))
        self.total = len(self.steps)
        self.prog.setRange(0, self.total); self.prog.setValue(0)
        self.timer.start()

    @staticmethod
    def _sweep_once(sd, ref, out_dev, out_ch, mic_dev, mic_ch):
        play = np.zeros((len(ref) + int(0.8 * FS), out_ch + 1), np.float32)
        play[: len(ref), out_ch] = ref
        rec = sd.playrec(play, samplerate=FS, device=(mic_dev, out_dev), input_mapping=[mic_ch + 1],
                         output_mapping=list(range(1, out_ch + 2)), blocking=True)
        return impulse_response(rec[:, 0].astype(np.float64), ref.astype(np.float64))

    @staticmethod
    def _rec(sd, mic_dev, mic_ch, secs):
        import time
        time.sleep(1.0)                       # stabilisation du bruit
        r = sd.rec(int(secs * FS), samplerate=FS, device=mic_dev, channels=mic_ch + 1, blocking=True)
        return r[:, mic_ch].astype(np.float64)

    def _poll(self):
        if self._worker is not None:
            if self._worker.is_alive():
                return
            tag, res = self._worker.tag, self._worker.res
            self._worker = None
            if isinstance(res, Exception):
                self._abort(f"Erreur audio : {res}")
                return
            self.results[tag] = res
        if not self.steps:
            return
        st = self.steps.pop(0)
        self.prog.setValue(self.total - len(self.steps))
        kind = st[0]
        if kind == "solo":
            self.ctl.set_solo(st[1])
        elif kind == "tone":
            self.ctl.tone_active = bool(st[1])
            self.ctl.write(("tone",), "test_tone", st[1], 17)
        elif kind == "delay":
            self.ed.delay(st[1], st[2])
        elif kind == "audio":
            th = threading.Thread(target=self._wrap, args=(st[2],), daemon=True)
            th.tag, th.res = st[1], None
            self._worker = th
            th.start()
        elif kind == "end":
            self.timer.stop()
            self._finish()

    def _wrap(self, fn):
        import time
        th = threading.current_thread()
        time.sleep(0.3)                               # laisse passer les écritures USB (solo, tonalité)
        try:
            th.res = fn()
        except Exception as e:      # noqa: BLE001
            th.res = e

    def _restore(self):
        self.ctl.set_solo(None)
        if self.ctl.tone_active:
            self.ctl.tone_active = False
            self.ctl.write(("tone",), "test_tone", 0, 17)

    def _abort(self, msg):
        self.timer.stop(); self.steps = []
        if self.mode.currentIndex() == 1 and hasattr(self, "saved_delay"):
            b = self._chosen()[1]
            self.ed.delay(b, self.saved_delay)
        self._restore()
        self.b_run.setEnabled(True)
        QMessageBox.warning(self, "Alignement", msg)

    def _finish(self):
        self._restore()
        self.b_run.setEnabled(True)
        prog = self.ctl.prog
        cur = {o: prog.outputs[o].delay for o in self._chosen()}
        rows = []
        if self.mode.currentIndex() == 0:
            arr, pol, q = {}, {}, {}
            for o in self._chosen():
                t, p, snr = arrival(self.results[o])
                arr[o], pol[o], q[o] = t, p, snr
            new = plan_delays(arr, cur)
            ref = self._chosen()[0]
            for o in self._chosen():
                flip = pol[o] != pol[ref]
                rows.append((o, f"{arr[o] * 1000:.2f} ms", "inversée" if pol[o] < 0 else "normale", f"{q[o]:.0f} dB", new[o], flip))
        else:
            a, b = self._chosen()
            d0, v0 = autocorr_peak(self.results["d0"])
            d3, _ = autocorr_peak(self.results["d3"])
            # si b arrive déjà après a, le délai ajouté augmente l'écart ; sinon il le réduit
            b_late = d3 > d0
            gap = P.ms_to_samples(d0)
            na, nb = cur[a], cur[b]
            if b_late:
                na += gap
            else:
                nb += gap
            m = min(na, nb); na, nb = na - m, nb - m
            flip = v0 < 0
            rows.append((a, "référence", "—", f"{abs(v0):.2f}", na, False))
            rows.append((b, f"{'+' if b_late else '−'}{d0:.2f} ms", "opposée" if flip else "identique", f"{abs(v0):.2f}", nb, flip))
        self.rows = rows
        self.table.setRowCount(len(rows))
        for r, (o, t, pol, q, d, flip) in enumerate(rows):
            vals = [self.page.win.display_name(4 + o), t, pol, q, f"{P.samples_to_ms(d):.2f} ms  ({P.ms_to_meters(P.samples_to_ms(d)):.2f} m)"]
            for c, val in enumerate(vals):
                self.table.setItem(r, c, QTableWidgetItem(val))
            cb = QCheckBox("délai" + (" + inverser phase" if flip else "")); cb.setChecked(True)
            self.table.setCellWidget(r, 5, cb)
        self.table.resizeColumnsToContents()
        self.b_apply.setEnabled(True)

    def apply(self):
        for r, (o, _t, _p, _q, d, flip) in enumerate(self.rows):
            cb = self.table.cellWidget(r, 5)
            if cb and cb.isChecked():
                self.ed.delay(o, int(d))
                if flip:
                    self.ed.phase(4 + o, not self.ctl.prog.outputs[o].phase)
        self.page.win.refresh_all()
        self.page.win.toast("ok", "Alignement appliqué (Ctrl+Z pour annuler)")
        self.b_apply.setEnabled(False)
