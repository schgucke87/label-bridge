"""Virtueller IPP-Everywhere-Drucker.

Android (Standard-Druckdienst, ohne Zusatz-App), iOS (AirPrint) und Desktop-Systeme
finden den Drucker per mDNS/DNS-SD und schicken die A4-Seite als PDF oder Raster.
Jeder Job läuft durch labelbridge.process() und landet auf dem Labeldrucker.

Start:  python -m labelbridge.server [--config /etc/label-bridge/config.toml]
"""
from __future__ import annotations

import argparse
import os
import datetime as dt
import html
import io
import logging
import queue
import signal
import socket
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import ipp
from .core import load_config, process, prune_archive
from .ipp import Attr

log = logging.getLogger("label-bridge")

FORMATS = ["application/pdf", "image/pwg-raster", "image/urf", "image/jpeg", "application/octet-stream"]
A4 = (21000, 29700)  # 1/100 mm
OPS = [ipp.PRINT_JOB, ipp.VALIDATE_JOB, ipp.CREATE_JOB, ipp.SEND_DOCUMENT, ipp.CANCEL_JOB,
       ipp.GET_JOB_ATTRIBUTES, ipp.GET_JOBS, ipp.GET_PRINTER_ATTRIBUTES, ipp.CANCEL_MY_JOBS,
       ipp.CLOSE_JOB, ipp.IDENTIFY_PRINTER]
# job-state
PENDING, HELD, PROCESSING, STOPPED, CANCELED, ABORTED, COMPLETED = 3, 4, 5, 6, 7, 8, 9


def _media_col(source: bool = True) -> list[Attr]:
    m = ipp.coll(media_size=(ipp.BEGIN_COLL, [ipp.coll(x_dimension=(ipp.INTEGER, A4[0]),
                                                       y_dimension=(ipp.INTEGER, A4[1]))]),
                 media_bottom_margin=(ipp.INTEGER, 0), media_left_margin=(ipp.INTEGER, 0),
                 media_right_margin=(ipp.INTEGER, 0), media_top_margin=(ipp.INTEGER, 0))
    if source:
        m += ipp.coll(media_source=(ipp.KEYWORD, "auto"), media_type=(ipp.KEYWORD, "stationery"))
    return m


def _now_ipp() -> bytes:
    t = dt.datetime.now(dt.timezone.utc)
    return bytes([t.year >> 8, t.year & 0xFF, t.month, t.day, t.hour, t.minute, t.second, 0, ord("+"), 0, 0])


def _icon() -> bytes:
    """128×128-Symbol: stilisiertes Etikett (für printer-icons)."""
    from PIL import Image, ImageDraw

    im = Image.new("RGB", (128, 128), "white")
    d = ImageDraw.Draw(im)
    d.rectangle((34, 6, 94, 122), outline="black", width=4)
    d.rectangle((42, 16, 86, 26), fill="#d40511")
    for i, x in enumerate(range(44, 86, 3)):
        d.rectangle((x, 80, x + (1 if i % 3 else 2), 110), fill="black")
    for y in (36, 46, 56):
        d.line((42, y, 80, y), fill="black", width=3)
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


class Job:
    def __init__(self, jid: int, name: str, user: str, fmt: str, copies: int):
        self.id, self.name, self.user, self.format, self.copies = jid, name, user, fmt, copies
        self.state, self.reasons, self.message = PENDING, ["none"], ""
        self.created, self.completed = int(time.time()), 0
        self.data: bytes | None = None
        self.dir: Path | None = None


class Printer:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        s = cfg["server"]
        self.name = s["name"]
        self.uuid = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"label-bridge.{socket.gethostname()}.{self.name}"))
        self.start = time.time()
        self.start_dt = _now_ipp()
        self.jobs: dict[int, Job] = {}
        self.next_id = 1
        self.lock = threading.Lock()
        self.queue: queue.Queue[Job] = queue.Queue()
        threading.Thread(target=self._worker, daemon=True).start()

    # ------------------------------------------------------------ Attribute
    def attributes(self, base_uri: str, admin_uri: str) -> list[Attr]:
        s = self.cfg["server"]
        busy = any(j.state == PROCESSING for j in self.jobs.values())
        K, I, E, B, T, N, U, M, R = ipp.KEYWORD, ipp.INTEGER, ipp.ENUM, ipp.BOOLEAN, ipp.TEXT, ipp.NAME, ipp.URI, ipp.MIME, ipp.RESOLUTION
        A = lambda tag, name, *v: Attr(tag, name, list(v))  # noqa: E731
        return [
            A(ipp.CHARSET, "charset-configured", "utf-8"), A(ipp.CHARSET, "charset-supported", "utf-8"),
            A(B, "color-supported", False),
            A(ipp.KEYWORD, "compression-supported", "none"),
            A(I, "copies-default", 1), A(ipp.RANGE, "copies-supported", (1, 99)),
            A(M, "document-format-default", "application/octet-stream"),
            A(M, "document-format-supported", *FORMATS),
            A(ipp.LANG, "generated-natural-language-supported", "en"),
            A(K, "identify-actions-default", "display"), A(K, "identify-actions-supported", "display"),
            A(K, "ipp-features-supported", "ipp-everywhere"),
            A(K, "ipp-versions-supported", "1.1", "2.0"),
            A(ipp.RANGE, "job-impressions-supported", (1, 1)),
            A(K, "job-creation-attributes-supported", "copies", "media", "media-col", "orientation-requested",
              "print-color-mode", "print-quality", "print-scaling", "printer-resolution", "sides"),
            A(B, "job-ids-supported", True),
            A(I, "media-bottom-margin-supported", 0),
            A(ipp.BEGIN_COLL, "media-col-database", _media_col()),
            A(ipp.BEGIN_COLL, "media-col-default", _media_col()),
            A(ipp.BEGIN_COLL, "media-col-ready", _media_col()),
            A(K, "media-col-supported", "media-bottom-margin", "media-left-margin", "media-right-margin",
              "media-size", "media-source", "media-top-margin", "media-type"),
            A(K, "media-default", "iso_a4_210x297mm"),
            A(I, "media-left-margin-supported", 0),
            A(K, "media-ready", "iso_a4_210x297mm"),
            A(I, "media-right-margin-supported", 0),
            A(ipp.BEGIN_COLL, "media-size-supported", ipp.coll(x_dimension=(I, A4[0]), y_dimension=(I, A4[1]))),
            A(K, "media-source-supported", "auto"),
            A(K, "media-supported", "iso_a4_210x297mm"),
            A(I, "media-top-margin-supported", 0),
            A(K, "media-type-supported", "stationery"),
            A(B, "multiple-document-jobs-supported", False),
            A(I, "multiple-operation-time-out", 60),
            A(K, "multiple-operation-time-out-action", "abort-job"),
            A(ipp.LANG, "natural-language-configured", "en"),
            A(E, "operations-supported", *OPS),
            A(E, "orientation-requested-default", 3), A(E, "orientation-requested-supported", 3, 4, 5, 6),
            A(K, "output-bin-default", "face-up"), A(K, "output-bin-supported", "face-up"),
            A(K, "overrides-supported", "document-number", "pages"),
            A(B, "page-ranges-supported", True),
            A(I, "pages-per-minute", 10),
            A(E, "finishings-default", 3), A(E, "finishings-supported", 3),
            A(B, "preferred-attributes-supported", False),
            A(K, "pdl-override-supported", "attempted"),
            A(K, "print-color-mode-default", "monochrome"), A(K, "print-color-mode-supported", "monochrome"),
            A(K, "print-content-optimize-default", "auto"), A(K, "print-content-optimize-supported", "auto"),
            A(E, "print-quality-default", 4), A(E, "print-quality-supported", 4),
            A(K, "print-rendering-intent-default", "auto"), A(K, "print-rendering-intent-supported", "auto"),
            A(K, "print-scaling-default", "none"), A(K, "print-scaling-supported", "none", "fit", "fill", "auto"),
            A(T, "printer-device-id", "MFG:label-bridge;MDL:DHL-Etikett;CMD:PDF,PWGRaster,URF;CLS:PRINTER;"),
            A(I, "printer-config-change-time", 1),
            A(ipp.DATETIME, "printer-config-change-date-time", self.start_dt),
            Attr(ipp.UNKNOWN, "printer-geo-location", [None]),
            A(U, "printer-icons", admin_uri + "icon.png"),
            A(ipp.DATETIME, "printer-state-change-date-time", self.start_dt),
            A(ipp.OCTET, "printer-supply", b"index=1;class=supplyThatIsConsumed;type=other;unit=percent;"
                                          b"maxcapacity=100;level=100;colorantname=black;"),
            A(T, "printer-supply-description", "Etiketten"),
            A(ipp.DATETIME, "printer-current-time", _now_ipp()),
            A(K, "printer-get-attributes-supported", "document-format"),
            A(T, "printer-info", s.get("info", "A4-Versandetikett → Labeldrucker")),
            A(B, "printer-is-accepting-jobs", True),
            A(T, "printer-location", s.get("location", "")),
            A(T, "printer-make-and-model", "label-bridge DHL-Etikett"),
            A(U, "printer-more-info", admin_uri),
            A(N, "printer-name", self.name),
            A(T, "printer-organization", ""), A(T, "printer-organizational-unit", ""),
            A(R, "printer-resolution-default", (300, 300, 3)), A(R, "printer-resolution-supported", (300, 300, 3)),
            A(E, "printer-state", 4 if busy else 3),
            A(I, "printer-state-change-time", int(time.time() - self.start) + 1),
            A(T, "printer-state-message", "druckt" if busy else "bereit"),
            A(K, "printer-state-reasons", "none"),
            A(U, "printer-supply-info-uri", admin_uri),
            A(I, "printer-up-time", int(time.time() - self.start) + 1),
            A(U, "printer-uri-supported", base_uri),
            A(U, "printer-uuid", f"urn:uuid:{self.uuid}"),
            A(I, "queued-job-count", sum(j.state in (PENDING, PROCESSING) for j in self.jobs.values())),
            A(R, "pwg-raster-document-resolution-supported", (300, 300, 3)),
            A(K, "pwg-raster-document-sheet-back", "normal"),
            A(K, "pwg-raster-document-type-supported", "sgray_8"),
            A(K, "sides-default", "one-sided"), A(K, "sides-supported", "one-sided"),
            A(K, "uri-authentication-supported", "none"), A(K, "uri-security-supported", "none"),
            A(K, "urf-supported", "V1.4", "CP1", "W8", "RS300", "IS1", "MT1", "PQ4"),
            A(K, "which-jobs-supported", "completed", "not-completed", "all"),
        ]

    def job_attributes(self, j: Job, base_uri: str) -> list[Attr]:
        A = lambda tag, name, *v: Attr(tag, name, list(v))  # noqa: E731
        return [
            A(ipp.INTEGER, "job-id", j.id),
            A(ipp.URI, "job-uri", f"{base_uri}/{j.id}"),
            A(ipp.URI, "job-printer-uri", base_uri),
            A(ipp.NAME, "job-name", j.name),
            A(ipp.NAME, "job-originating-user-name", j.user),
            A(ipp.ENUM, "job-state", j.state),
            A(ipp.KEYWORD, "job-state-reasons", *j.reasons),
            A(ipp.TEXT, "job-state-message", j.message or "-"),
            A(ipp.INTEGER, "job-impressions-completed", 1 if j.state == COMPLETED else 0),
            A(ipp.INTEGER, "job-printer-up-time", int(time.time() - self.start) + 1),
            A(ipp.INTEGER, "time-at-creation", j.created - int(self.start) + 1),
            A(ipp.INTEGER, "time-at-processing", j.created - int(self.start) + 1),
            A(ipp.INTEGER, "time-at-completed", j.completed - int(self.start) + 1) if j.completed
            else Attr(ipp.NO_VALUE, "time-at-completed", [None]),
            A(ipp.INTEGER, "copies", j.copies),
        ]

    # ------------------------------------------------------------ Jobs
    def new_job(self, req: ipp.Message) -> Job:
        jattrs = req.group(ipp.JOB)
        copies = jattrs["copies"].values[0] if "copies" in jattrs else 1
        with self.lock:
            j = Job(self.next_id, req.op("job-name", "Etikett"), req.op("requesting-user-name", "anonymous"),
                    req.op("document-format", "application/octet-stream"), max(1, min(int(copies), 99)))
            self.next_id += 1
            self.jobs[j.id] = j
            # nur die letzten 200 Jobs im Speicher halten
            for old in sorted(self.jobs)[:-200]:
                self.jobs.pop(old)
        return j

    def submit(self, j: Job, data: bytes) -> None:
        j.data = data
        self.queue.put(j)

    def _worker(self) -> None:
        while True:
            j = self.queue.get()
            if j.state != PENDING:
                continue
            j.state, j.reasons = PROCESSING, ["job-printing"]
            stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
            j.dir = Path(self.cfg["archive"]["dir"]) / f"{stamp}-job{j.id}"
            j.dir.mkdir(parents=True, exist_ok=True)
            try:
                if self.cfg["archive"].get("keep_input"):
                    ext = ".pdf" if j.data[:5] == b"%PDF-" else ".bin"
                    (j.dir / f"input{ext}").write_bytes(j.data)
                msgs = []
                result = process(j.data, self.cfg, j.dir, log=lambda m: (log.info("Job %d: %s", j.id, m), msgs.append(m)),
                                 copies=j.copies)
                (j.dir / "log.txt").write_text("\n".join(msgs + [result]))
                j.state, j.reasons, j.message = COMPLETED, ["job-completed-successfully"], result
            except Exception as e:  # noqa: BLE001
                log.exception("Job %d fehlgeschlagen", j.id)
                (j.dir / "error.txt").write_text(str(e))
                j.state, j.reasons, j.message = ABORTED, ["aborted-by-system"], str(e)
            j.completed = int(time.time())
            j.data = None
            if j.id % 20 == 1:
                n = prune_archive(self.cfg)
                if n:
                    log.info("%d alte Job-Ordner gelöscht", n)


# ---------------------------------------------------------------- HTTP/IPP
def _filter(attrs: list[Attr], requested: list[str] | None) -> list[Attr]:
    if not requested or {"all", "printer-description", "job-template", "job-description"} & set(requested):
        return attrs
    want = set(requested)
    return [a for a in attrs if a.name in want]


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    printer: Printer
    server_version = "label-bridge/1.0"

    def log_message(self, fmt, *args):  # über logging statt stderr-Rohausgabe
        log.debug("%s %s", self.address_string(), fmt % args)

    def _body(self) -> bytes:
        if "chunked" in self.headers.get("Transfer-Encoding", "").lower():
            out = io.BytesIO()
            while True:
                size = int(self.rfile.readline().split(b";")[0].strip() or b"0", 16)
                if size == 0:
                    while self.rfile.readline() not in (b"\r\n", b"\n", b""):
                        pass
                    return out.getvalue()
                out.write(self.rfile.read(size))
                self.rfile.readline()
        return self.rfile.read(int(self.headers.get("Content-Length", 0)))

    def _uris(self) -> tuple[str, str]:
        host = self.headers.get("Host") or f"{socket.gethostname()}:{self.server.server_address[1]}"
        return f"ipp://{host}/ipp/print", f"http://{host}/"

    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    # -------------------------------------------------- IPP
    def do_POST(self):
        body = self._body()
        if self.headers.get("Content-Type", "").split(";")[0] != "application/ipp":
            return self._send(400, b"", "text/plain")
        try:
            req = ipp.decode(body)
        except Exception:  # noqa: BLE001
            return self._send(400, b"", "text/plain")
        resp = self.handle_ipp(req)
        self._send(200, ipp.encode(resp), "application/ipp")

    def handle_ipp(self, req: ipp.Message) -> ipp.Message:
        p = self.printer
        base, admin = self._uris()
        ver = req.version if req.version[0] in (1, 2) else (2, 0)
        ops = [Attr(ipp.CHARSET, "attributes-charset", ["utf-8"]),
               Attr(ipp.LANG, "attributes-natural-language", ["en"])]
        resp = ipp.Message(ver, ipp.OK, req.request_id, [(ipp.OPERATION, ops)])

        def fail(status: int, msg: str) -> ipp.Message:
            resp.code = status
            ops.append(Attr(ipp.TEXT, "status-message", [msg]))
            return resp

        if req.version[0] not in (1, 2):
            return fail(0x0503, "IPP-Version nicht unterstützt")
        if req.request_id <= 0:
            return fail(ipp.BAD_REQUEST, "request-id muss > 0 sein")
        first = req.groups[0][1] if req.groups and req.groups[0][0] == ipp.OPERATION else []
        if len(first) < 2 or first[0].name != "attributes-charset" or first[1].name != "attributes-natural-language":
            return fail(ipp.BAD_REQUEST, "attributes-charset/-natural-language fehlen")
        if req.op("printer-uri") is None and req.op("job-uri") is None:
            return fail(ipp.BAD_REQUEST, "printer-uri fehlt")

        op = req.code
        requested = req.group(ipp.OPERATION).get("requested-attributes")
        requested = requested.values if requested else None

        if op == ipp.GET_PRINTER_ATTRIBUTES:
            resp.groups.append((ipp.PRINTER, _filter(p.attributes(base, admin), requested)))
            return resp
        if op == ipp.IDENTIFY_PRINTER:
            log.info("Identify-Printer angefordert")
            return resp
        if op in (ipp.PRINT_JOB, ipp.VALIDATE_JOB, ipp.CREATE_JOB):
            fmt = req.op("document-format", "application/octet-stream")
            if fmt not in FORMATS:
                resp.groups.append((ipp.UNSUPPORTED, [Attr(ipp.MIME, "document-format", [fmt])]))
                return fail(ipp.FORMAT_UNSUPPORTED, f"Format {fmt} nicht unterstützt")
            if op == ipp.VALIDATE_JOB:
                return resp
            if op == ipp.PRINT_JOB and not req.data:
                return fail(ipp.BAD_REQUEST, "Kein Dokument")
            j = p.new_job(req)
            if op == ipp.PRINT_JOB:
                p.submit(j, req.data)
            resp.groups.append((ipp.JOB, _filter(p.job_attributes(j, base),
                                                 ["job-id", "job-uri", "job-state", "job-state-reasons", "job-state-message"])))
            return resp

        # Job-bezogene Operationen
        jid = req.op("job-id")
        if jid is None and req.op("job-uri"):
            try:
                jid = int(str(req.op("job-uri")).rstrip("/").rsplit("/", 1)[1])
            except ValueError:
                jid = None
        if op == ipp.GET_JOBS:
            which = req.op("which-jobs", "not-completed")
            done = {CANCELED, ABORTED, COMPLETED}
            sel = [j for j in p.jobs.values()
                   if which == "all" or (which == "completed") == (j.state in done)]
            limit = req.op("limit") or len(sel)
            for j in sorted(sel, key=lambda j: -j.id)[:limit]:
                resp.groups.append((ipp.JOB, _filter(p.job_attributes(j, base), requested or ["job-id", "job-uri"])))
            return resp
        if op == ipp.CANCEL_MY_JOBS:
            for j in p.jobs.values():
                if j.state in (PENDING, HELD):
                    j.state, j.reasons = CANCELED, ["job-canceled-by-user"]
            return resp
        j = p.jobs.get(jid) if jid is not None else None
        if op in (ipp.GET_JOB_ATTRIBUTES, ipp.CANCEL_JOB, ipp.SEND_DOCUMENT, ipp.CLOSE_JOB) and j is None:
            return fail(ipp.NOT_FOUND, "Job nicht gefunden")
        if op == ipp.GET_JOB_ATTRIBUTES:
            resp.groups.append((ipp.JOB, _filter(p.job_attributes(j, base), requested)))
            return resp
        if op == ipp.CANCEL_JOB:
            if j.state not in (PENDING, HELD, PROCESSING):
                return fail(ipp.NOT_POSSIBLE, "Job kann nicht mehr abgebrochen werden")
            j.state, j.reasons = CANCELED, ["job-canceled-by-user"]
            return resp
        if op == ipp.SEND_DOCUMENT:
            if j.data is not None or j.state != PENDING:
                return fail(ipp.NOT_POSSIBLE, "Job hat bereits ein Dokument")
            if req.op("last-document") is None:
                return fail(ipp.BAD_REQUEST, "last-document fehlt")
            if not req.data:
                return fail(ipp.BAD_REQUEST, "Kein Dokument")
            p.submit(j, req.data)
            resp.groups.append((ipp.JOB, _filter(p.job_attributes(j, base),
                                                 ["job-id", "job-uri", "job-state", "job-state-reasons"])))
            return resp
        if op == ipp.CLOSE_JOB:
            return resp
        return fail(ipp.OP_UNSUPPORTED, "Operation nicht unterstützt")

    # -------------------------------------------------- Weboberfläche
    def do_GET(self):
        p = self.printer
        path = self.path.split("?")[0]
        if path == "/icon.png":
            return self._send(200, _icon(), "image/png")
        if path.startswith("/jobs/"):
            parts = path.split("/")
            j = p.jobs.get(int(parts[2])) if len(parts) == 4 and parts[2].isdigit() else None
            f = j.dir / parts[3] if j and j.dir and parts[3] in ("label.png", "label.pdf", "label.zpl", "input.pdf") else None
            if f and f.exists():
                ctype = {"png": "image/png", "pdf": "application/pdf"}.get(f.suffix[1:], "text/plain")
                return self._send(200, f.read_bytes(), ctype)
            return self._send(404, b"nicht gefunden", "text/plain")
        if path not in ("/", "/index.html"):
            return self._send(404, b"nicht gefunden", "text/plain")
        names = {PENDING: "wartet", PROCESSING: "druckt", COMPLETED: "fertig", ABORTED: "Fehler", CANCELED: "abgebrochen"}
        rows = []
        for j in sorted(p.jobs.values(), key=lambda j: -j.id):
            img = (f'<a href="/jobs/{j.id}/label.png"><img src="/jobs/{j.id}/label.png" alt=""></a>'
                   if j.dir and (j.dir / "label.png").exists() else "")
            rows.append(f"<tr><td>{j.id}</td><td>{time.strftime('%d.%m. %H:%M', time.localtime(j.created))}</td>"
                        f"<td>{html.escape(j.name)}</td><td class='s{j.state}'>{names.get(j.state, j.state)}</td>"
                        f"<td>{html.escape(j.message)}</td><td>{img}</td></tr>")
        base, _ = self._uris()
        page = f"""<!doctype html><html lang="de"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="refresh" content="10">
<title>{html.escape(p.name)}</title>
<style>body{{font:15px system-ui,sans-serif;margin:16px;max-width:1000px;color:#222;background:#fff}}
table{{border-collapse:collapse;width:100%}}td,th{{border-bottom:1px solid #ddd;padding:6px;text-align:left;vertical-align:top}}
img{{height:120px;border:1px solid #ccc}}.s9{{color:#070}}.s8{{color:#b00}}code{{background:#f3f3f3;padding:2px 4px}}</style>
<h1>{html.escape(p.name)}</h1><p>Drucker-URI: <code>{html.escape(base)}</code> · Ausgabe: <code>{html.escape(p.cfg['output'].get('backend', 'file'))}</code></p>
<table><tr><th>#</th><th>Zeit</th><th>Dokument</th><th>Status</th><th>Meldung</th><th>Vorschau</th></tr>
{''.join(rows) or '<tr><td colspan=6>Noch keine Druckjobs.</td></tr>'}</table></html>"""
        self._send(200, page.encode(), "text/html; charset=utf-8")


# ---------------------------------------------------------------- mDNS
VIRTUAL_IFACES = ("lo", "docker", "veth", "br-", "virbr", "vnet", "shim-", "cni", "flannel",
                  "tailscale", "zt", "wg", "tun", "tap", "vhost")


def lan_addresses(fixed: str = "") -> list[str]:
    """IPv4-Adressen der echten LAN-Schnittstellen (ohne Docker-/VM-Bridges und VPNs).

    Mit server.advertise_ip (LB_SERVER_ADVERTISE_IP) lässt sich die Adresse fest vorgeben,
    z. B. wenn der Host mehrere Netze hat.
    """
    if fixed:
        return [a.strip() for a in str(fixed).split(",") if a.strip()]
    import ifaddr

    out = []
    for ad in ifaddr.get_adapters():
        name = ad.nice_name or ad.name
        if name.startswith(VIRTUAL_IFACES):
            continue
        for ip in ad.ips:
            if isinstance(ip.ip, str) and not ip.ip.startswith(("127.", "169.254.")):
                out.append(ip.ip)
    return out


def advertise(printer: Printer, port: int):
    try:
        from zeroconf import IPVersion, ServiceInfo, Zeroconf
    except ImportError:
        log.warning("python-zeroconf fehlt – Drucker wird nicht per mDNS angekündigt")
        return None
    ips = lan_addresses(printer.cfg["server"].get("advertise_ip", ""))
    if not ips:
        log.warning("keine LAN-Adresse gefunden – mDNS-Ankündigung übersprungen")
        return None
    zc = Zeroconf(interfaces=ips, ip_version=IPVersion.V4Only)
    host = f"label-bridge-{socket.gethostname().split('.')[0]}.local."
    addrs = [socket.inet_aton(ip) for ip in ips]
    log.info("mDNS über %s", ", ".join(ips))
    txt = {
        "txtvers": "1", "qtotal": "1", "rp": "ipp/print", "ty": "label-bridge DHL-Etikett",
        "product": "(label-bridge)", "note": printer.cfg["server"].get("location", ""),
        "adminurl": f"http://{host[:-1]}:{port}/", "pdl": ",".join(FORMATS[:4]),
        "UUID": printer.uuid, "URF": "V1.4,CP1,W8,RS300,IS1,MT1,PQ4", "Color": "F", "Duplex": "F",
        "Copies": "T", "kind": "document", "PaperMax": "legal-A4", "priority": "0",
    }
    infos = []
    for sub in ("", "_print._sub.", "_universal._sub."):
        info = ServiceInfo(f"{sub}_ipp._tcp.local.", f"{printer.name}._ipp._tcp.local.", port=port,
                           properties=txt, server=host, addresses=addrs)
        infos.append(info)
    zc.register_service(infos[0], allow_name_change=True)
    for info in infos[1:]:
        try:
            zc.register_service(info, allow_name_change=True)
        except Exception as e:  # noqa: BLE001 – Subtypen sind optional
            log.debug("Subtyp nicht registriert: %s", e)
    log.info("per mDNS angekündigt als „%s“ (_ipp._tcp, Port %d)", printer.name, port)
    return zc


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="labelbridge.server")
    ap.add_argument("--config", default=os.environ.get("LB_CONFIG", "/etc/label-bridge/config.toml"))
    ap.add_argument("-v", "--verbose", action="store_true")
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if a.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")
    cfg = load_config(a.config)
    out = cfg["output"]
    log.info("Konfiguration: %s; Etikett %g×%g mm @ %d dpi; Ausgabe %s%s; Archiv %s",
             a.config if os.path.exists(a.config) else "(keine Datei, nur Umgebungsvariablen)",
             cfg["label"]["width_mm"], cfg["label"]["height_mm"], cfg["label"]["dpi"], out.get("backend"),
             f" → {out['host']}:{out.get('port', 9100)}" if out.get("host") else
             f" → {out['queue']}" if out.get("queue") else "", cfg["archive"]["dir"])

    def _stop(*_):  # docker stop → sauber beenden und mDNS abmelden
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, _stop)
    port = int(cfg["server"]["port"])
    printer = Printer(cfg)
    Handler.printer = printer
    httpd = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    zc = advertise(printer, port) if cfg["server"].get("mdns", True) else None
    log.info("IPP-Drucker „%s“ lauscht auf Port %d (ipp://<host>:%d/ipp/print)", printer.name, port, port)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if zc:
            zc.unregister_all_services()
            zc.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
