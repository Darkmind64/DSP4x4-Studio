"""Liaison asynchrone avec le DSP : thread USB, file d'écritures fusionnées, vumètres, annuler/refaire, A/B."""
from __future__ import annotations

import copy
import queue
import threading
import time
from collections import OrderedDict
from typing import Any, Callable

from PySide6.QtCore import QObject, QTimer, Signal

from .crash import log
from dsp4x4 import DSP4x4, DeviceError, Program
from dsp4x4 import protocol as P


def program_ops(old: Program | None, new: Program) -> list[tuple[tuple, str, tuple]]:
    """Liste minimale d'appels DSP pour passer de `old` à `new` (tout si old est None)."""
    ops = []

    def add(key, method, args, a, b):
        if old is None or a != b:
            ops.append((key, method, args))

    for i, c in enumerate(new.inputs):
        o = old.inputs[i] if old else None
        add(("gate", i), "set_gate", (i, copy.copy(c.gate)), o and o.gate, c.gate)
        add(("gain", i), "set_gain", (i, c.gain), o and o.gain, c.gain)
        add(("mute", i), "set_mute", (i, c.mute), o and o.mute, c.mute)
        add(("phase", i), "set_phase", (i, c.phase), o and o.phase, c.phase)
    for k, c in enumerate(new.outputs):
        o = old.outputs[k] if old else None
        ch = 4 + k
        add(("matrix", k), "set_matrix", (k, c.matrix), o and o.matrix, c.matrix)
        add(("hpf", k), "set_hpf", (k, c.hpf_freq, c.hpf_type), o and (o.hpf_freq, o.hpf_type), (c.hpf_freq, c.hpf_type))
        add(("lpf", k), "set_lpf", (k, c.lpf_freq, c.lpf_type), o and (o.lpf_freq, o.lpf_type), (c.lpf_freq, c.lpf_type))
        for b, band in enumerate(c.peq):
            add(("peq", k, b), "set_peq", (k, b, copy.copy(band)), o and o.peq[b], band)
        add(("eqbyp", k), "set_eq_bypass", (k, c.eq_bypass), o and o.eq_bypass, c.eq_bypass)
        add(("comp", k), "set_comp", (k, copy.copy(c.comp)), o and o.comp, c.comp)
        add(("gain", ch), "set_gain", (ch, c.gain), o and o.gain, c.gain)
        add(("mute", ch), "set_mute", (ch, c.mute), o and o.mute, c.mute)
        add(("phase", ch), "set_phase", (ch, c.phase), o and o.phase, c.phase)
        add(("delay", ch), "set_delay", (ch, c.delay), o and o.delay, c.delay)
    for ch, c in enumerate(new.inputs + new.outputs):
        oc = (old.inputs + old.outputs)[ch] if old else None
        add(("name", ch), "set_channel_name", (ch, c.name), oc and oc.name, c.name)
    add(("dunit",), "set_delay_unit", (new.delay_unit,), old and old.delay_unit, new.delay_unit)
    return ops


class Controller(QObject):
    connectionChanged = Signal(bool, str)      # connecté, identifiant/message
    programChanged = Signal(object)             # Program (remplacement complet)
    paramChanged = Signal(str)                  # une modification locale (pour rafraîchir les vues)
    meters = Signal(list)
    presetNames = Signal(list)                  # 31 entrées : F00 + U01..U30
    currentSlot = Signal(int)
    message = Signal(str, str)                  # niveau, texte
    progress = Signal(int, int, str)
    jobDone = Signal(object, object)            # callback, résultat
    undoState = Signal(bool, bool)
    stored = Signal(int, object)                # emplacement, Program enregistré
    loaded = Signal()                           # programme relu depuis le DSP (connexion, rappel)
    firmware = Signal(str)                      # build du firmware lue à la connexion (0x52)

    def __init__(self) -> None:
        super().__init__()
        self.dev = DSP4x4()
        self.prog = Program()
        self.connected = False
        self.metering = True
        self.tone_active = False
        self.solo: int | None = None
        self._mute_base: list[bool] | None = None      # mutes voulus par l'utilisateur, restaurés quand solo/mute général sont levés
        self._mute_overrides: dict[str, list[bool]] = {}
        self.fw_build = ""
        self._writes: "OrderedDict[tuple, tuple[str, tuple]]" = OrderedDict()
        self._wlock = threading.Lock()
        self._jobs: "queue.Queue[tuple[Callable, Callable | None]]" = queue.Queue()
        self._stop = threading.Event()
        self._undo: list[Program] = []
        self._redo: list[Program] = []
        self._snap: Program | None = None
        self._ab: dict[str, Program | None] = {"A": None, "B": None}
        self.ab_slot = "A"
        self._snap_timer = QTimer(self, singleShot=True, interval=600, timeout=self._commit_snapshot)
        self.jobDone.connect(lambda cb, res: cb(res) if cb else None)
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self) -> None:
        """Démarre le fil USB — à appeler une fois les signaux branchés (sinon la connexion,
        devenue rapide, pourrait être annoncée avant que la fenêtre n'écoute)."""
        if not self._thread.is_alive():
            self._thread.start()

    # ---------------------------------------------------------------- thread
    def _run(self) -> None:
        last_try = last_meter = 0.0
        while not self._stop.is_set():
            if not self.dev.connected:
                if self.connected:
                    self.connected = False
                    self.connectionChanged.emit(False, "Déconnecté")
                if time.monotonic() - last_try > 2:
                    last_try = time.monotonic()
                    self._try_connect()
                time.sleep(0.1)
                continue
            did = False
            # 1) les écritures en attente passent toujours avant les tâches (ex. : enregistrer un preset
            #    juste après un réglage doit inclure ce réglage)
            with self._wlock:
                item = self._writes.popitem(last=False) if self._writes else None
            if item:
                _, (method, args) = item
                try:
                    getattr(self.dev, method)(*args)
                except Exception as e:      # noqa: BLE001
                    self._warn(f"Écriture refusée : {e}")
                did = True
            else:
                try:
                    job = self._jobs.get_nowait()
                except queue.Empty:
                    job = None
                if job:
                    fn, cb = job
                    try:
                        res = fn(self.dev)
                    except Exception as e:      # noqa: BLE001
                        res = e
                        self._warn(str(e), "error")
                    self.jobDone.emit(cb, res)
                    did = True
            if not did:
                if self.metering and time.monotonic() - last_meter > 0.06:
                    last_meter = time.monotonic()
                    try:
                        self.meters.emit(self.dev.meters())
                    except Exception:           # noqa: BLE001
                        pass
                else:
                    time.sleep(0.01)

    def _warn(self, text: str, level: str = "error") -> None:
        log.warning("%s : %s", level, text)
        """Évite de répéter le même message toutes les 2 secondes."""
        now = time.monotonic()
        if text != getattr(self, "_last_msg", ("", 0))[0] or now - self._last_msg[1] > 15:
            self._last_msg = (text, now)
            self.message.emit(level, text)

    def _try_connect(self) -> None:
        if not DSP4x4.present():
            return
        try:
            ident = self.dev.open()
            prog = self.dev.read_program()
            slot = self.dev.current_preset()
        except Exception as e:      # noqa: BLE001
            self.dev.close()
            self._warn(str(e), "warn")
            return
        with self._wlock:
            self._writes.clear()       # rien d'ancien ne doit écraser l'état réel du DSP
        self.connected = True
        try:
            self.fw_build = self.dev.diag_ext().decode("ascii", "ignore").strip(" \x00")
        except Exception:           # noqa: BLE001
            self.fw_build = ""
        self.jobDone.emit(lambda _: self._loaded(prog, push=False), None)
        self.currentSlot.emit(slot)
        self.connectionChanged.emit(True, ident)
        if self.fw_build:
            self.firmware.emit(self.fw_build)
        # les 30 noms de presets (30 requêtes USB) sont lus ensuite, en tâche de fond :
        # l'interface est utilisable dès que le programme courant est chargé
        self.job(lambda d: self._read_names(), lambda n: isinstance(n, list) and self.presetNames.emit(n))

    def _read_names(self) -> list[str]:
        raw = self.dev.preset_names()          # index k -> U(k+1)
        return [""] + raw

    def shutdown(self) -> None:
        if self.tone_active and self.dev.connected:     # ne jamais laisser le générateur de bruit actif
            try:
                self.dev.test_tone(0, 17)
            except Exception:  # noqa: BLE001
                pass
        self._stop.set()
        if self._thread.is_alive():
            self._thread.join(1.5)
        self.dev.close()

    # ------------------------------------------------------------- éditions
    def write(self, key: tuple, method: str, *args: Any) -> None:
        """Écriture fusionnée : seule la dernière valeur d'une même clé part vers le DSP."""
        with self._wlock:
            self._writes.pop(key, None)
            self._writes[key] = (method, args)

    def edited(self, what: str = "") -> None:
        """À appeler après chaque modification de self.prog par l'interface."""
        if self._snap is None:
            self._snap = self._last_committed
        self._snap_timer.start()
        self.paramChanged.emit(what)

    @property
    def _last_committed(self) -> Program:
        return self._committed if hasattr(self, "_committed") else self.prog.clone()

    def _commit_snapshot(self) -> None:
        if self._snap is not None:
            self._undo.append(self._snap)
            self._undo = self._undo[-200:]
            self._redo.clear()
            self._snap = None
        self._committed = self.prog.clone()
        self.undoState.emit(bool(self._undo), bool(self._redo))

    def apply_program(self, new: Program, record: bool = True) -> None:
        """Remplace toute la configuration (preset PC, A/B, annuler…) en n'envoyant que les différences."""
        if record and self._snap_timer.isActive():     # ranger d'abord l'édition en cours dans l'historique
            self._snap_timer.stop(); self._commit_snapshot()
        old = self.prog
        if record:
            self._undo.append(old.clone()); self._redo.clear()
        for key, method, args in program_ops(old, new):
            self.write(key, method, *args)
        new.raw = new.raw or old.raw
        self.prog = new
        self._committed = new.clone()
        self.programChanged.emit(new)
        self.undoState.emit(bool(self._undo), bool(self._redo))

    def undo(self) -> None:
        self._snap_timer.stop(); self._commit_snapshot()
        if self._undo:
            prev = self._undo.pop()
            self._redo.append(self.prog.clone())
            self.apply_program(prev, record=False)

    def redo(self) -> None:
        if self._redo:
            nxt = self._redo.pop()
            self._undo.append(self.prog.clone())
            self.apply_program(nxt, record=False)

    def ab_switch(self, slot: str) -> None:
        if slot == self.ab_slot:
            return
        self._ab[self.ab_slot] = self.prog.clone()
        target = self._ab.get(slot)
        self.ab_slot = slot
        if target is not None:
            self.apply_program(target.clone())
        self.message.emit("info", f"Comparaison : réglage {slot}" + ("" if target else " (copie de l'autre)"))

    def _loaded(self, prog: Program, push: bool) -> None:
        self.prog = prog
        self._committed = prog.clone()
        self.solo, self._mute_base, self._mute_overrides = None, None, {}
        self.programChanged.emit(prog)
        self.loaded.emit()

    # --------------------------------------------------------------- tâches
    def job(self, fn: Callable[[DSP4x4], Any], cb: Callable[[Any], None] | None = None) -> None:
        self._jobs.put((fn, cb))

    def reload(self) -> None:
        self.job(lambda d: d.read_program(), lambda p: isinstance(p, Program) and self._loaded(p, False))

    def refresh_names(self) -> None:
        self.job(lambda d: (self._read_names(), d.current_preset()),
                 lambda r: isinstance(r, tuple) and (self.presetNames.emit(r[0]), self.currentSlot.emit(r[1])))

    def store(self, slot: int, name: str) -> None:
        self.prog.name = name
        snap = self.prog.clone()

        def done(res):
            if isinstance(res, Exception):
                return                              # déjà signalé par _warn
            self.refresh_names()
            self.message.emit("ok", f"Preset U{slot:02d} « {name} » enregistré dans le DSP")
            self.stored.emit(slot, snap)
        self.job(lambda d: d.store(slot, name), done)

    def recall(self, slot: int) -> None:
        def done(p):
            if isinstance(p, Program):
                self._undo.append(self.prog.clone())
                self._loaded(p, False)
                self.currentSlot.emit(slot)
                self.message.emit("ok", f"Preset {'F00' if slot == 0 else f'U{slot:02d}'} rappelé")
        self.job(lambda d: d.recall(slot), done)

    # ------------------------------------------------------------------ solo
    def set_solo(self, out) -> None:
        """Solo logiciel (une sortie ou un ensemble de sorties) : coupe les autres, restaure à la levée."""
        keep = None if out is None else ({out} if isinstance(out, int) else set(out))
        self.solo = out
        self.apply_mute_override("solo", None if keep is None else [k not in keep for k in range(4)])

    def apply_mute_override(self, name: str, pattern: list[bool] | None) -> None:
        """Forçage de mute superposable (solo, volume général…) : pattern[k]=True coupe la sortie k.
        Plusieurs sources se cumulent ; la base (mutes voulus par l'utilisateur) est mémorisée une fois
        et restaurée quand tous les forçages sont levés — solo et mute général ne se marchent plus dessus."""
        if pattern is None:
            self._mute_overrides.pop(name, None)
        else:
            self._mute_overrides[name] = list(pattern)
        active = bool(self._mute_overrides)
        if active and self._mute_base is None:
            self._mute_base = [o.mute for o in self.prog.outputs]
        base = self._mute_base if self._mute_base is not None else [o.mute for o in self.prog.outputs]
        for k, o in enumerate(self.prog.outputs):
            forced = any(ov[k] for ov in self._mute_overrides.values())
            o.mute = True if forced else base[k]
            self.write(("mute", 4 + k), "set_mute", 4 + k, o.mute)
        if not active:
            self._mute_base = None
        self.paramChanged.emit("mute")
