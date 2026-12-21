"""Volume général, bouton USB (encodeur + clic), Home Assistant via MQTT."""
from __future__ import annotations

import json
import threading
import time

import hid
from PySide6.QtCore import QObject, Signal

from dsp4x4 import protocol as P

KNOB_IDS = [(0x1189, 0x8890)]          # bouton « LC_KEY » ; d'autres peuvent être ajoutés
VOL_UP, VOL_DOWN, MUTE, PLAY = 0xE9, 0xEA, 0xE2, 0xCD


class Master(QObject):
    """Volume général = décalage commun appliqué aux 4 sorties (l'équilibre entre sorties est conservé)."""
    changed = Signal(float, bool)

    def __init__(self, editor, settings):
        super().__init__()
        self.ed, self.settings = editor, settings
        self.db = float(settings.value("master/db", 0.0))
        self.muted = False
        self.step = float(settings.value("master/step", 1.0))

    def set_db(self, db: float) -> None:
        db = max(-60.0, min(12.0, db))
        delta = db - self.db
        if abs(delta) < 1e-6:
            return
        prog = self.ed.prog
        for o in range(4):
            g = P.gain_to_db(prog.outputs[o].gain) + delta
            raw = P.db_to_gain(g)
            prog.outputs[o].gain = raw
            self.ed.ctl.write(("gain", 4 + o), "set_gain", 4 + o, raw)
        self.db = db
        self.settings.setValue("master/db", db)
        self.ed.ctl.edited("gain")
        self.changed.emit(self.db, self.muted)

    def reset(self) -> None:
        """Nouveau programme chargé : le volume général repart de 0 (les gains du programme font foi)."""
        self.db, self.muted = 0.0, False
        self.settings.setValue("master/db", 0.0)
        self.changed.emit(self.db, self.muted)

    def nudge(self, steps: int) -> None:
        self.set_db(self.db + steps * self.step)

    def set_mute(self, on: bool) -> None:
        if on == self.muted:
            return
        outs = self.ed.prog.outputs
        if on:
            self._saved = [o.mute for o in outs]          # on restaure les mutes individuels ensuite
        for k, o in enumerate(outs):
            o.mute = True if on else getattr(self, "_saved", [False] * 4)[k]
            self.ed.ctl.write(("mute", 4 + k), "set_mute", 4 + k, o.mute)
        self.muted = on
        self.ed.ctl.edited("mute")
        self.changed.emit(self.db, self.muted)

    def toggle_mute(self) -> None:
        self.set_mute(not self.muted)


class KnobReader(QObject):
    """Lit les rapports « Consumer Control » du bouton USB (non exclusif)."""
    turned = Signal(int)
    pressed = Signal()
    status = Signal(str)

    def __init__(self):
        super().__init__()
        self._stop = threading.Event()
        self._t: threading.Thread | None = None
        self.last_raw = ""

    def start(self):
        if self._t and self._t.is_alive():
            if not self._stop.is_set():
                return
            self._t.join(0.5)
        self._stop.clear()
        self._t = threading.Thread(target=self._run, daemon=True)
        self._t.start()

    def stop(self):
        self._stop.set()

    @staticmethod
    def find():
        out = []
        for vid, pid in KNOB_IDS:
            for d in hid.enumerate(vid, pid):
                if d["usage_page"] == 0x0C:
                    out.append(d)
        return out

    def _run(self):
        while not self._stop.is_set():
            devs = self.find()
            if not devs:
                self.status.emit("Bouton USB non détecté")
                time.sleep(2)
                continue
            h = hid.device()
            try:
                h.open_path(devs[0]["path"])
            except OSError:
                self.status.emit("Bouton USB occupé")
                time.sleep(2)
                continue
            self.status.emit("Bouton USB connecté")
            prev = 0
            try:
                while not self._stop.is_set():
                    r = h.read(16, 200)
                    if not r:
                        continue
                    self.last_raw = bytes(r).hex(" ")
                    # avec ou sans ID de rapport : on cherche le code d'usage dans les 2 premières positions
                    usage = 0
                    for i in (0, 1):
                        if i + 1 < len(r) and (r[i] | (r[i + 1] << 8)) in (VOL_UP, VOL_DOWN, MUTE, PLAY):
                            usage = r[i] | (r[i + 1] << 8)
                            break
                    if usage and usage != prev:
                        if usage == VOL_UP:
                            self.turned.emit(1)
                        elif usage == VOL_DOWN:
                            self.turned.emit(-1)
                        elif usage in (MUTE, PLAY):
                            self.pressed.emit()
                    prev = usage if usage in (MUTE, PLAY) else 0
            except OSError:
                pass
            finally:
                h.close()


class MqttBridge(QObject):
    """Expose volume, mute et preset à Home Assistant (découverte automatique MQTT)."""
    status = Signal(str)
    command = Signal(str, str)      # type, valeur (exécutés dans le fil Qt)

    BASE = "dsp4x4studio"

    def __init__(self):
        super().__init__()
        self.client = None
        self.connected = False

    def start(self, host, port, user, password):
        self.stop()
        try:
            import paho.mqtt.client as mqtt
        except ImportError:
            self.status.emit("Module paho-mqtt absent"); return
        c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="dsp4x4studio")
        if user:
            c.username_pw_set(user, password or None)
        c.will_set(f"{self.BASE}/availability", "offline", retain=True)
        c.on_connect = self._on_connect
        c.on_message = lambda cl, ud, msg: self.command.emit(msg.topic.split("/")[-2], msg.payload.decode())
        c.on_disconnect = lambda *a: (setattr(self, "connected", False), self.status.emit("MQTT déconnecté"))
        try:
            c.connect_async(host, int(port), 30)
            c.loop_start()
        except Exception as e:  # noqa: BLE001
            self.status.emit(f"MQTT : {e}"); return
        self.client = c

    def stop(self):
        if self.client:
            try:
                self.client.publish(f"{self.BASE}/availability", "offline", retain=True)
                self.client.loop_stop(); self.client.disconnect()
            except Exception:  # noqa: BLE001
                pass
        self.client = None
        self.connected = False

    def _on_connect(self, c, ud, flags, rc, props=None):
        if rc != 0:
            self.status.emit(f"MQTT refusé ({rc})"); return
        self.connected = True
        b = self.BASE
        dev = {"identifiers": ["dsp4x4studio"], "name": "DSP 4x4 Mini", "manufacturer": "the t.racks", "model": "DSP 4x4 Mini",
               "sw_version": "DSP4x4 Studio"}
        av = {"availability_topic": f"{b}/availability"}
        cfgs = {
            "number/dsp4x4/volume": dict(name="Volume", unique_id="dsp4x4_volume", command_topic=f"{b}/volume/set",
                                         state_topic=f"{b}/state", value_template="{{ value_json.volume }}",
                                         min=-60, max=12, step=0.5, unit_of_measurement="dB", icon="mdi:volume-high"),
            "switch/dsp4x4/mute": dict(name="Mute", unique_id="dsp4x4_mute", command_topic=f"{b}/mute/set",
                                       state_topic=f"{b}/state", value_template="{{ 'ON' if value_json.mute else 'OFF' }}",
                                       icon="mdi:volume-off"),
            "select/dsp4x4/preset": dict(name="Preset", unique_id="dsp4x4_preset", command_topic=f"{b}/preset/set",
                                         state_topic=f"{b}/state", value_template="{{ value_json.preset }}",
                                         options=["F00"] + [f"U{i:02d}" for i in range(1, 31)], icon="mdi:tune"),
            "binary_sensor/dsp4x4/clip": dict(name="Saturation", unique_id="dsp4x4_clip", state_topic=f"{b}/clip",
                                              value_template="{{ value_json.state }}", json_attributes_topic=f"{b}/clip",
                                              device_class="problem", icon="mdi:alert-octagon"),
            "binary_sensor/dsp4x4/limit": dict(name="Limiteur actif", unique_id="dsp4x4_limit", state_topic=f"{b}/limit",
                                               value_template="{{ value_json.state }}", json_attributes_topic=f"{b}/limit",
                                               icon="mdi:arrow-collapse-vertical"),
            "binary_sensor/dsp4x4/signal": dict(name="Signal présent", unique_id="dsp4x4_signal", state_topic=f"{b}/signal",
                                                device_class="sound", icon="mdi:music-note"),
            "event/dsp4x4/clip_event": dict(name="Alerte saturation", unique_id="dsp4x4_clip_event", state_topic=f"{b}/clip_event",
                                            event_types=["clip"], icon="mdi:waveform"),
        }
        for path, cfg in cfgs.items():
            cfg.update(av); cfg["device"] = dev
            c.publish(f"homeassistant/{path}/config", json.dumps(cfg), retain=True)
        c.publish(f"{b}/availability", "online", retain=True)
        self._last_state = None
        for t in ("volume", "mute", "preset"):
            c.subscribe(f"{b}/{t}/set")
        self.status.emit("MQTT connecté — entités publiées dans Home Assistant")

    def publish_state(self, volume, mute, slot):
        if self.client and self.connected:
            state = (round(volume, 1), mute, slot)
            if state == getattr(self, "_last_state", None):
                return
            self._last_state = state
            self.client.publish(f"{self.BASE}/state", json.dumps(
                {"volume": round(volume, 1), "mute": mute, "preset": "F00" if slot == 0 else f"U{slot:02d}"}), retain=True)

    def publish_signal(self, on: bool):
        if self.client and self.connected:
            self.client.publish(f"{self.BASE}/signal", "ON" if on else "OFF", retain=True)

    def publish_limit(self, mask: int, names: list[str]):
        if self.client and self.connected:
            self.client.publish(f"{self.BASE}/limit", _limit_payload(mask, names), retain=True)

    def publish_clip(self, on: bool, channel: str = "", level: float = 0.0):
        """Alerte saturation : capteur binaire (ON/OFF) + évènement à chaque nouvelle alerte."""
        if not (self.client and self.connected):
            return
        self.client.publish(f"{self.BASE}/clip", json.dumps({"state": "ON" if on else "OFF", "channel": channel,
                                                              "level_dbfs": round(level, 1)}), retain=True)
        if on:
            self.client.publish(f"{self.BASE}/clip_event", json.dumps({"event_type": "clip", "channel": channel,
                                                                      "level_dbfs": round(level, 1)}))


def _limit_payload(mask, names):
    outs = [names[k] for k in range(4) if mask >> k & 1]
    return json.dumps({"state": "ON" if mask else "OFF", "outputs": outs})


class ClipWatch(QObject):
    """Surveille les vumètres : au-delà du seuil (0 dB = écrêtage réel), alerte une fois par voie toutes les
    `hold` secondes. Suit aussi l'indicateur de saturation des entrées et les limiteurs en action."""
    alert = Signal(int, float)       # voie (0..7, -1 = « une entrée » d'après l'indicateur du DSP), niveau dB
    cleared = Signal()
    limitChanged = Signal(int)       # masque des sorties dont le limiteur agit

    def __init__(self, threshold=-1.0, hold=10.0):
        super().__init__()
        self.threshold, self.hold, self.enabled = threshold, hold, True
        self._last = [-1e9] * 9
        self._active_until = 0.0
        self.limit = 0

    def feed(self, levels):
        lim = getattr(levels, "limit", 0)
        if lim != self.limit:
            self.limit = lim
            self.limitChanged.emit(lim)
        if not self.enabled:
            return
        now = time.monotonic()
        if getattr(levels, "in_clip", False) and not any(lv >= self.threshold for lv in levels[:4]):
            self._active_until = now + self.hold
            if now - self._last[8] >= self.hold:
                self._last[8] = now
                self.alert.emit(-1, max(levels[:4]))
        for ch, lv in enumerate(levels[:8]):
            if lv >= self.threshold:
                self._active_until = now + self.hold
                if now - self._last[ch] >= self.hold:
                    self._last[ch] = now
                    self.alert.emit(ch, lv)
        if self._active_until and now > self._active_until:
            self._active_until = 0.0
            self.cleared.emit()


class SignalWatch(QObject):
    """Présence de signal (octet 26 des vumètres) : passe à « oui » tout de suite, à « non » après `off_delay`
    secondes de silence. Pratique pour allumer / éteindre un ampli via Home Assistant."""
    changed = Signal(bool)

    def __init__(self, off_delay=60.0):
        super().__init__()
        self.off_delay = off_delay
        self.state = False
        self._last_on = 0.0

    def feed(self, levels):
        now = time.monotonic()
        if getattr(levels, "signal", False):
            self._last_on = now
            if not self.state:
                self.state = True; self.changed.emit(True)
        elif self.state and now - self._last_on >= self.off_delay:
            self.state = False; self.changed.emit(False)
