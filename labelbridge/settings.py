"""Einstellungen aus der Weboberfläche.

Reihenfolge (spätere gewinnen): Standardwerte → config.toml → Umgebungsvariablen LB_* →
settings.json (in der Weboberfläche gespeichert). In settings.json landen nur Werte, die
vom Ausgangsstand abweichen; „Zurücksetzen“ löscht die Datei.
"""
from __future__ import annotations

import copy
import json
import os
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Field:
    section: str
    key: str
    kind: str  # text | int | float | bool | choice | password | optint
    label: str
    help: str = ""
    choices: list[tuple[str, str]] = field(default_factory=list)
    min: float | None = None
    max: float | None = None
    step: str = "any"
    restart: bool = False

    @property
    def name(self) -> str:
        return f"{self.section}.{self.key}"


@dataclass
class Group:
    id: str
    title: str
    intro: str
    fields: list[Field]


GROUPS = [
    Group("label", "Etikett", "Format, Position und Größe des gedruckten Etiketts.", [
        Field("label", "width_mm", "float", "Breite (mm)", "DHL: 103 × 199 mm, 4×8 Zoll: 101.6 × 203.2",
              min=20, max=120, step="0.1"),
        Field("label", "height_mm", "float", "Höhe (mm)", min=20, max=300, step="0.1"),
        Field("label", "offset_x_mm", "float", "Versatz X (mm)", "+ nach rechts, − nach links",
              min=-30, max=30, step="0.1"),
        Field("label", "offset_y_mm", "float", "Versatz Y (mm)", "+ nach unten, − nach oben",
              min=-30, max=30, step="0.1"),
        Field("label", "scale_percent", "float", "Skalierung (%)",
              "Zusätzlich vergrößern/verkleinern, z. B. 97 für etwas mehr Rand", min=50, max=150, step="0.5"),
        Field("label", "mode", "choice", "Größe", choices=[
            ("fit", "auf Etikett einpassen (empfohlen)"), ("actual", "Originalgröße 1:1")]),
        Field("label", "rotate", "choice", "Drehung", choices=[
            ("auto", "automatisch (Strichcodes unten)"), ("cw", "90° im Uhrzeigersinn"),
            ("ccw", "90° gegen den Uhrzeigersinn"), ("180", "180°"), ("none", "nicht drehen")]),
        Field("label", "threshold", "int", "Schwarz/Weiß-Schwelle",
              "0–255; höher = fetter, niedriger = feiner", min=50, max=250, step="1"),
    ]),
    Group("output", "Drucker", "Wohin das Etikett geschickt wird.", [
        Field("output", "backend", "choice", "Ausgabe", choices=[
            ("zpl", "ZPL über Netzwerk (Zebra & kompatible)"), ("cups", "CUPS-Warteschlange"),
            ("file", "nur Vorschau, nicht drucken")]),
        Field("output", "host", "text", "Drucker-IP",
              "Zebra im Netz: seine IP. Zebra per USB an der FRITZ!Box: IP der FRITZ!Box. Leer = nur Vorschau."),
        Field("output", "port", "int", "Port", "Raw-Port, fast immer 9100", min=1, max=65535, step="1"),
        Field("label", "dpi", "choice", "Auflösung", choices=[("203", "203 dpi"), ("300", "300 dpi"),
                                                               ("600", "600 dpi")]),
        Field("output", "darkness", "optint", "Druckdichte",
              "0–30 (ZPL ~SD). Leer = Einstellung am Drucker.", min=0, max=30, step="1"),
        Field("output", "speed", "optint", "Geschwindigkeit (Zoll/s)",
              "2–6 (ZPL ^PR); langsamer = sauberere Strichcodes. Leer = Druckereinstellung.",
              min=1, max=14, step="1"),
        Field("output", "queue", "text", "CUPS-Warteschlange", "Nur bei Ausgabe = CUPS"),
        Field("output", "server", "text", "CUPS-Server", "Nur bei CUPS, z. B. 192.168.178.10:631"),
    ]),
    Group("power", "Strom über Smart Home", "Druckersteckdose per MQTT vor dem Druck ein- und danach "
          "wieder ausschalten. Braucht eine MQTT-Verbindung (unten).", [
        Field("power", "enabled", "bool", "Automatisch schalten"),
        Field("power", "on_topic", "text", "Topic zum Einschalten",
              "Direkt die Steckdose, z. B. Tasmota: cmnd/zebra/POWER · zigbee2mqtt: zigbee2mqtt/Zebra/set. "
              "Leer = nur über Home Assistant (Schalter „Drucker-Strom“)."),
        Field("power", "on_payload", "text", "Nachricht „ein“", "Tasmota: ON · zigbee2mqtt: {\"state\":\"ON\"}"),
        Field("power", "off_topic", "text", "Topic zum Ausschalten", "Leer = gleiches Topic wie oben"),
        Field("power", "off_payload", "text", "Nachricht „aus“", "Tasmota: OFF · zigbee2mqtt: {\"state\":\"OFF\"}"),
        Field("power", "boot_delay_s", "int", "Startzeit des Druckers (s)",
              "So lange nach dem Einschalten warten. Bei USB an der FRITZ!Box eher 15–20 s.",
              min=0, max=180, step="1"),
        Field("power", "wait_timeout_s", "int", "Max. Wartezeit auf Drucker (s)", min=5, max=300, step="1"),
        Field("power", "off_after_min", "int", "Ausschalten nach (min)",
              "Minuten nach dem letzten Druck. 0 = nie automatisch aus.", min=0, max=1440, step="1"),
    ]),
    Group("mqtt", "MQTT", "Verbindung zum MQTT-Broker (z. B. Mosquitto in Home Assistant).", [
        Field("mqtt", "enabled", "bool", "MQTT aktiv"),
        Field("mqtt", "host", "text", "Broker", "IP oder Hostname, z. B. 192.168.178.20"),
        Field("mqtt", "port", "int", "Port", min=1, max=65535, step="1"),
        Field("mqtt", "username", "text", "Benutzer"),
        Field("mqtt", "password", "password", "Passwort", "Leer lassen = unverändert"),
        Field("mqtt", "prefix", "text", "Topic-Präfix", "Status, Jobs und Befehle unter <Präfix>/…"),
        Field("mqtt", "discovery", "bool", "Home-Assistant-Discovery",
              "Legt in Home Assistant automatisch ein Gerät mit Schalter, Sensoren und Knöpfen an."),
        Field("mqtt", "discovery_prefix", "text", "Discovery-Präfix", "Standard: homeassistant"),
    ]),
    Group("detect", "Erkennung", "Wie das Etikett auf der A4-Seite gefunden wird.", [
        Field("detect", "pick", "choice", "Etikett-Bereich", choices=[
            ("auto", "automatisch (Hälfte mit Strichcodes)"), ("top", "obere Hälfte"),
            ("bottom", "untere Hälfte"), ("left", "linke Hälfte"), ("right", "rechte Hälfte")]),
        Field("detect", "on_fail", "choice", "Wenn nichts erkannt wird", choices=[
            ("error", "nicht drucken, Fehler anzeigen"), ("fit-page", "ganze Seite verkleinert drucken"),
            ("skip", "Seite überspringen")]),
        Field("detect", "margin_mm", "float", "Rand um den Ausschnitt (mm)", min=0, max=10, step="0.1"),
    ]),
    Group("server", "Allgemein", "", [
        Field("server", "name", "text", "Druckername", "So erscheint der Drucker auf dem Handy.", restart=True),
        Field("server", "location", "text", "Standort", restart=True),
        Field("archive", "keep_days", "int", "Jobs aufbewahren (Tage)", "0 = nie löschen",
              min=0, max=3650, step="1"),
        Field("archive", "keep_input", "bool", "Original-PDF speichern",
              "Nötig für „Neu drucken“ und die Vorschau mit geänderten Einstellungen."),
    ]),
]
FIELDS = [f for g in GROUPS for f in g.fields]


def settings_path(config_path: str | None) -> Path:
    if os.environ.get("LB_SETTINGS"):
        return Path(os.environ["LB_SETTINGS"])
    base = Path(config_path).parent if config_path else Path(".")
    return base / "settings.json"


def load_overrides(path: Path) -> dict:
    try:
        data = json.loads(path.read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_overrides(path: Path, overrides: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(overrides, indent=2, ensure_ascii=False))
    os.replace(tmp, path)


def apply(base: dict, overrides: dict) -> dict:
    cfg = copy.deepcopy(base)
    for sec, vals in overrides.items():
        if isinstance(vals, dict):
            cfg.setdefault(sec, {}).update(vals)
    return cfg


def _parse(f: Field, raw: str | None, current):
    if f.kind == "bool":
        return raw is not None and raw not in ("", "0", "off", "false")
    raw = (raw or "").strip()
    if f.kind == "password":
        return current if raw == "" else raw
    if f.kind in ("text",):
        return raw
    if f.kind == "choice":
        allowed = [c for c, _ in f.choices]
        if raw not in allowed:
            raise ValueError("ungültige Auswahl")
        return int(raw) if f.key == "dpi" else raw
    if f.kind == "optint" and raw == "":
        return ""
    try:
        val = float(raw.replace(",", "."))
    except ValueError:
        raise ValueError("keine Zahl") from None
    if f.min is not None and val < f.min or f.max is not None and val > f.max:
        raise ValueError(f"erlaubt: {f.min:g} bis {f.max:g}")
    return int(round(val)) if f.kind in ("int", "optint") else val


def parse_form(form: dict[str, str], current: dict, base: dict) -> tuple[dict, dict, dict[str, str]]:
    """Formular → (neue effektive Konfiguration, Overrides relativ zu base, Fehler je Feld)."""
    cfg = copy.deepcopy(current)
    errors: dict[str, str] = {}
    for f in FIELDS:
        try:
            cfg[f.section][f.key] = _parse(f, form.get(f.name), current[f.section].get(f.key))
        except ValueError as e:
            errors[f.name] = str(e)
    overrides: dict = {}
    for f in FIELDS:
        new, old = cfg[f.section].get(f.key), base.get(f.section, {}).get(f.key)
        if new != old and not (isinstance(new, (int, float)) and isinstance(old, (int, float)) and
                               float(new) == float(old)):
            overrides.setdefault(f.section, {})[f.key] = new
    return cfg, overrides, errors
