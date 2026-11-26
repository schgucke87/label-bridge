"""label-bridge Kommandozeile: ein Dokument direkt verarbeiten (Test, Skripte).

  python -m labelbridge [--config datei.toml] [--out verzeichnis] DOKUMENT

Der Drucker-Dienst selbst: python -m labelbridge.server
"""
from __future__ import annotations

import argparse
import os
import datetime as dt
import sys
from pathlib import Path

from . import rasterin
from .core import load_config, process


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="labelbridge")
    ap.add_argument("document")
    ap.add_argument("--config", default=os.environ.get("LB_CONFIG", "/etc/label-bridge/config.toml"))
    ap.add_argument("--out", help="Ausgabe-/Archivverzeichnis (Standard: archive.dir/<Zeitstempel>)")
    a = ap.parse_args(argv)

    cfg = load_config(a.config)
    data = Path(a.document).read_bytes()
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    outdir = Path(a.out) if a.out else Path(cfg["archive"]["dir"]) / stamp
    outdir.mkdir(parents=True, exist_ok=True)
    if cfg["archive"].get("keep_input"):
        (outdir / ("input" + {"application/pdf": ".pdf"}.get(rasterin.sniff(data), ".bin"))).write_bytes(data)

    log = lambda m: print(f"INFO: {m}", file=sys.stderr, flush=True)  # noqa: E731
    try:
        log(process(data, cfg, outdir, log))
        return 0
    except Exception as e:  # noqa: BLE001
        print(f"ERROR: {e}", file=sys.stderr, flush=True)
        (outdir / "error.txt").write_text(str(e))
        return 1


if __name__ == "__main__":
    sys.exit(main())
