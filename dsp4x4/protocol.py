"""Protocole USB-HID du the t.racks DSP 4x4 Mini (VID 0x0168, PID 0x0821).

Trame PC -> DSP : 10 02 | 00 01 | LEN | CMD DATA... | 10 03 | CHK
Trame DSP -> PC : 10 02 | 01 00 | LEN | CMD DATA... | 10 03 | CHK
LEN = nombre d'octets CMD+DATA, CHK = XOR(LEN, CMD, DATA...).
"""
from __future__ import annotations

import math

VID, PID = 0x0168, 0x0821
REPORT_SIZE = 64
SAMPLE_RATE = 48000

# --- commandes -------------------------------------------------------------
HELLO = 0x10
DEVICE_ID = 0x13
CUR_PRESET = 0x14
SYS_FLAGS = 0x22
LOCK_INFO = 0x2C
PRESET_NAME = 0x29
READ_BLOCK = 0x27          # réponse 0x24
READ_STORED_BLOCK = 0x28   # après SELECT_STORED (0x24)
SELECT_STORED = 0x24
END_SYNC = 0x12
METER = 0x40
ACK = 0x01
EXT_INFO = 0x52        # bloc d'info étendu (23 o), non utilisé par l'éditeur d'origine — lecture seule (firmware)
STATUS_BYTE = 0x50     # octet d'état indexé — lecture seule (firmware)

SET_NAME = 0x26
STORE = 0x21
RECALL = 0x20
COPY_CH = 0x2A
LINK = 0x3B
TEST_TONE = 0x39
SYS_READ = 0x19
SYS_WRITE = 0x1A
BULK_BEGIN = 0x23
BULK_WRITE = 0x25
REBOOT = 0x04

SET_COMP = 0x30
SET_LPF = 0x31
SET_HPF = 0x32
SET_PEQ = 0x33
SET_GAIN = 0x34
SET_MUTE = 0x35
SET_PHASE = 0x36
SET_DELAY = 0x38
SET_MATRIX = 0x3A
SET_EQ_BYPASS = 0x3C
SET_GATE = 0x3E
SET_CH_NAME = 0x3D        # nom de voie (8 caractères) gardé dans le DSP
SET_DELAY_UNIT = 0x15     # unité d'affichage du délai : 0 ms, 1 m, 2 ft
DELAY_UNITS = ["ms", "m", "ft"]

DUMP_BLOCKS = 9
BLOCK_SIZE = 50
DUMP_SIZE = DUMP_BLOCKS * BLOCK_SIZE
PRESET_SLOTS = 30          # F00 + U01..U29
NAME_LEN = 14

IN_NAMES = ["InA", "InB", "InC", "InD"]
OUT_NAMES = ["Out1", "Out2", "Out3", "Out4"]

PEQ_TYPES = ["Peak", "Low Shelf", "High Shelf", "Low Pass", "High Pass", "Allpass 1", "Allpass 2"]
XO_TYPES = ["Off", "BW-6", "BL-6", "BW-12", "BL-12", "LK-12", "BW-18", "BL-18", "BW-24", "BL-24", "LK-24"]
RATIOS = [1.0, 1.1, 1.3, 1.5, 1.7, 2.0, 2.5, 3.0, 3.5, 4.0, 5.0, 6.0, 8.0, 10.0, 20.0, math.inf]
TONE_MODES = ["Entrée analogique", "Bruit rose", "Bruit blanc", "Sinus"]
TONE_FREQS = [20, 25, 31.5, 40, 50, 63, 80, 100, 125, 160, 200, 250, 315, 400, 500, 630, 800,
              1000, 1250, 1600, 2000, 2500, 3150, 4000, 5000, 6300, 8000, 10000, 12500, 16000, 20000]

# --- bornes brutes ---------------------------------------------------------
GAIN_MAX = 400          # +12 dB
PEQ_GAIN_MAX = 240      # +12 dB
FREQ_MAX = 300          # 20.17 kHz
Q_MAX = 100             # 128
DELAY_MAX = 32640       # 680 ms
THR_GATE_MAX = 180      # 0 dB
THR_COMP_MAX = 220      # +20 dB
ATTACK_MAX = 998        # 999 ms
HOLD_MIN, HOLD_MAX = 9, 998
RELEASE_MAX = 2999      # 3000 ms
KNEE_MAX = 12


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


# --- conversions valeur brute <-> unité --------------------------------------
def gain_to_db(raw: int) -> float:
    return -60 + 0.5 * raw if raw < 80 else (raw - 280) / 10


def db_to_gain(db: float) -> int:
    db = clamp(db, -60.0, 12.0)
    return round((db + 60) / 0.5) if db < -20 else round(db * 10 + 280)


def peq_gain_to_db(raw: int) -> float:
    return (raw - 120) / 10


def db_to_peq_gain(db: float) -> int:
    return round(clamp(db, -12, 12) * 10 + 120)


def idx_to_freq(idx: int) -> float:
    return 19.7 * 2 ** (idx / 30)


def freq_to_idx(hz: float) -> int:
    return round(clamp(30 * math.log2(max(hz, 1) / 19.7), 0, FREQ_MAX))


def idx_to_q(idx: int) -> float:
    return 0.4 * 2 ** (idx / 12)


def q_to_idx(q: float) -> int:
    return round(clamp(12 * math.log2(max(q, 0.01) / 0.4), 0, Q_MAX))


def thr_to_db(raw: int) -> float:
    return raw * 0.5 - 90


def db_to_thr(db: float, comp: bool = False) -> int:
    return round(clamp((db + 90) * 2, 0, THR_COMP_MAX if comp else THR_GATE_MAX))


def samples_to_ms(s: int) -> float:
    return s * 1000 / SAMPLE_RATE


def ms_to_samples(ms: float) -> int:
    return round(clamp(ms, 0, DELAY_MAX * 1000 / SAMPLE_RATE) * SAMPLE_RATE / 1000)


def ms_to_meters(ms: float, temp_c: float = 20.0) -> float:
    return ms / 1000 * (331.3 + 0.606 * temp_c)


def fmt_freq(hz: float) -> str:
    return f"{hz/1000:.2f} kHz" if hz >= 1000 else f"{hz:.1f} Hz"


def fmt_ratio(idx: int) -> str:
    r = RATIOS[clamp(idx, 0, len(RATIOS) - 1)]
    return "Limiteur" if math.isinf(r) else f"1:{r:g}"


# --- trames ----------------------------------------------------------------
def build(payload: list[int] | bytes) -> bytes:
    p = bytes(payload)
    cs = len(p)
    for b in p:
        cs ^= b
    frame = bytes([0x00, 0x10, 0x02, 0x00, 0x01, len(p)]) + p + bytes([0x10, 0x03, cs & 0xFF])
    return frame.ljust(REPORT_SIZE + 1, b"\0")


def parse(report: bytes) -> bytes | None:
    """Renvoie CMD+DATA d'un rapport reçu, ou None s'il n'est pas valide."""
    r = bytes(report)
    if len(r) > 1 and r[0] == 0x00 and r[1] == 0x10 and r[2] == 0x02 and len(r) == REPORT_SIZE + 1:
        r = r[1:]
    if len(r) < 8 or r[0] != 0x10 or r[1] != 0x02:
        return None
    n = r[4]
    if 5 + n + 3 > len(r):
        return None
    return r[5:5 + n]


def u16(v: int) -> list[int]:
    v = int(v) & 0xFFFF
    return [v & 0xFF, v >> 8]


class MeterFrame(list):
    """8 niveaux en dB (InA..InD, Out1..Out4), 0 dB = seuil d'écrêtage, plus les indicateurs de la trame."""
    limit = 0          # bit k = limiteur de la sortie k en action
    in_clip = False    # une entrée sature (après le gain d'entrée)
    flag26 = 0         # octet 26 : présence de signal (mesuré : 1 avec musique, 0 au silence)
    raw: tuple = ()    # niveaux bruts 24 bits (réassigné par instance dans parse_meters)

    @property
    def signal(self) -> bool:
        return bool(self.flag26)


CLIP_LEVEL24 = 74058   # niveau où l'éditeur d'origine allume le rouge (≈ écrêtage)


def level24(t: bytes) -> int:
    """Triplet [moyen][fort][faible] -> niveau 24 bits (ff ff ff = 0)."""
    if t == b"\xff\xff\xff":
        return 0
    return t[2] | t[0] << 8 | t[1] << 16


def parse_meters(payload: bytes) -> MeterFrame:
    """Réponse 0x40 -> MeterFrame : niveaux en dB par rapport à l'écrêtage + limiteurs / saturation."""
    d = payload[1:]
    out = MeterFrame()
    out.raw = []
    for i in range(8):
        lv = level24(bytes(d[3 * i:3 * i + 3]))
        out.raw.append(lv)
        out.append(20 * math.log10(lv / CLIP_LEVEL24) if lv > 0 else -120.0)
    if len(payload) >= 28:
        out.limit, out.flag26, out.in_clip = payload[25] & 0x0F, payload[26], bool(payload[27])
    return out
