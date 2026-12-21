"""Tests hors matériel : DSP simulé (même interface que dsp4x4.DSP4x4)."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QSettings as _QS
import tempfile as _tf
_QS.setDefaultFormat(_QS.IniFormat)                       # réglages de test isolés : ne touche pas
_QS.setPath(_QS.IniFormat, _QS.UserScope, _tf.mkdtemp())   # aux réglages réels de l'utilisateur
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QSettings
app = QApplication.instance() or QApplication([])

import dsp4x4.protocol as P
from dsp4x4.model import Program
import studio.controller as C


class FakeDSP:
    def __init__(self):
        self.prog = Program(); self.calls = []; self.connected_ = False; self.ident = "4x4MINI V010"
        self.stored = {}
    @staticmethod
    def present(): return True
    @property
    def connected(self): return self.connected_
    def open(self): self.connected_ = True; return self.ident
    def close(self): self.connected_ = False
    def read_program(self): return Program.from_dump(self.prog.to_dump())
    def read_dump(self): return self.prog.to_dump()
    def preset_names(self): return ["Default Preset"] * 30
    def current_preset(self): return 0
    def meters(self): time.sleep(0.005); return [-20.0] * 8
    def peek_stored(self, slots):
        out = {}
        for s in slots:
            p = Program.from_dump(self.stored[s][1]) if s in self.stored else Program()
            out[s] = p
        return out
    def __getattr__(self, name):
        if name.startswith("set_") or name in ("store", "test_tone", "copy_channel"):
            def f(*a):
                self.calls.append((name, a))
                if name == "set_gain": self._strip(a[0]).gain = a[1]
                if name == "set_mute": self._strip(a[0]).mute = a[1]
                if name == "set_peq": self.prog.outputs[a[0]].peq[a[1]] = a[2]
                if name == "set_hpf": o = self.prog.outputs[a[0]]; o.hpf_freq, o.hpf_type = a[1], a[2]
                if name == "store": self.stored[a[0]] = (a[1], self.prog.to_dump())
            return f
        raise AttributeError(name)
    def _strip(self, ch): return self.prog.inputs[ch] if ch < 4 else self.prog.outputs[ch - 4]


def pump(ms=300):
    end = time.monotonic() + ms / 1000
    while time.monotonic() < end:
        app.processEvents(); time.sleep(0.005)


fake = FakeDSP()
C.DSP4x4 = lambda: fake
C.DSP4x4.present = staticmethod(lambda: True)
ctl = C.Controller(); ctl.start()
pump(2600)
assert fake.connected_, "connexion simulée"
from studio.edit import Editor
s = QSettings("AAMI-test", "DSP4x4 Studio tests"); s.clear()
ed = Editor(ctl, s)
ok = 0

# 1. écriture coalescée + édition
for v in range(250, 270):
    ed.gain(4, v)
pump(300)
gains = [c for c in fake.calls if c[0] == "set_gain"]
assert fake.prog.outputs[0].gain == 269 and len(gains) <= 3, gains; ok += 1

# 2. store après réglage : le réglage part avant l'enregistrement
ed.gain(5, 200); ctl.store(3, "TEST")
pump(400)
assert fake.stored[3][0] == "TEST" and Program.from_dump(fake.stored[3][1]).outputs[1].gain == 200; ok += 1

# 3. undo / redo
pump(700)
before = ctl.prog.outputs[0].peq[2].gain
ed.peq(0, 2, gain=150); pump(700)
ctl.undo(); pump(300)
assert ctl.prog.outputs[0].peq[2].gain == before and fake.prog.outputs[0].peq[2].gain == before; ok += 1
ctl.redo(); pump(300)
assert fake.prog.outputs[0].peq[2].gain == 150; ok += 1

# 4. apply_program pendant une édition non encore validée : l'historique reste dans l'ordre
ed.gain(6, 100)                       # édition « en cours » (timer non écoulé)
p2 = ctl.prog.clone(); p2.outputs[3].gain = 50
ctl.apply_program(p2); pump(300)
ctl.undo(); pump(300)
assert ctl.prog.outputs[3].gain != 50 and ctl.prog.outputs[2].gain == 100, (ctl.prog.outputs[3].gain, ctl.prog.outputs[2].gain); ok += 1
ctl.undo(); pump(300)
assert ctl.prog.outputs[2].gain != 100; ok += 1

# 5. liaison stéréo
ed.set_link(4, True); pump(300)
ed.hpf(0, freq=60, typ=10); pump(300)
assert fake.prog.outputs[1].hpf_freq == 60 and fake.prog.outputs[1].hpf_type == 10; ok += 1
ed.set_link(4, False)

# 6. solo puis fin de solo : mutes restaurés
ed.mute(7, True); pump(200)
ctl.set_solo(0); pump(200)
assert [o.mute for o in fake.prog.outputs] == [False, True, True, True]; ok += 1
ctl.set_solo(None); pump(200)
assert [o.mute for o in fake.prog.outputs] == [False, False, False, True]; ok += 1

# 7. volume général : décalage commun + mute général qui restaure les mutes individuels
from studio.integrations import Master
m = Master(ed, s)
g0 = [P.gain_to_db(o.gain) for o in ctl.prog.outputs]
m.nudge(-3); pump(200)
g1 = [P.gain_to_db(o.gain) for o in fake.prog.outputs]
assert all(abs((b - a) + 3) < 0.11 for a, b in zip(g0, g1)), (g0, g1); ok += 1
m.set_mute(True); pump(200); m.set_mute(False); pump(200)
assert [o.mute for o in fake.prog.outputs] == [False, False, False, True]; ok += 1

# 8. conversions
for db in (-60, -45.5, -20, -6.3, 0, 12):
    assert abs(P.gain_to_db(P.db_to_gain(db)) - db) < 0.06, db
for f in (20, 80, 1000, 20000):
    assert abs(P.idx_to_freq(P.freq_to_idx(f)) / f - 1) < 0.012
assert P.build([0x40])[:10] == bytes([0, 0x10, 2, 0, 1, 1, 0x40, 0x10, 3, 0x41]); ok += 1
assert P.parse(bytes([0x10, 2, 1, 0, 1, 1, 0x10, 3, 0]).ljust(64, b"\0")) == b"\x01"; ok += 1

# 9. dump : aller-retour, .prs, JSON
p = ctl.prog.clone(); p.outputs[2].peq[6].bypass = True; p.inputs[3].mute = True; p.outputs[1].comp.ratio = 15
d = p.to_dump(); q = Program.from_dump(d)
assert q.to_dump() == d and q.outputs[2].peq[6].bypass and q.inputs[3].mute and q.outputs[1].comp.ratio == 15; ok += 1
assert Program.from_json(p.to_json()).to_dump() == d; ok += 1
assert Program.from_prs(p.to_prs()).to_dump()[2:420] == d[2:420]; ok += 1

# 10. courbes : cache en lecture seule, Bessel à -3 dB, cache invalidé par un changement
import numpy as np
from dsp4x4 import response as R
o = p.outputs[0]; h1 = R.output_response(o)
assert R.output_response(o) is h1 and not h1.flags.writeable; ok += 1
o.peq[0].gain = 150; assert R.output_response(o) is not h1; ok += 1
fi = P.freq_to_idx(500); fa = P.idx_to_freq(fi)
for t in (4, 7, 9):
    for hp in (True, False):
        assert abs(np.interp(fa, R.FREQS, R.mag_db(R.xover_response(fi, t, hp))) + 3.01) < 0.05, (t, hp)
ok += 1

# 11. alignement : réponse impulsionnelle, arrivée, polarité, délais
from studio import align
ref = align.log_sweep(T=1.0)
for d_ms, pol in ((4.0, 1), (7.5, -1)):
    h = np.zeros(2400); h[int(d_ms * 48)] = pol; h[int(d_ms * 48) + 200] = 0.3 * pol
    rec = np.pad(np.convolve(ref, h), (0, 9600))
    t, pp, snr = align.arrival(align.impulse_response(rec, ref))
    assert abs(t * 1000 - d_ms) < 0.05 and pp == pol and snr > 40, (t, pp, snr)
ok += 1
assert align.plan_delays({0: 0.004, 1: 0.0075}, {0: 0, 1: 0}) == {0: 168, 1: 0}; ok += 1
noise = np.random.default_rng(0).normal(0, 1, 96000); y = noise.copy(); y[144:] -= 0.8 * noise[:-144]
lag, val = align.autocorr_peak(y); assert abs(lag - 3.0) < 0.05 and val < 0; ok += 1

# 12. vumètres : niveau 24 bits (octet fort), 0 dB = écrêtage, limiteurs, saturation entrée
fr = P.parse_meters(bytes([0x40]) + bytes([0x21, 0x01, 0x4a]) + bytes([0x02, 0x00, 0x8f]) + b"\xff\xff\xff" * 6
                    + bytes([0x05, 0x01, 0x01]))
assert fr.raw[0] == 0x01214a == 74058 and abs(fr[0]) < 0.01 and fr.raw[1] == 0x028f and fr[2] == -120.0
assert fr.limit == 5 and fr.flag26 == 1 and fr.in_clip; ok += 1
from studio.integrations import ClipWatch
cw = ClipWatch(-1.0); got = []; lim = []
cw.alert.connect(lambda ch, lv: got.append(ch)); cw.limitChanged.connect(lim.append)
cw.feed(fr); assert got == [0] and lim == [5]; ok += 1

from studio.integrations import SignalWatch
sw = SignalWatch(off_delay=0.0); sig = []; sw.changed.connect(sig.append)
sw.feed(fr); fr.flag26 = 0; sw.feed(fr)
assert sig == [True, False]; ok += 1

# 13. noms de voies gardés dans le DSP, unité du délai
from studio.edit import dsp_name
assert dsp_name("Satellite gauche") == "Satellit" and dsp_name("Écho") == "Echo"; ok += 1
fake.calls.clear(); ed.rename(5, "Sat Droit"); pump(200)
assert ("set_channel_name", (5, "Sat Droi")) in fake.calls and ctl.prog.outputs[1].name == "Sat Droi"; ok += 1
ed.delay_unit(1); pump(200)
assert ("set_delay_unit", (1,)) in fake.calls and Program.from_dump(ctl.prog.to_dump()).delay_unit == 1; ok += 1
q2 = ctl.prog.clone(); q2.inputs[2].name = "Micro"; q2.delay_unit = 2
ops = C.program_ops(ctl.prog, q2)
assert ("name", 2) in [o[0] for o in ops] and ("dunit",) in [o[0] for o in ops]; ok += 1
assert Program.from_json(q2.to_json()).delay_unit == 2; ok += 1

ctl.shutdown()
print(f"{ok} tests OK")
