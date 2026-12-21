"""Accès bas niveau au DSP 4x4 Mini par hidapi : requêtes, écriture des paramètres, presets, sauvegardes."""
from __future__ import annotations

import threading
import time
from typing import Callable

import hid

from . import protocol as P
from .model import Comp, Gate, PeqBand, Program


class DeviceError(Exception):
    pass


class DSP4x4:
    def __init__(self) -> None:
        self._dev: hid.device | None = None
        self._lock = threading.RLock()
        self.ident = ""
        self.timeouts = 0

    # ------------------------------------------------------------ connexion
    @staticmethod
    def present() -> bool:
        return bool(hid.enumerate(P.VID, P.PID))

    @property
    def connected(self) -> bool:
        return self._dev is not None

    def open(self) -> str:
        with self._lock:
            self.close()
            d = hid.device()
            try:
                d.open(P.VID, P.PID)
            except OSError as e:
                raise DeviceError("DSP introuvable ou occupé (éditeur d'origine ouvert ?)") from e
            self._dev = d
            self.timeouts = 0
            self._drain()
            self.request([P.HELLO], P.HELLO)
            self.ident = self.request([P.DEVICE_ID], P.DEVICE_ID)[1:].decode("latin-1").strip()
            return self.ident

    def close(self) -> None:
        with self._lock:
            if self._dev:
                try:
                    self._dev.close()
                except Exception:
                    pass
            self._dev = None

    def _drain(self) -> None:
        while self._dev and self._dev.read(P.REPORT_SIZE, 30):
            pass

    # -------------------------------------------------------------- requêtes
    def request(self, payload, want: int | None = P.ACK, timeout: float = 1.0) -> bytes:
        """Envoie une trame et attend la réponse dont l'octet CMD vaut `want`."""
        with self._lock:
            if not self._dev:
                raise DeviceError("non connecté")
            try:
                self._dev.write(P.build(payload))
                if want is None:
                    return b""
                end = time.monotonic() + timeout
                while time.monotonic() < end:
                    r = self._dev.read(P.REPORT_SIZE, 200)
                    if not r:
                        continue
                    msg = P.parse(bytes(r))
                    if msg and msg[0] == want:
                        self.timeouts = 0
                        return msg
            except (OSError, ValueError) as e:
                self.close()
                raise DeviceError("liaison USB perdue") from e
            self.timeouts += 1
            if self.timeouts >= 4:          # DSP débranché sans erreur USB explicite
                self.close()
                raise DeviceError("le DSP ne répond plus")
            raise DeviceError(f"pas de réponse à 0x{payload[0]:02X}")

    def send(self, payload) -> None:
        self.request(payload, P.ACK)

    # --------------------------------------------------------------- lecture
    def current_preset(self) -> int:
        return self.request([P.CUR_PRESET], P.CUR_PRESET)[1]

    def preset_names(self) -> list[str]:
        """Noms des presets U01..U30 (l'indice k de la liste correspond à U(k+1))."""
        return [self.request([P.PRESET_NAME, i], P.PRESET_NAME)[2:].decode("latin-1").rstrip()
                for i in range(P.PRESET_SLOTS)]

    def read_dump(self) -> bytes:
        return b"".join(self.request([P.READ_BLOCK, i], 0x24)[2:] for i in range(P.DUMP_BLOCKS))

    def read_program(self) -> Program:
        return Program.from_dump(self.read_dump())

    def read_stored(self, slot: int) -> Program:
        """Lit un preset stocké sans le rappeler (0x24 sélectionne, 0x28 lit les 9 pages).
        Vérifié le 21/12/2026 : le programme actif et le numéro de preset restent identiques."""
        with self._lock:
            self.request([P.SELECT_STORED, slot], P.ACK, timeout=2.0)
            data = b"".join(self.request([P.READ_STORED_BLOCK, i], P.READ_STORED_BLOCK)[2:]
                            for i in range(P.DUMP_BLOCKS))
            return Program.from_dump(data)

    def meters(self) -> "P.MeterFrame":
        msg = self.request([P.METER], P.METER, timeout=0.5)
        if len(msg) < 25:
            raise DeviceError("trame vumètres incomplète")
        return P.parse_meters(msg)

    def system_block(self) -> bytes:
        return self.request([P.SYS_READ, 0, 0, 0x22], P.SYS_READ)[1:]     # adresse 0, 34 octets

    # ------------------------------------------------- diagnostic (lecture seule)
    # Commandes relevées dans le firmware (dispatcher 0x5900) comme purement lectrices,
    # non utilisées par l'éditeur d'origine. Aucune écriture n'est émise.
    def diag_ext(self) -> bytes:
        """0x52 : bloc d'information étendu de 23 octets (echo 0x52 + 23 octets)."""
        return self.request([P.EXT_INFO], P.EXT_INFO)[1:]

    def diag_status(self, index: int) -> int:
        """0x50 : lit un octet d'état indexé (le firmware renvoie un octet à l'index demandé)."""
        return self.request([P.STATUS_BYTE, index & 0xFF], P.STATUS_BYTE)[1]

    def sys_read(self, addr: int, length: int) -> bytes:
        """0x19 : lit `length` octets (1..32) de la mémoire système à `addr` (0..0x7FFF)."""
        length = max(1, min(int(length), 0x20))
        return self.request([P.SYS_READ, addr & 0xFF, (addr >> 8) & 0xFF, length], P.SYS_READ)[1:]

    # ------------------------------------------------------------- écriture
    def set_gain(self, ch: int, raw: int) -> None:
        self.send([P.SET_GAIN, ch, *P.u16(P.clamp(raw, 0, P.GAIN_MAX))])

    def set_channel_name(self, ch: int, name: str) -> None:
        """Nom de voie gardé dans le DSP (8 caractères ASCII, voies 0-3 entrées, 4-7 sorties)."""
        raw = name.encode("ascii", "replace")[:8].ljust(8, b"\0")
        self.send([P.SET_CH_NAME, ch, *raw])

    def set_delay_unit(self, unit: int) -> None:
        self.send([P.SET_DELAY_UNIT, P.clamp(unit, 0, 2)])

    def set_mute(self, ch: int, on: bool) -> None:
        self.send([P.SET_MUTE, ch, int(on)])

    def set_phase(self, ch: int, inv: bool) -> None:
        self.send([P.SET_PHASE, ch, int(inv)])

    def set_delay(self, ch: int, samples: int) -> None:
        self.send([P.SET_DELAY, ch, *P.u16(P.clamp(samples, 0, P.DELAY_MAX))])

    def set_matrix(self, out: int, mask: int) -> None:
        self.send([P.SET_MATRIX, 4 + out, mask & 0x0F])

    def set_eq_bypass(self, out: int, on: bool) -> None:
        self.send([P.SET_EQ_BYPASS, 4 + out, int(on)])

    def set_gate(self, ch: int, g: Gate) -> None:
        self.send([P.SET_GATE, ch, *P.u16(g.attack), *P.u16(g.release), *P.u16(g.hold), *P.u16(g.threshold)])

    def set_comp(self, out: int, c: Comp) -> None:
        self.send([P.SET_COMP, 4 + out, c.ratio, c.knee, *P.u16(c.attack), *P.u16(c.release), *P.u16(c.threshold)])

    def set_hpf(self, out: int, freq: int, typ: int) -> None:
        self.send([P.SET_HPF, 4 + out, *P.u16(freq), typ])

    def set_lpf(self, out: int, freq: int, typ: int) -> None:
        self.send([P.SET_LPF, 4 + out, *P.u16(freq), typ])

    def set_peq(self, out: int, band: int, b: PeqBand) -> None:
        self.send([P.SET_PEQ, 4 + out, band, *P.u16(b.gain), *P.u16(b.freq), b.q, b.type, int(b.bypass)])

    def copy_channel(self, src: int, dst: int) -> None:
        self.send([P.COPY_CH, src, dst])

    def set_link(self, ch: int, mask: int) -> None:
        self.send([P.LINK, ch, mask])

    def test_tone(self, mode: int, freq_idx: int = 17) -> None:
        self.send([P.TEST_TONE, mode, freq_idx])

    # --------------------------------------------------------------- presets
    def store(self, slot: int, name: str) -> None:
        with self._lock:
            n = name.encode("latin-1", "replace")[:P.NAME_LEN].ljust(P.NAME_LEN, b" ")
            self.request([P.SET_NAME, *n], P.ACK)
            self.send([P.STORE, slot])
            self.send([P.END_SYNC])

    def recall(self, slot: int) -> Program:
        with self._lock:
            self.request([P.RECALL, slot], None)
            time.sleep(1.5)
            self._drain()
            return self.read_program()

    def write_program(self, prog: Program, progress: Callable[[int, int], None] | None = None) -> None:
        """Applique tout un programme paramètre par paramètre (sans redémarrage)."""
        steps = []
        for i, c in enumerate(prog.inputs):
            steps += [lambda i=i, c=c: self.set_gate(i, c.gate), lambda i=i, c=c: self.set_gain(i, c.gain),
                      lambda i=i, c=c: self.set_mute(i, c.mute), lambda i=i, c=c: self.set_phase(i, c.phase)]
        for o, c in enumerate(prog.outputs):
            ch = 4 + o
            steps += [lambda o=o, c=c: self.set_matrix(o, c.matrix),
                      lambda o=o, c=c: self.set_hpf(o, c.hpf_freq, c.hpf_type),
                      lambda o=o, c=c: self.set_lpf(o, c.lpf_freq, c.lpf_type)]
            steps += [lambda o=o, k=k, b=b: self.set_peq(o, k, b) for k, b in enumerate(c.peq)]
            steps += [lambda o=o, c=c: self.set_eq_bypass(o, c.eq_bypass), lambda o=o, c=c: self.set_comp(o, c.comp),
                      lambda ch=ch, c=c: self.set_gain(ch, c.gain), lambda ch=ch, c=c: self.set_mute(ch, c.mute),
                      lambda ch=ch, c=c: self.set_phase(ch, c.phase), lambda ch=ch, c=c: self.set_delay(ch, c.delay)]
        for ch, c in enumerate(prog.inputs + prog.outputs):
            steps.append(lambda ch=ch, c=c: self.set_channel_name(ch, c.name))
        steps.append(lambda: self.set_delay_unit(prog.delay_unit))
        for n, step in enumerate(steps, 1):
            step()
            if progress:
                progress(n, len(steps))

    def peek_stored(self, slots: list[int]) -> dict[int, Program]:
        """Lit des presets stockés sans changer le réglage en cours (vérifié et remis en place si besoin)."""
        with self._lock:
            before = self.read_dump()
            out = {}
            try:
                for s in slots:
                    out[s] = self.read_stored(s)
            finally:
                self._restore_if_changed(before)
            return out

    def _restore_if_changed(self, before: bytes) -> bool:
        """Sécurité : si le programme actif a changé pendant une lecture, on le remet (renvoie True)."""
        if self.read_dump()[2:] != before[2:]:
            self.write_program(Program.from_dump(before))
            return True
        return False

    def full_backup(self, progress: Callable[[int, int], None] | None = None) -> dict:
        """Sauvegarde complète : bloc système, programme courant et les 30 presets stockés.
        La lecture d'un preset le rend actif : le programme courant est donc remis en place à la fin."""
        with self._lock:
            names = self.preset_names()
            before = self.read_dump()
            current = Program.from_dump(before)
            slot = self.current_preset()
            data = {
                "format": "dsp4x4studio-backup/1",
                "device": self.ident,
                "date": time.strftime("%Y-%m-%d %H:%M:%S"),
                "system": self.system_block().hex(),
                "current_slot": slot,
                "current": current.raw.hex(),
                "presets": [{"slot": i + 1, "name": n} for i, n in enumerate(names)],
                "stored": [],
            }
            try:
                for s in range(1, P.PRESET_SLOTS + 1):
                    if progress:
                        progress(s, P.PRESET_SLOTS + 1)
                    data["stored"].append({"slot": s, "name": names[s - 1], "dump": self.read_stored(s).raw.hex()})
            finally:
                self._restore_if_changed(before)     # sécurité : rien ne doit changer
                if progress:
                    progress(P.PRESET_SLOTS + 1, P.PRESET_SLOTS + 1)
            return data
