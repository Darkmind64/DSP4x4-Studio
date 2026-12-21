"""Calcul des courbes de réponse (amplitude / phase) d'une sortie : PEQ + crossover + gain.

Filtres RBJ (Audio EQ Cookbook) en 48 kHz, identiques en forme à ceux du DSP.
Crossover : Butterworth (BW), Bessel (BL), Linkwitz-Riley (LK) d'ordre 1 à 4.
"""
from __future__ import annotations

import math
from functools import lru_cache

import numpy as np

from . import protocol as P
from .model import Output, PeqBand

FS = P.SAMPLE_RATE
FREQS = np.geomspace(20, 20000, 512)
_Z = np.exp(-1j * 2 * np.pi * FREQS / FS)

# Étages de chaque type de crossover : ("2", Q, k) = cellule du 2e ordre, ("1", k) = cellule du 1er ordre.
# k = facteur de fréquence de la cellule (passe-bas : f0·k, passe-haut : f0/k).
# Bessel normalisés à −3 dB à la fréquence de coupure (comme les processeurs DSP courants).
_XO = {
    1: [("1", 1.0)],                                                   # BW-6
    2: [("1", 1.0)],                                                   # BL-6 (1er ordre : identique)
    3: [("2", 0.70711, 1.0)],                                          # BW-12
    4: [("2", 0.57735, 1.27201)],                                      # BL-12
    5: [("2", 0.5, 1.0)],                                              # LK-12
    6: [("2", 1.0, 1.0), ("1", 1.0)],                                  # BW-18
    7: [("2", 0.69105, 1.44761), ("1", 1.32267)],                      # BL-18
    8: [("2", 0.54120, 1.0), ("2", 1.30656, 1.0)],                     # BW-24
    9: [("2", 0.52193, 1.43017), ("2", 0.80554, 1.60391)],             # BL-24
    10: [("2", 0.70711, 1.0), ("2", 0.70711, 1.0)],                    # LK-24
}

def _biquad(b, a):
    z1, z2 = _Z, _Z ** 2
    return (b[0] + b[1] * z1 + b[2] * z2) / (a[0] + a[1] * z1 + a[2] * z2)


def _first(f0, hp):
    k = math.tan(math.pi * f0 / FS)
    if hp:
        b, a = [1 / (1 + k), -1 / (1 + k), 0], [1, (k - 1) / (k + 1), 0]
    else:
        b, a = [k / (1 + k), k / (1 + k), 0], [1, (k - 1) / (k + 1), 0]
    return _biquad(b, a)


def rbj(kind: str, f0: float, q: float, gain_db: float = 0.0):
    A = 10 ** (gain_db / 40)
    w0 = 2 * math.pi * min(f0, FS * 0.49) / FS
    cw, sw = math.cos(w0), math.sin(w0)
    al = sw / (2 * q)
    if kind == "peak":
        b = [1 + al * A, -2 * cw, 1 - al * A]; a = [1 + al / A, -2 * cw, 1 - al / A]
    elif kind in ("lowshelf", "highshelf"):
        sa = 2 * math.sqrt(A) * al
        if kind == "lowshelf":
            b = [A * ((A + 1) - (A - 1) * cw + sa), 2 * A * ((A - 1) - (A + 1) * cw), A * ((A + 1) - (A - 1) * cw - sa)]
            a = [(A + 1) + (A - 1) * cw + sa, -2 * ((A - 1) + (A + 1) * cw), (A + 1) + (A - 1) * cw - sa]
        else:
            b = [A * ((A + 1) + (A - 1) * cw + sa), -2 * A * ((A - 1) + (A + 1) * cw), A * ((A + 1) + (A - 1) * cw - sa)]
            a = [(A + 1) - (A - 1) * cw + sa, 2 * ((A - 1) - (A + 1) * cw), (A + 1) - (A - 1) * cw - sa]
    elif kind == "lp":
        b = [(1 - cw) / 2, 1 - cw, (1 - cw) / 2]; a = [1 + al, -2 * cw, 1 - al]
    elif kind == "hp":
        b = [(1 + cw) / 2, -(1 + cw), (1 + cw) / 2]; a = [1 + al, -2 * cw, 1 - al]
    elif kind == "ap":
        b = [1 - al, -2 * cw, 1 + al]; a = [1 + al, -2 * cw, 1 - al]
    else:
        return np.ones_like(FREQS, dtype=complex)
    return _biquad(b, a)


def _frozen(h):
    h.setflags(write=False)
    return h


@lru_cache(maxsize=4096)
def _band(freq: int, q: int, gain: int, typ: int, bypass: bool):
    if bypass:
        return _frozen(np.ones_like(FREQS, dtype=complex))
    f, qq, g = P.idx_to_freq(freq), P.idx_to_q(q), P.peq_gain_to_db(gain)
    if typ == 5:             # Allpass 1 : 1er ordre
        k = math.tan(math.pi * f / FS)
        c = (k - 1) / (k + 1)
        return _frozen((c + _Z) / (1 + c * _Z))
    kind = ["peak", "lowshelf", "highshelf", "lp", "hp", "ap", "ap"][typ]
    return _frozen(rbj(kind, f, qq, g))


def band_response(b: PeqBand):
    """Réponse d'une bande (tableau en lecture seule, mis en cache)."""
    return _band(b.freq, b.q, b.gain, b.type, bool(b.bypass))


@lru_cache(maxsize=1024)
def _xover(freq_idx: int, typ: int, hp: bool):
    h = np.ones_like(FREQS, dtype=complex)
    if typ in _XO:
        f0 = P.idx_to_freq(freq_idx)
        for st in _XO[typ]:
            k = st[-1]
            fc = f0 / k if hp else f0 * k
            h = h * (_first(fc, hp) if st[0] == "1" else rbj("hp" if hp else "lp", fc, st[1]))
    return _frozen(h)


def xover_response(freq_idx: int, typ: int, hp: bool):
    """Réponse d'un filtre de crossover (tableau en lecture seule, mis en cache)."""
    return _xover(int(freq_idx), int(typ), bool(hp))


def _out_key(o: Output, include_gain: bool):
    return (tuple((b.freq, b.q, b.gain, b.type, bool(b.bypass)) for b in o.peq), bool(o.eq_bypass), o.hpf_freq, o.hpf_type,
            o.lpf_freq, o.lpf_type, o.gain if include_gain else None, bool(o.phase) if include_gain else None, o.delay)


@lru_cache(maxsize=256)
def _output(key):
    peq, eq_byp, hpf_f, hpf_t, lpf_f, lpf_t, gain, phase, delay = key
    h = np.ones_like(FREQS, dtype=complex)
    if not eq_byp:
        for b in peq:
            h = h * _band(*b)
    h = h * _xover(hpf_f, hpf_t, True) * _xover(lpf_f, lpf_t, False)
    if gain is not None:
        h = h * (10 ** (P.gain_to_db(gain) / 20) * (-1 if phase else 1))
    if delay:
        h = h * np.exp(-1j * 2 * np.pi * FREQS * delay / FS)
    return _frozen(h)


def output_response(o: Output, include_gain: bool = True):
    """Réponse complexe d'une sortie (sans la matrice). Mise en cache selon l'état de la sortie :
    le graphe redessine souvent les mêmes courbes (survol, vumètres, autres sorties)."""
    return _output(_out_key(o, include_gain))


def mag_db(h):
    return 20 * np.log10(np.maximum(np.abs(h), 1e-9))


def phase_deg(h):
    return np.degrees(np.angle(h))
