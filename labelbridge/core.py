"""Kern: Druckjob (PDF/Raster) → Etikett erkennen → zuschneiden → ausgeben."""
from __future__ import annotations

import os
import shutil
import time
import tomllib
from pathlib import Path

from . import detect, layout, output, rasterin

DEFAULTS = {
    "server": {"name": "DHL Etikett", "port": 8631, "location": "", "mdns": True, "advertise_ip": ""},
    "label": {"width_mm": 103.0, "height_mm": 199.0, "dpi": 203, "rotate": "auto",
              "mode": "fit", "scale_percent": 100.0, "threshold": 150,
              "offset_x_mm": 0.0, "offset_y_mm": 0.0},
    "detect": {"method": "auto", "pick": "auto", "margin_mm": 0.5, "on_fail": "error",
               "region_x_mm": 0.0, "region_y_mm": 0.0, "region_w_mm": 210.0, "region_h_mm": 148.5,
               "region_trim": True, "region_pages": "first"},
    "profile": {"enabled": True},
    "output": {"backend": "zpl", "host": "", "port": 9100, "darkness": "", "speed": "",
               "queue": "", "server": ""},
    "archive": {"dir": "/var/spool/label-bridge/jobs", "keep_input": True, "keep_days": 30},
    "web": {"password": ""},
    "mqtt": {"enabled": False, "host": "", "port": 1883, "username": "", "password": "",
             "prefix": "label-bridge", "discovery": True, "discovery_prefix": "homeassistant"},
    "power": {"enabled": False, "on_topic": "", "on_payload": "ON", "off_topic": "", "off_payload": "OFF",
              "boot_delay_s": 10, "wait_timeout_s": 60, "off_after_min": 10},
}


def _coerce(raw: str, default):
    if isinstance(default, bool) or raw.lower() in ("true", "false", "yes", "no", "on", "off"):
        return raw.lower() in ("1", "true", "yes", "on")
    if isinstance(default, int) and not isinstance(default, bool):
        return int(float(raw))
    if isinstance(default, float):
        return float(raw.replace(",", "."))
    if isinstance(default, str):  # Textfelder (Passwörter, Hosts …) bleiben Text
        return raw
    try:  # unbekannte Schlüssel (z. B. output.port): Zahl, wenn möglich
        return int(raw)
    except ValueError:
        return raw


def load_config(path: str | None, environ=os.environ) -> dict:
    """Standardwerte ← TOML-Datei ← Umgebungsvariablen LB_<ABSCHNITT>_<SCHLÜSSEL>.

    Beispiel: LB_OUTPUT_HOST=192.168.1.50, LB_LABEL_DPI=300, LB_SERVER_NAME="DHL Etikett".
    Leere Variablen werden ignoriert (praktisch für Unraid-Vorlagen).
    """
    cfg = {k: dict(v) for k, v in DEFAULTS.items()}
    if path and Path(path).exists():
        with open(path, "rb") as f:
            for k, v in tomllib.load(f).items():
                cfg.setdefault(k, {}).update(v)
    for name, raw in environ.items():
        if not name.startswith("LB_") or name == "LB_CONFIG" or raw.strip() == "":
            continue
        section, _, key = name[3:].lower().partition("_")
        if section in cfg and key:
            cfg[section][key] = _coerce(raw.strip(), cfg[section].get(key))
    if isinstance(cfg["output"].get("options"), str):
        cfg["output"]["options"] = [o for o in cfg["output"]["options"].split() if o]
    return cfg


def prune_archive(cfg: dict) -> int:
    """Job-Ordner löschen, die älter als archive.keep_days sind (0 = nie)."""
    days = float(cfg["archive"].get("keep_days") or 0)
    root = Path(cfg["archive"]["dir"])
    if days <= 0 or not root.is_dir():
        return 0
    limit, n = time.time() - days * 86400, 0
    for d in root.iterdir():
        if d.is_dir() and d.stat().st_mtime < limit:
            shutil.rmtree(d, ignore_errors=True)
            n += 1
    return n


def needs_printer(cfg: dict) -> bool:
    """True, wenn die Ausgabe wirklich an einen Drucker geht (nicht nur Dateien)."""
    out = cfg["output"]
    return (out.get("backend") == "zpl" and bool(out.get("host"))) or out.get("backend") == "cups"


def render_label(img, src_dpi: float, cfg: dict, rotate: str | None = None, mode: str | None = None):
    lab = cfg["label"]
    return layout.compose(img, src_dpi, width_mm=lab["width_mm"], height_mm=lab["height_mm"],
                          dpi=lab["dpi"], rotate=rotate or lab["rotate"], mode=mode or lab["mode"],
                          threshold=lab["threshold"], offset_x_mm=lab["offset_x_mm"],
                          offset_y_mm=lab["offset_y_mm"], scale_percent=lab.get("scale_percent", 100))


def process(data: bytes, cfg: dict, outdir: Path | None, log=print, copies: int = 1,
            before_output=None) -> str:
    """before_output: wird einmal vor der ersten Ausgabe aufgerufen (z. B. Drucker einschalten)."""
    lab = cfg["label"]
    pages = rasterin.load(data, dpi=lab["dpi"])
    log(f"{len(pages)} Seite(n), Format {rasterin.sniff(data)}")
    results = []
    det = cfg["detect"]
    if det.get("method") in ("region", "page") and det.get("region_pages", "first") == "first":
        pages = pages[:1]
    for i, page in enumerate(pages, 1):
        region = detect.find(page.image, page.dpi, det)
        if region is None:
            msg = f"Seite {i}: kein Etikett erkannt"
            if cfg["detect"]["on_fail"] == "skip":
                log(msg + " – übersprungen")
                continue
            if cfg["detect"]["on_fail"] == "fit-page":
                crop, rotate, mode = page.image, "auto", "fit"
            else:
                raise RuntimeError(msg)
        else:
            l, t, r, b = region.box
            mm = lambda px: px / page.dpi * 25.4  # noqa: E731
            log(f"Seite {i}: {region.reason}; Ausschnitt {mm(r - l):.0f}×{mm(b - t):.0f} mm")
            crop, rotate, mode = page.image.crop(region.box), lab["rotate"], lab["mode"]
        img = render_label(crop, page.dpi, cfg, rotate, mode)
        pdir = outdir / f"page{i}" if outdir and len(pages) > 1 else outdir
        if before_output is not None and needs_printer(cfg):
            before_output()
            before_output = None
        for _ in range(copies):
            results.append(output.deliver(img, cfg["output"], lab, pdir))
    if not results:
        raise RuntimeError("Nichts zu drucken")
    return "; ".join(results)
