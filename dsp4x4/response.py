"""Calcul des courbes de réponse (amplitude / phase) d'une sortie : PEQ + crossover + gain.

Filtres RBJ (Audio EQ Cookbook) en 48 kHz, identiques en forme à ceux du DSP.
Crossover : Butterworth (BW), Bessel (BL), Linkwitz-Riley (LK) d'ordre 1 à 4.
"""
from __future__ import annotations

import math

import numpy as np

from . import protocol as P
from .model import Output, PeqBand

FS = P.SAMPLE_RATE
FREQS = np.geomspace(20, 20000, 512)
_Z = np.exp(-1j * 2 * np.pi * FREQS / FS)

# Q des cellules biquad pour chaque type de crossover : (ordre, [Q des étages 2e ordre], étage 1er ordre ?)
_XO = {
    1: (1, [], True), 2: (1, [], True),                          # BW-6 / BL-6
    3: (2, [0.7071], False), 4: (2, [0.5773], False), 5: (2, [0.5], False),
    6: (3, [1.0], True), 7: (3, [0.6910], True),
    8: (4, [0.5412, 1.3066], False), 9: (4, [0.5219, 0.8055], False), 10: (4, [0.7071, 0.7071], False),
}
# facteurs de fréquence Bessel (normalisation phase)
_BESSEL_K = {4: [1.0], 7: [1.3226, 1.4524], 9: [1.4192, 1.5912]}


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


def band_response(b: PeqBand):
    if b.bypass:
        return np.ones_like(FREQS, dtype=complex)
    f, q, g = P.idx_to_freq(b.freq), P.idx_to_q(b.q), P.peq_gain_to_db(b.gain)
    kind = ["peak", "lowshelf", "highshelf", "lp", "hp", "ap", "ap"][b.type]
    h = rbj(kind, f, q, g)
    if b.type == 5:          # Allpass 1 : 1er ordre
        k = math.tan(math.pi * f / FS)
        c = (k - 1) / (k + 1)
        h = (c + _Z) / (1 + c * _Z)
    return h


def xover_response(freq_idx: int, typ: int, hp: bool):
    if typ == 0 or typ not in _XO:
        return np.ones_like(FREQS, dtype=complex)
    f0 = P.idx_to_freq(freq_idx)
    order, qs, first = _XO[typ]
    ks = _BESSEL_K.get(typ, [1.0] * (len(qs) + 1))
    h = np.ones_like(FREQS, dtype=complex)
    kind = "hp" if hp else "lp"
    for i, q in enumerate(qs):
        k = ks[i] if i < len(ks) else 1.0
        h *= rbj(kind, f0 / k if hp else f0 * k, q)
    if first:
        h *= _first(f0, hp)
    return h


def output_response(o: Output, include_gain: bool = True):
    """Réponse complexe d'une sortie (sans la matrice)."""
    h = np.ones_like(FREQS, dtype=complex)
    if not o.eq_bypass:
        for b in o.peq:
            h *= band_response(b)
    h *= xover_response(o.hpf_freq, o.hpf_type, True)
    h *= xover_response(o.lpf_freq, o.lpf_type, False)
    if include_gain:
        h *= 10 ** (P.gain_to_db(o.gain) / 20) * (-1 if o.phase else 1)
    if o.delay:
        h *= np.exp(-1j * 2 * np.pi * FREQS * o.delay / FS)
    return h


def mag_db(h):
    return 20 * np.log10(np.maximum(np.abs(h), 1e-9))


def phase_deg(h):
    return np.degrees(np.angle(h))
