"""Mutations du modèle + envoi au DSP, avec gestion des paires stéréo liées."""
from __future__ import annotations

import copy

from dsp4x4.model import Program

from .controller import Controller

PAIRS = {0: 1, 1: 0, 2: 3, 3: 2, 4: 5, 5: 4, 6: 7, 7: 6}
PAIR_NAMES = ["InA + InB", "InC + InD", "Out1 + Out2", "Out3 + Out4"]


def dsp_name(name: str) -> str:
    """Nom compatible DSP : ASCII sans accents, 8 caractères."""
    import unicodedata
    a = unicodedata.normalize("NFKD", name.strip()).encode("ascii", "ignore").decode()
    return a[:8]


class Editor:
    """Point d'entrée unique des modifications faites par l'interface."""

    def __init__(self, ctl: Controller, settings):
        self.ctl = ctl
        self.settings = settings

    @property
    def prog(self) -> Program:
        return self.ctl.prog

    # ----------------------------------------------------------- liaisons
    def linked(self, ch: int) -> bool:
        return bool(self.settings.value(f"link/{min(ch, PAIRS[ch])}", False, type=bool))

    def set_link(self, ch: int, on: bool, copy_now: bool = True) -> None:
        self.settings.setValue(f"link/{min(ch, PAIRS[ch])}", on)
        if on and copy_now:
            self.copy_channel(min(ch, PAIRS[ch]), PAIRS[min(ch, PAIRS[ch])], keep_routing=True)

    def targets(self, ch: int) -> list[int]:
        return [ch, PAIRS[ch]] if self.linked(ch) else [ch]

    def _strip(self, ch: int):
        return self.prog.inputs[ch] if ch < 4 else self.prog.outputs[ch - 4]

    # ------------------------------------------------------------ communs
    def gain(self, ch: int, raw: int) -> None:
        for c in self.targets(ch):
            self._strip(c).gain = raw
            self.ctl.write(("gain", c), "set_gain", c, raw)
        self.ctl.edited("gain")

    def mute(self, ch: int, on: bool) -> None:
        for c in self.targets(ch):
            self._strip(c).mute = on
            self.ctl.write(("mute", c), "set_mute", c, on)
        self.ctl.edited("mute")

    def phase(self, ch: int, on: bool) -> None:          # la phase n'est jamais liée (usage par canal)
        self._strip(ch).phase = on
        self.ctl.write(("phase", ch), "set_phase", ch, on)
        self.ctl.edited("phase")

    def gate(self, ch: int, **kw) -> None:
        for c in self.targets(ch):
            g = self.prog.inputs[c].gate
            for k, v in kw.items():
                setattr(g, k, v)
            self.ctl.write(("gate", c), "set_gate", c, copy.copy(g))
        self.ctl.edited("gate")

    # ----------------------------------------------------------- sorties
    def _outs(self, out: int) -> list[int]:
        return [c - 4 for c in self.targets(out + 4)]

    def peq(self, out: int, band: int, **kw) -> None:
        for o in self._outs(out):
            b = self.prog.outputs[o].peq[band]
            if o != out:
                src = self.prog.outputs[out].peq[band]
                b.gain, b.freq, b.q, b.type, b.bypass = src.gain, src.freq, src.q, src.type, src.bypass
            for k, v in kw.items():
                setattr(b, k, v)
            self.ctl.write(("peq", o, band), "set_peq", o, band, copy.copy(b))
        self.ctl.edited("peq")

    def eq_bypass(self, out: int, on: bool) -> None:
        for o in self._outs(out):
            self.prog.outputs[o].eq_bypass = on
            self.ctl.write(("eqbyp", o), "set_eq_bypass", o, on)
        self.ctl.edited("peq")

    def hpf(self, out: int, freq: int | None = None, typ: int | None = None) -> None:
        for o in self._outs(out):
            c = self.prog.outputs[o]
            if freq is not None: c.hpf_freq = freq
            if typ is not None: c.hpf_type = typ
            self.ctl.write(("hpf", o), "set_hpf", o, c.hpf_freq, c.hpf_type)
        self.ctl.edited("xover")

    def lpf(self, out: int, freq: int | None = None, typ: int | None = None) -> None:
        for o in self._outs(out):
            c = self.prog.outputs[o]
            if freq is not None: c.lpf_freq = freq
            if typ is not None: c.lpf_type = typ
            self.ctl.write(("lpf", o), "set_lpf", o, c.lpf_freq, c.lpf_type)
        self.ctl.edited("xover")

    def comp(self, out: int, **kw) -> None:
        for o in self._outs(out):
            cp = self.prog.outputs[o].comp
            for k, v in kw.items():
                setattr(cp, k, v)
            self.ctl.write(("comp", o), "set_comp", o, copy.copy(cp))
        self.ctl.edited("comp")

    def delay(self, out: int, samples: int, linked: bool = False) -> None:
        outs = self._outs(out) if linked else [out]
        for o in outs:
            self.prog.outputs[o].delay = samples
            self.ctl.write(("delay", 4 + o), "set_delay", 4 + o, samples)
        self.ctl.edited("delay")

    def matrix(self, out: int, mask: int) -> None:
        self.prog.outputs[out].matrix = mask
        self.ctl.write(("matrix", out), "set_matrix", out, mask)
        self.ctl.edited("matrix")

    def rename(self, ch: int, name: str) -> None:
        """Nom gardé dans le DSP : 8 caractères ASCII (accents retirés)."""
        n = dsp_name(name)
        if self._strip(ch).name == n:
            return
        self._strip(ch).name = n
        self.ctl.write(("name", ch), "set_channel_name", ch, n)
        self.ctl.edited("name")

    def delay_unit(self, unit: int) -> None:
        self.prog.delay_unit = unit
        self.ctl.write(("dunit",), "set_delay_unit", unit)
        self.ctl.edited("delay_unit")

    # ------------------------------------------------------------- copie
    def copy_channel(self, src: int, dst: int, keep_routing: bool = True) -> None:
        if (src < 4) != (dst < 4):
            return
        p = self.prog.clone()
        if src < 4:
            s, d = p.inputs[src], p.inputs[dst]
            d.gate, d.gain, d.mute = copy.deepcopy(s.gate), s.gain, s.mute
        else:
            s, d = p.outputs[src - 4], p.outputs[dst - 4]
            for f in ("hpf_freq", "hpf_type", "lpf_freq", "lpf_type", "eq_bypass", "gain", "mute"):
                setattr(d, f, getattr(s, f))
            d.peq = copy.deepcopy(s.peq); d.comp = copy.deepcopy(s.comp)
            if not keep_routing:
                d.matrix = s.matrix
        self.ctl.apply_program(p)
