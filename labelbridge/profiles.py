"""Profile = virtuelle Drucker.

Jedes Profil erscheint auf dem Handy als eigener Drucker und hat eigene Etikett-, Erkennungs-
und Druckereinstellungen. MQTT, Strom, Archiv und Standort gelten global.

Konfiguration je Profil = Ausgangswerte (Standard → config.toml → LB_*-Umgebungsvariablen)
→ globale Overrides → Profil-Overrides. Gespeichert wird in settings.json (Version 2):

    {"version": 2,
     "global":   {"mqtt": {...}, "power": {...}, ...},
     "profiles": [{"id": "dhl", "overrides": {...}}, {"id": "hermes", "overrides": {...}}]}

Eine settings.json aus Version 1 (flach) wird beim Laden automatisch übernommen.
"""
from __future__ import annotations

import copy
import json
import os
import re
import threading
from pathlib import Path

from . import settings

DEFAULT_ID = "dhl"
PROFILE_KEYS = settings.PROFILE_SECTIONS


def slugify(name: str) -> str:
    trans = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss", "Ä": "ae", "Ö": "oe", "Ü": "ue"})
    slug = re.sub(r"[^a-z0-9]+", "-", name.translate(trans).lower()).strip("-")[:40] or "profil"
    return slug if not slug.isdigit() else f"p-{slug}"


def split_overrides(flat: dict) -> tuple[dict, dict]:
    """Overrides in (global, profil) aufteilen. server.name gehört zum Profil."""
    glob, prof = {}, {}
    for sec, vals in flat.items():
        if not isinstance(vals, dict):
            continue
        for k, v in vals.items():
            target = prof if sec in PROFILE_KEYS or (sec == "server" and k == "name") else glob
            target.setdefault(sec, {})[k] = v
    return glob, prof


class Store:
    def __init__(self, base: dict, path: Path | None):
        self.base = base
        self.path = path
        self.lock = threading.RLock()
        self.global_overrides: dict = {}
        self.profiles: list[dict] = []  # [{"id": ..., "overrides": {...}}]
        self.load()

    # ------------------------------------------------------------ Laden/Speichern
    def load(self) -> None:
        data = {}
        if self.path:
            try:
                data = json.loads(self.path.read_text())
            except (OSError, ValueError):
                data = {}
        if not isinstance(data, dict):
            data = {}
        if data.get("version") == 2:
            self.global_overrides = data.get("global") or {}
            self.profiles = [p for p in data.get("profiles") or [] if isinstance(p, dict) and p.get("id")]
        else:  # Version 1: flache Overrides → global + DHL-Profil
            self.global_overrides, prof = split_overrides(data)
            self.profiles = [{"id": DEFAULT_ID, "overrides": prof}]
        if not any(p["id"] == DEFAULT_ID for p in self.profiles):
            self.profiles.insert(0, {"id": DEFAULT_ID, "overrides": {}})
        for p in self.profiles:
            p.setdefault("overrides", {})

    def save(self) -> None:
        if not self.path:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"version": 2, "global": self.global_overrides, "profiles": self.profiles},
                                  indent=2, ensure_ascii=False))
        os.replace(tmp, self.path)

    # ------------------------------------------------------------ Konfigurationen
    def global_base(self) -> dict:
        return self.base

    def global_cfg(self) -> dict:
        return settings.apply(self.base, self.global_overrides)

    def profile_base(self, pid: str) -> dict:
        """Ausgangswerte eines Profils (ohne dessen eigene Overrides)."""
        return self.global_cfg()

    def cfg(self, pid: str) -> dict:
        p = self.get(pid)
        cfg = settings.apply(self.global_cfg(), p["overrides"] if p else {})
        cfg["profile"]["id"] = pid
        return cfg

    def ids(self) -> list[str]:
        return [p["id"] for p in self.profiles]

    def get(self, pid: str) -> dict | None:
        return next((p for p in self.profiles if p["id"] == pid), None)

    def name(self, pid: str) -> str:
        return self.cfg(pid)["server"]["name"]

    # ------------------------------------------------------------ Ändern
    def set_global(self, overrides: dict) -> None:
        with self.lock:
            self.global_overrides = overrides
            self.save()

    def set_profile(self, pid: str, overrides: dict) -> None:
        with self.lock:
            p = self.get(pid)
            if p is None:
                raise KeyError(pid)
            p["overrides"] = overrides
            self.save()

    def unique_id(self, name: str) -> str:
        base = slugify(name)
        pid, n = base, 2
        while self.get(pid) is not None:
            pid, n = f"{base}-{n}", n + 1
        return pid

    def unique_name(self, name: str) -> str:
        names = {self.name(p) for p in self.ids()}
        new, n = name, 2
        while new in names:
            new, n = f"{name} {n}", n + 1
        return new

    def create(self, name: str, template: str = "region", copy_from: str | None = None) -> str:
        """Neues Profil. template: region | page | auto | copy (copy_from = Profil-ID)."""
        with self.lock:
            name = self.unique_name(name.strip() or "Neues Etikett")
            pid = self.unique_id(name)
            if template == "copy" and copy_from and self.get(copy_from):
                ov = copy.deepcopy(self.get(copy_from)["overrides"])
            else:
                # Druckerverbindung vom DHL-Profil übernehmen – meist derselbe Labeldrucker
                src = self.get(DEFAULT_ID)["overrides"]
                ov = {k: copy.deepcopy(src[k]) for k in ("output",) if k in src}
                dpi = src.get("label", {}).get("dpi")
                if dpi:
                    ov["label"] = {"dpi": dpi}
                det = {"method": template if template in ("auto", "region", "page") else "region"}
                if det["method"] == "region":
                    det.update(region_x_mm=0.0, region_y_mm=0.0, region_w_mm=105.0, region_h_mm=148.5,
                               region_trim=True)
                if det["method"] == "page":
                    ov.setdefault("label", {}).update(rotate="auto-cw")
                ov["detect"] = det
            ov.setdefault("server", {})["name"] = name
            self.profiles.append({"id": pid, "overrides": ov})
            self.save()
            return pid

    def delete(self, pid: str) -> bool:
        if pid == DEFAULT_ID:
            return False
        with self.lock:
            before = len(self.profiles)
            self.profiles = [p for p in self.profiles if p["id"] != pid]
            self.save()
            return len(self.profiles) < before

    # ------------------------------------------------------------ Beispielseiten für den Seiten-Editor
    def sample_path(self, pid: str) -> Path | None:
        if not self.path:
            return None
        return self.path.parent / "samples" / f"{pid}.bin"

    def sample(self, pid: str) -> bytes | None:
        p = self.sample_path(pid)
        return p.read_bytes() if p and p.exists() else None

    def set_sample(self, pid: str, data: bytes) -> None:
        p = self.sample_path(pid)
        if p is None:
            raise RuntimeError("Kein Speicherort für Beispielseiten")
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
