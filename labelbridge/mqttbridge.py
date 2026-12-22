"""MQTT: Status melden, Befehle empfangen, Druckersteckdose schalten.

Topics (Präfix standardmäßig „label-bridge“):
  <p>/status              online | offline               (retained, Last Will)
  <p>/state               idle | printing                (retained)
  <p>/job                 JSON des letzten Jobs          (retained)
  <p>/job/state           fertig | Fehler | …            (retained)
  <p>/power/state         ON | OFF – Strom angefordert   (retained)
  <p>/printer/reachable   ON | OFF – Drucker-Port offen  (retained)
  <p>/cmd/power           ON | OFF  → Steckdose schalten
  <p>/cmd/test_print      beliebig  → Testdruck
  <p>/cmd/reprint         beliebig  → letzten Job erneut drucken

Mit Home-Assistant-Discovery entsteht automatisch ein Gerät mit Schalter „Drucker-Strom“,
Sensoren und Knöpfen. Ohne eigenes Schalt-Topic kann eine HA-Automation am Schalter
„Drucker-Strom“ die echte Steckdose mitschalten.
"""
from __future__ import annotations

import json
import logging
import threading
import time

from .output import reachable

log = logging.getLogger("label-bridge")


class MqttBridge:
    def __init__(self, get_cfg, uuid: str, commands: dict):
        self.get_cfg = get_cfg  # liefert jeweils die aktuelle Konfiguration
        self.uuid = uuid
        self.commands = commands  # {"test_print": fn, "reprint": fn, "power": fn(on: bool)}
        self.client = None
        self.connected = False
        self.error = ""
        self._key = None
        self._retained: dict[str, str] = {}
        self.lock = threading.Lock()

    # ---------------------------------------------------------- Verbindung
    @property
    def prefix(self) -> str:
        return (self.get_cfg()["mqtt"].get("prefix") or "label-bridge").strip("/")

    def reconfigure(self) -> None:
        """Nach Einstellungsänderung: nur neu verbinden, wenn sich MQTT-Werte geändert haben."""
        m = self.get_cfg()["mqtt"]
        key = json.dumps(m, sort_keys=True, default=str)
        if key == self._key:
            if self.connected:
                self._discovery()
            return
        self._key = key
        self.stop()
        if m.get("enabled") and m.get("host"):
            self.start()

    def start(self) -> None:
        try:
            import paho.mqtt.client as mqtt
        except ImportError:
            self.error = "paho-mqtt nicht installiert"
            log.warning(self.error)
            return
        m = self.get_cfg()["mqtt"]
        c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"label-bridge-{self.uuid[:8]}")
        if m.get("username"):
            c.username_pw_set(m["username"], m.get("password") or None)
        c.will_set(f"{self.prefix}/status", "offline", qos=1, retain=True)
        c.on_connect = self._on_connect
        c.on_disconnect = self._on_disconnect
        c.on_message = self._on_message
        c.reconnect_delay_set(2, 60)
        self.client, self.error = c, ""
        try:
            c.connect_async(m["host"], int(m.get("port") or 1883), keepalive=60)
            c.loop_start()
            log.info("MQTT: verbinde mit %s:%s", m["host"], m.get("port") or 1883)
        except Exception as e:  # noqa: BLE001
            self.error = str(e)
            log.warning("MQTT-Verbindung fehlgeschlagen: %s", e)

    def stop(self) -> None:
        c, self.client = self.client, None
        if c is None:
            return
        try:
            if self.connected:
                c.publish(f"{self.prefix}/status", "offline", qos=1, retain=True).wait_for_publish(2)
            c.disconnect()
            c.loop_stop()
        except Exception:  # noqa: BLE001
            pass
        self.connected = False

    def _on_connect(self, client, _ud, _flags, reason, _props=None):
        if getattr(reason, "is_failure", False):
            self.connected, self.error = False, f"Broker lehnt ab: {reason}"
            log.warning("MQTT: %s", self.error)
            return
        self.connected, self.error = True, ""
        log.info("MQTT verbunden")
        p = self.prefix
        client.publish(f"{p}/status", "online", qos=1, retain=True)
        for topic, payload in self._retained.items():
            client.publish(topic, payload, qos=1, retain=True)
        client.subscribe(f"{p}/cmd/#", qos=1)
        self._discovery()

    def _on_disconnect(self, _client, _ud, _flags, reason, _props=None):
        self.connected = False
        if self.client is not None:
            self.error = f"getrennt ({reason})"

    def _on_message(self, _client, _ud, msg):
        cmd = msg.topic.rsplit("/", 1)[-1]
        payload = msg.payload.decode("utf-8", "replace").strip()
        log.info("MQTT-Befehl %s: %s", cmd, payload[:40])
        fn = self.commands.get(cmd)
        if fn is None:
            return
        if cmd == "power":
            arg = payload.upper() in ("ON", "1", "TRUE", "EIN")
            threading.Thread(target=fn, args=(arg,), daemon=True).start()
        else:
            threading.Thread(target=fn, daemon=True).start()

    # ---------------------------------------------------------- Senden
    def publish(self, topic: str, payload, retain: bool = False, absolute: bool = False) -> bool:
        if not isinstance(payload, str):
            payload = json.dumps(payload, ensure_ascii=False)
        full = topic if absolute else f"{self.prefix}/{topic}"
        if retain:
            self._retained[full] = payload
        c = self.client
        if c is None or not self.connected:
            return False
        c.publish(full, payload, qos=1, retain=retain)
        return True

    def _discovery(self) -> None:
        m = self.get_cfg()["mqtt"]
        if not m.get("discovery") or not self.connected:
            return
        cfg, p = self.get_cfg(), self.prefix
        dp = (m.get("discovery_prefix") or "homeassistant").strip("/")
        node = f"label_bridge_{self.uuid[:8]}"
        device = {"identifiers": [node], "name": "label-bridge", "manufacturer": "label-bridge",
                  "model": "Virtueller Etikettendrucker",
                  "configuration_url": f"http://{_local_hint(cfg)}:{cfg['server']['port']}/"}
        avail = {"availability_topic": f"{p}/status"}
        entities = {
            ("switch", "power"): {"name": "Drucker-Strom", "icon": "mdi:printer-pos",
                                  "state_topic": f"{p}/power/state", "command_topic": f"{p}/cmd/power",
                                  "payload_on": "ON", "payload_off": "OFF"},
            ("binary_sensor", "reachable"): {"name": "Drucker erreichbar", "device_class": "connectivity",
                                             "state_topic": f"{p}/printer/reachable"},
            ("sensor", "state"): {"name": "Status", "icon": "mdi:printer", "state_topic": f"{p}/state"},
            ("sensor", "last_job"): {"name": "Letzter Druckjob", "icon": "mdi:label-outline",
                                     "state_topic": f"{p}/job/state", "json_attributes_topic": f"{p}/job"},
            ("button", "test_print"): {"name": "Testdruck", "icon": "mdi:printer-check",
                                       "command_topic": f"{p}/cmd/test_print"},
            ("button", "reprint"): {"name": "Letztes Etikett neu drucken", "icon": "mdi:printer-pos-refresh",
                                    "command_topic": f"{p}/cmd/reprint"},
        }
        for (comp, oid), conf in entities.items():
            conf = {**conf, **avail, "unique_id": f"{node}_{oid}", "object_id": f"label_bridge_{oid}",
                    "device": device}
            self.client.publish(f"{dp}/{comp}/{node}/{oid}/config", json.dumps(conf, ensure_ascii=False),
                                qos=1, retain=True)

    def status(self) -> str:
        m = self.get_cfg()["mqtt"]
        if not m.get("enabled"):
            return "aus"
        if self.connected:
            return "verbunden"
        return self.error or "verbinde …"


def _local_hint(cfg: dict) -> str:
    ip = cfg["server"].get("advertise_ip")
    if ip:
        return str(ip).split(",")[0].strip()
    try:
        from .server import lan_addresses
        ips = lan_addresses()
        return ips[0] if ips else "localhost"
    except Exception:  # noqa: BLE001
        return "localhost"


class Power:
    """Druckersteckdose: vor dem Druck einschalten, nach X Minuten Leerlauf ausschalten."""

    def __init__(self, get_cfg, bridge: MqttBridge):
        self.get_cfg, self.bridge = get_cfg, bridge
        self.on = False
        self.on_since = 0.0
        self.lock = threading.RLock()
        self.timer: threading.Timer | None = None

    def _cancel(self) -> None:
        if self.timer:
            self.timer.cancel()
            self.timer = None

    def set(self, on: bool, reason: str = "") -> None:
        cfg = self.get_cfg()
        pc = cfg["power"]
        with self.lock:
            if on and not self.on:
                self.on_since = time.time()
            self.on = on
            topic = pc.get("on_topic") if on else (pc.get("off_topic") or pc.get("on_topic"))
            payload = pc.get("on_payload", "ON") if on else pc.get("off_payload", "OFF")
            sent = True
            if topic:
                sent = self.bridge.publish(topic, payload, absolute=True)
            self.bridge.publish("power/state", "ON" if on else "OFF", retain=True)
            log.info("Drucker-Strom %s%s%s", "EIN" if on else "AUS", f" ({reason})" if reason else "",
                     "" if sent else " – MQTT nicht verbunden!")
            if not on:
                self._cancel()

    def manual(self, on: bool) -> None:
        """Schalter aus Home Assistant / Weboberfläche. „Ein“ geht nach Leerlaufzeit wieder aus."""
        with self.lock:
            self._cancel()
            self.set(on, "manuell")
            if on:
                self.schedule_off()

    def ensure_on(self, log_fn=None, cfg: dict | None = None) -> None:
        """cfg: Profil-Konfiguration des Jobs (für Drucker-IP); Stromeinstellungen sind global."""
        pc = self.get_cfg()["power"]
        out = (cfg or self.get_cfg())["output"]
        if not pc.get("enabled"):
            return
        with self.lock:
            self._cancel()
            if not self.on:
                self.set(True, "Druckjob")
                if log_fn:
                    log_fn("Drucker wird per MQTT eingeschaltet")
            since = self.on_since
        # auf Drucker warten (außerhalb des Locks, damit HA-Befehle nicht blockieren)
        deadline = since + float(pc.get("wait_timeout_s") or 60)
        host = out.get("host") if out.get("backend") == "zpl" else None
        if host:
            while not reachable(host, out.get("port") or 9100, timeout=1.0):
                if time.time() > deadline:
                    raise RuntimeError(f"Drucker {host} nach {pc.get('wait_timeout_s')} s nicht erreichbar")
                time.sleep(1)
        wait = since + float(pc.get("boot_delay_s") or 0) - time.time()
        if wait > 0:
            if log_fn:
                log_fn(f"warte {wait:.0f} s, bis der Drucker bereit ist")
            time.sleep(wait)

    def schedule_off(self) -> None:
        pc = self.get_cfg()["power"]
        minutes = float(pc.get("off_after_min") or 0)
        with self.lock:
            self._cancel()
            if not pc.get("enabled") or minutes <= 0 or not self.on:
                return
            self.timer = threading.Timer(minutes * 60, self.set, args=(False, f"{minutes:g} min Leerlauf"))
            self.timer.daemon = True
            self.timer.start()
