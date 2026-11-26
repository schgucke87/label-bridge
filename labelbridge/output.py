"""Ausgabe an den Labeldrucker.

Backends:
  zpl   – Zebra & kompatible (ZPL II, Grafik per ^GFA), Versand roh an TCP 9100
  raw   – beliebige vorab erzeugte Bytes an TCP 9100 (hier: ZPL)
  cups  – über eine CUPS-Warteschlange (Brother QL, DYMO, TSC … mit Herstellertreiber),
          es wird ein PDF exakt in Etikettengröße übergeben
  file  – nur PNG/PDF/ZPL in ein Verzeichnis schreiben (Test/Vorschau)
"""
from __future__ import annotations

import io
import socket
import subprocess
from pathlib import Path

from PIL import Image

MM = 25.4


def to_zpl(img: Image.Image, darkness: int | None = None) -> bytes:
    img = img.convert("1")
    w, h = img.size
    row_bytes = (w + 7) // 8
    # PIL "1": 1 = weiß; ZPL: 1 = schwarz → invertieren
    raw = bytes(b ^ 0xFF for b in img.tobytes())
    hexdata = raw.hex().upper()
    total = row_bytes * h
    cmds = ["^XA", "^PON", "^LH0,0", f"^PW{w}", f"^LL{h}"]
    if darkness is not None:
        cmds.append(f"~SD{darkness:02d}")
    cmds += [f"^FO0,0^GFA,{total},{total},{row_bytes},{hexdata}^FS", "^XZ"]
    return "\n".join(cmds).encode("ascii")


def to_pdf(img: Image.Image, dpi: int) -> bytes:
    buf = io.BytesIO()
    img.convert("L").save(buf, "PDF", resolution=dpi)
    return buf.getvalue()


def send_tcp(data: bytes, host: str, port: int = 9100, timeout: float = 15.0) -> None:
    with socket.create_connection((host, port), timeout=timeout) as s:
        s.sendall(data)


def send_cups(pdf: bytes, queue: str, width_mm: float, height_mm: float, extra: list[str],
              server: str | None = None) -> None:
    cmd = ["lp", *(["-h", server] if server else []), "-d", queue,
           "-o", f"media=Custom.{width_mm:g}x{height_mm:g}mm",
           "-o", "print-scaling=none", *[a for o in extra for a in ("-o", o)], "-"]
    r = subprocess.run(cmd, input=pdf, capture_output=True)
    if r.returncode:
        raise RuntimeError(f"lp fehlgeschlagen: {r.stderr.decode(errors='replace').strip()}")


def deliver(img: Image.Image, cfg: dict, label: dict, outdir: Path | None) -> str:
    backend = cfg.get("backend", "file")
    dpi = label["dpi"]
    if outdir is not None:
        outdir.mkdir(parents=True, exist_ok=True)
        img.save(outdir / "label.png", dpi=(dpi, dpi))
    if backend == "zpl":
        data = to_zpl(img, cfg.get("darkness"))
        if outdir is not None:
            (outdir / "label.zpl").write_bytes(data)
        if cfg.get("host"):
            send_tcp(data, cfg["host"], int(cfg.get("port", 9100)))
            return f"ZPL an {cfg['host']}:{cfg.get('port', 9100)} gesendet"
        return "ZPL erzeugt (kein host konfiguriert)"
    if backend == "cups":
        send_cups(to_pdf(img, dpi), cfg["queue"], label["width_mm"], label["height_mm"],
                  cfg.get("options", []), cfg.get("server"))
        return f"an CUPS-Warteschlange {cfg['queue']} übergeben"
    if outdir is not None:
        (outdir / "label.pdf").write_bytes(to_pdf(img, dpi))
    return f"Dateien in {outdir} geschrieben"
