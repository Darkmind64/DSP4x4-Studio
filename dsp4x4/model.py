"""Modèle de configuration du DSP 4x4 Mini et (dé)sérialisation du dump de 450 octets."""
from __future__ import annotations

import copy
import json
from dataclasses import asdict, dataclass, field

from . import protocol as P


def _u16(b: bytes | bytearray, o: int) -> int:
    return b[o] | (b[o + 1] << 8)


def _w16(b: bytearray, o: int, v: int) -> None:
    b[o], b[o + 1] = int(v) & 0xFF, (int(v) >> 8) & 0xFF


def _name(b: bytes, o: int, n: int) -> str:
    return b[o:o + n].split(b"\0")[0].decode("latin-1", "replace").rstrip()


@dataclass
class Gate:
    attack: int = 49      # ms-1
    release: int = 499
    hold: int = 99
    threshold: int = 0    # 0 = -90 dB (gate ouvert)


@dataclass
class Comp:
    ratio: int = 0        # index dans RATIOS (15 = limiteur)
    knee: int = 0         # dB
    attack: int = 49
    release: int = 499
    threshold: int = 220  # +20 dB = inactif


@dataclass
class PeqBand:
    gain: int = 120
    freq: int = 31
    q: int = 25
    type: int = 0
    bypass: bool = False


@dataclass
class Input:
    name: str = ""
    gate: Gate = field(default_factory=Gate)
    gain: int = 280
    mute: bool = False
    phase: bool = False
    link: int = 0


@dataclass
class Output:
    name: str = ""
    matrix: int = 0
    hpf_freq: int = 0
    hpf_type: int = 0
    lpf_freq: int = 300
    lpf_type: int = 0
    peq: list[PeqBand] = field(default_factory=lambda: [PeqBand() for _ in range(7)])
    eq_bypass: bool = False
    comp: Comp = field(default_factory=Comp)
    gain: int = 280
    mute: bool = False
    phase: bool = False
    delay: int = 0
    link: int = 0


IN_BASE, IN_SIZE = 16, 24
OUT_BASE, OUT_SIZE = 112, 74
MUTE_IN, MUTE_OUT, PEQ_BYP, EQ_BYP = 408, 410, 412, 428
DELAY_UNIT = 424


@dataclass
class Program:
    name: str = "Default Preset"
    inputs: list[Input] = field(default_factory=lambda: [Input(n) for n in P.IN_NAMES])
    outputs: list[Output] = field(default_factory=lambda: [Output(n, matrix=1 << i) for i, n in enumerate(P.OUT_NAMES)])
    raw: bytes = b""      # dump d'origine (octets non interprétés conservés)
    delay_unit: int = 0   # affichage du délai dans le DSP : 0 ms, 1 m, 2 ft (octet 424)

    # ------------------------------------------------------------------ dump
    @classmethod
    def from_dump(cls, d: bytes) -> "Program":
        if len(d) < P.DUMP_SIZE:
            raise ValueError(f"dump trop court ({len(d)} octets)")
        p = cls(name=_name(d, 2, P.NAME_LEN), inputs=[], outputs=[], raw=bytes(d[:P.DUMP_SIZE]),
                delay_unit=d[DELAY_UNIT] if d[DELAY_UNIT] <= 2 else 0)
        mi, mo = _u16(d, MUTE_IN), _u16(d, MUTE_OUT)
        for i in range(4):
            b = IN_BASE + IN_SIZE * i
            p.inputs.append(Input(
                name=_name(d, b, 10) or P.IN_NAMES[i],
                gate=Gate(_u16(d, b + 10), _u16(d, b + 12), _u16(d, b + 14), _u16(d, b + 16)),
                gain=_u16(d, b + 18), phase=bool(d[b + 20]), link=_u16(d, b + 22),
                mute=bool(mi >> i & 1)))
        eqb = _u16(d, EQ_BYP)
        for o in range(4):
            b = OUT_BASE + OUT_SIZE * o
            byp = _u16(d, PEQ_BYP + 2 * o)
            bands = [PeqBand(_u16(d, b + 16 + 6 * k), _u16(d, b + 18 + 6 * k), d[b + 20 + 6 * k],
                             d[b + 21 + 6 * k], bool(byp >> k & 1)) for k in range(7)]
            p.outputs.append(Output(
                name=_name(d, b, 8) or P.OUT_NAMES[o], matrix=_u16(d, b + 8),
                hpf_freq=_u16(d, b + 10), lpf_freq=_u16(d, b + 12), hpf_type=d[b + 14], lpf_type=d[b + 15],
                peq=bands, eq_bypass=bool(eqb >> o & 1),
                comp=Comp(d[b + 58], d[b + 59], _u16(d, b + 60), _u16(d, b + 62), _u16(d, b + 64)),
                gain=_u16(d, b + 66), phase=bool(d[b + 68]), delay=_u16(d, b + 70), link=_u16(d, b + 72),
                mute=bool(mo >> o & 1)))
        return p

    def to_dump(self) -> bytes:
        d = bytearray(self.raw.ljust(P.DUMP_SIZE, b"\0") if self.raw else bytes(P.DUMP_SIZE))
        if not self.raw:
            d[0] = 0xFF
        d[2:16] = self.name.encode("latin-1", "replace")[:P.NAME_LEN].ljust(P.NAME_LEN, b" ")
        mi = mo = eqb = 0
        for i, c in enumerate(self.inputs):
            b = IN_BASE + IN_SIZE * i
            d[b:b + 10] = c.name.encode("latin-1", "replace")[:10].ljust(10, b"\0")
            for k, v in enumerate((c.gate.attack, c.gate.release, c.gate.hold, c.gate.threshold)):
                _w16(d, b + 10 + 2 * k, v)
            _w16(d, b + 18, c.gain); d[b + 20] = int(c.phase); _w16(d, b + 22, c.link)
            mi |= int(c.mute) << i
        for o, c in enumerate(self.outputs):
            b = OUT_BASE + OUT_SIZE * o
            d[b:b + 8] = c.name.encode("latin-1", "replace")[:8].ljust(8, b"\0")
            _w16(d, b + 8, c.matrix); _w16(d, b + 10, c.hpf_freq); _w16(d, b + 12, c.lpf_freq)
            d[b + 14], d[b + 15] = c.hpf_type, c.lpf_type
            byp = 0
            for k, band in enumerate(c.peq):
                _w16(d, b + 16 + 6 * k, band.gain); _w16(d, b + 18 + 6 * k, band.freq)
                d[b + 20 + 6 * k], d[b + 21 + 6 * k] = band.q, band.type
                byp |= int(band.bypass) << k
            _w16(d, PEQ_BYP + 2 * o, byp)
            cp = c.comp
            d[b + 58], d[b + 59] = cp.ratio, cp.knee
            _w16(d, b + 60, cp.attack); _w16(d, b + 62, cp.release); _w16(d, b + 64, cp.threshold)
            _w16(d, b + 66, c.gain); d[b + 68] = int(c.phase); _w16(d, b + 70, c.delay); _w16(d, b + 72, c.link)
            mo |= int(c.mute) << o
            eqb |= int(c.eq_bypass) << o
        _w16(d, MUTE_IN, mi); _w16(d, MUTE_OUT, mo); _w16(d, EQ_BYP, eqb)
        d[DELAY_UNIT] = self.delay_unit
        return bytes(d)

    # ------------------------------------------------------------- fichiers
    def to_json(self) -> str:
        data = asdict(self)
        data["raw"] = self.raw.hex()
        data["format"] = "dsp4x4studio-preset/1"
        return json.dumps(data, indent=2, ensure_ascii=False)

    @classmethod
    def from_json(cls, s: str) -> "Program":
        data = json.loads(s)
        p = cls(name=data["name"], inputs=[], outputs=[], raw=bytes.fromhex(data.get("raw", "")),
                delay_unit=int(data.get("delay_unit", 0)))
        for c in data["inputs"]:
            c["gate"] = Gate(**c["gate"]); p.inputs.append(Input(**c))
        for c in data["outputs"]:
            c["comp"] = Comp(**c["comp"]); c["peq"] = [PeqBand(**b) for b in c["peq"]]
            p.outputs.append(Output(**c))
        return p

    @classmethod
    def from_prs(cls, data: bytes) -> "Program":
        """Fichier .prs de l'éditeur d'origine : '***4x4MINIV010**' + dump sans les 2 premiers octets."""
        body = data[16:16 + P.DUMP_SIZE - 2]
        return cls.from_dump(b"\xff\x00" + body.ljust(P.DUMP_SIZE - 2, b"\0"))

    def to_prs(self) -> bytes:
        return b"***4x4MINIV010**" + self.to_dump()[2:2 + 418] + b"\r\n"

    def clone(self) -> "Program":
        return copy.deepcopy(self)
