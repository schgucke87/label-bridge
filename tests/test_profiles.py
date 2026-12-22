"""Mehrere virtuelle Drucker (Profile), Seiten-Editor und Erkennungsmethoden."""
import json
import time

import pytest
from PIL import Image

from labelbridge import core, ipp, profiles, rasterin
from labelbridge.ipp import Attr
from tests.fixtures import CARRIER_CODES, CODES, a4_pdf, carrier_pdf
from tests.test_web_mqtt import _browser_form, _http, _wait_jobs
from tests import test_web_mqtt

srv = test_web_mqtt.srv  # pytest-Fixture wiederverwenden

PDF, CARRIER = a4_pdf(), carrier_pdf()


def _codes(img) -> set[str]:
    zxingcpp = pytest.importorskip("zxingcpp")
    return {r.text for r in zxingcpp.read_barcodes(img.convert("L"))}


# ------------------------------------------------------------------ Erkennung
def test_region_method(tmp_path):
    cfg = core.load_config(None, environ={})
    cfg["output"]["backend"] = "file"
    cfg["detect"].update(method="region", region_x_mm=8, region_y_mm=8, region_w_mm=106, region_h_mm=156)
    cfg["label"].update(width_mm=100, height_mm=150, rotate="auto-cw")
    msgs = []
    core.process(CARRIER, cfg, tmp_path, log=msgs.append)
    assert "Bereich 8/8 mm" in msgs[1]
    assert _codes(Image.open(tmp_path / "label.png")) >= set(CARRIER_CODES)


def test_auto_finds_label_block_without_cut_line(tmp_path):
    cfg = core.load_config(None, environ={})
    cfg["output"]["backend"] = "file"
    msgs = []
    core.process(CARRIER, cfg, tmp_path, log=msgs.append)
    assert "Etikett-Block" in msgs[1] and "101×151 mm" in msgs[1]
    assert _codes(Image.open(tmp_path / "label.png")) >= set(CARRIER_CODES)


def test_whole_page_method(tmp_path):
    import pymupdf
    doc = pymupdf.open()
    page = doc.new_page(width=100 / 25.4 * 72, height=150 / 25.4 * 72)  # fertiges 10×15-Etikett
    page.draw_rect(pymupdf.Rect(10, 10, 270, 400), color=(0, 0, 0), width=2)
    cfg = core.load_config(None, environ={})
    cfg["output"]["backend"] = "file"
    cfg["detect"]["method"] = "page"
    msgs = []
    core.process(doc.tobytes(), cfg, tmp_path, log=msgs.append)
    assert "ganze Seite" in msgs[1]


# ------------------------------------------------------------------ Profilspeicher
def test_store_migrates_v1_and_creates_profiles(tmp_path):
    f = tmp_path / "settings.json"
    f.write_text(json.dumps({"label": {"offset_x_mm": 1.5}, "server": {"name": "Mein DHL", "location": "Büro"},
                             "mqtt": {"host": "1.2.3.4"}}))
    base = core.load_config(None, environ={})
    st = profiles.Store(base, f)
    assert st.ids() == ["dhl"]
    assert st.cfg("dhl")["label"]["offset_x_mm"] == 1.5 and st.name("dhl") == "Mein DHL"
    assert st.global_cfg()["mqtt"]["host"] == "1.2.3.4" and st.global_cfg()["server"]["location"] == "Büro"

    st.set_profile("dhl", {**st.get("dhl")["overrides"], "output": {"host": "10.0.0.7"}})
    pid = st.create("Hermes Etikett", "region")
    assert pid == "hermes-etikett"
    c = st.cfg(pid)
    assert c["detect"]["method"] == "region" and c["output"]["host"] == "10.0.0.7"  # Drucker übernommen
    assert c["label"]["offset_x_mm"] == 0.0  # DHL-Versatz nicht übernommen
    assert st.create("Hermes Etikett", "page") == "hermes-etikett-2"
    assert st.name("hermes-etikett-2") == "Hermes Etikett 2"
    assert not st.delete("dhl") and st.delete("hermes-etikett-2")

    saved = json.loads(f.read_text())
    assert saved["version"] == 2 and [p["id"] for p in saved["profiles"]] == ["dhl", "hermes-etikett"]
    again = profiles.Store(base, f)
    assert again.ids() == ["dhl", "hermes-etikett"] and again.cfg(pid)["detect"]["method"] == "region"


# ------------------------------------------------------------------ Weboberfläche + IPP
def _ipp(port, path, op, *attrs, data=b""):
    import http.client
    ops = [Attr(ipp.CHARSET, "attributes-charset", ["utf-8"]),
           Attr(ipp.LANG, "attributes-natural-language", ["en"]),
           Attr(ipp.URI, "printer-uri", [f"ipp://localhost{path}"]), *attrs]
    body = ipp.encode(ipp.Message((2, 0), op, 1, [(ipp.OPERATION, ops)], data))
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
    c.request("POST", path, body, {"Content-Type": "application/ipp"})
    r = c.getresponse()
    return r.status, (ipp.decode(r.read()) if r.status == 200 else None)


def test_profile_flow_editor_and_ipp(srv):
    port, printer, fake, tmp = srv
    # Neues Profil anlegen → Seiten-Editor
    st, hdr, _ = _http(port, "POST", "/profiles/new", {"name": "Paketdienst X", "template": "region"})
    assert hdr["Location"] == "/profiles/paketdienst-x/editor?m=created"
    assert "Paketdienst X" in _http(port, "GET", "/profiles")[2].decode()
    assert "Noch keine Vorlage" in _http(port, "GET", "/profiles/paketdienst-x/editor")[2].decode()

    # Vorlage hochladen (wie fetch im Browser) – Müll wird abgelehnt
    assert _http(port, "POST", "/profiles/paketdienst-x/sample", None, {"Content-Type": "application/pdf"})[0] == 400
    import http.client
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
    c.request("POST", "/profiles/paketdienst-x/sample", CARRIER, {"Content-Type": "application/pdf"})
    assert c.getresponse().status == 200
    page = _http(port, "GET", "/profiles/paketdienst-x/editor")[2].decode()
    assert 'id="sheet"' in page and 'data-w="210' in page
    st, hdr, png = _http(port, "GET", "/profiles/paketdienst-x/page.png")
    assert st == 200 and png[:4] == b"\x89PNG"

    # Automatisch erkennen → Vorschlag ≈ Etikett
    body = _http(port, "POST", "/profiles/paketdienst-x/editor",
                 {**_browser_form(printer.pcfg("paketdienst-x")), "action": "auto"})[2].decode()
    import re
    w = float(re.search(r'id="region_w_mm" value="([0-9.]+)"', body)[1])
    assert 99 < w < 103 and "noch nicht gespeichert" in body

    # Bereich speichern
    form = {"detect.region_x_mm": "8", "detect.region_y_mm": "8", "detect.region_w_mm": "106",
            "detect.region_h_mm": "156", "detect.region_trim": "1", "detect.region_pages": "first",
            "label.rotate": "auto-cw", "action": "save"}
    st, hdr, _ = _http(port, "POST", "/profiles/paketdienst-x/editor", form)
    assert hdr["Location"] == "/profiles/paketdienst-x/editor?m=saved"
    det = printer.pcfg("paketdienst-x")["detect"]
    assert det["method"] == "region" and det["region_w_mm"] == 106.0

    # Format 100×150 und eigener Name
    form = {**_browser_form(printer.pcfg("paketdienst-x")), "label.width_mm": "100", "label.height_mm": "150",
            "action": "save"}
    assert _http(port, "POST", "/profiles/paketdienst-x", form)[1]["Location"] == "/profiles/paketdienst-x?m=saved"
    # Name doppelt → Fehler
    dup = {**_browser_form(printer.pcfg("paketdienst-x")), "server.name": "DHL Etikett", "action": "save"}
    assert "schon von einem anderen Profil" in _http(port, "POST", "/profiles/paketdienst-x", dup)[2].decode()

    # IPP: zwei Drucker mit eigenem Namen
    _, a = _ipp(port, "/ipp/print/paketdienst-x", ipp.GET_PRINTER_ATTRIBUTES)
    g = a.group(ipp.PRINTER)
    assert g["printer-name"].values == ["Paketdienst X"]
    assert g["printer-uri-supported"].values[0].endswith("/ipp/print/paketdienst-x")
    _, a = _ipp(port, "/ipp/print", ipp.GET_PRINTER_ATTRIBUTES)
    assert a.group(ipp.PRINTER)["printer-name"].values == ["DHL Etikett"]
    assert _ipp(port, "/ipp/print/gibtsnicht", ipp.GET_PRINTER_ATTRIBUTES)[0] == 404

    # Druck an beide Drucker → jeweils richtiger Zuschnitt
    mime = Attr(ipp.MIME, "document-format", ["application/pdf"])
    assert _ipp(port, "/ipp/print/paketdienst-x", ipp.PRINT_JOB, mime, data=CARRIER)[1].code == ipp.OK
    assert _ipp(port, "/ipp/print", ipp.PRINT_JOB, mime, data=PDF)[1].code == ipp.OK
    jobs = sorted(_wait_jobs(printer, 2), key=lambda j: j.id)
    assert [j.profile for j in jobs] == ["paketdienst-x", "dhl"] and all(j.state == 9 for j in jobs)
    x = Image.open(jobs[0].dir / "label.png")
    assert abs(x.width / 203 * 25.4 - 100) < 0.5 and abs(x.height / 203 * 25.4 - 150) < 0.5
    assert _codes(x) >= set(CARRIER_CODES)
    assert _codes(Image.open(jobs[1].dir / "label.png")) >= set(CODES)
    assert len(fake.received) == 2

    # Get-Jobs nur je Profil
    _, r = _ipp(port, "/ipp/print/paketdienst-x", ipp.GET_JOBS, Attr(ipp.KEYWORD, "which-jobs", ["all"]))
    assert [g[1][0].values[0] for g in r.groups if g[0] == ipp.JOB] == [jobs[0].id]

    # Deaktivieren → nimmt keine Jobs mehr an
    form = {**_browser_form(printer.pcfg("paketdienst-x")), "action": "save"}
    form.pop("profile.enabled")
    _http(port, "POST", "/profiles/paketdienst-x", form)
    assert _ipp(port, "/ipp/print/paketdienst-x", ipp.PRINT_JOB, mime, data=CARRIER)[1].code == 0x0506

    # Kopieren, Löschen; DHL lässt sich nicht löschen
    st, hdr, _ = _http(port, "POST", "/profiles/paketdienst-x/duplicate", {})
    assert hdr["Location"] == "/profiles/paketdienst-x-2?m=created"
    assert _http(port, "POST", "/profiles/dhl/delete", {})[1]["Location"] == "/profiles?m=nodelete"
    assert _http(port, "POST", "/profiles/paketdienst-x-2/delete", {})[1]["Location"] == "/profiles?m=deleted"
    assert printer.store.ids() == ["dhl", "paketdienst-x"]
    assert (tmp / "samples" / "paketdienst-x.bin").exists()


def test_status_lists_profiles(srv):
    port, printer, _fake, _tmp = srv
    printer.store.create("Zweiter", "page")
    st = json.loads(_http(port, "GET", "/api/status")[2])
    assert [p["name"] for p in st["profiles"]] == ["DHL Etikett", "Zweiter"]
    assert len(st["printers"]) == 1  # gleicher Labeldrucker → einmal


def test_raster_page_for_editor(tmp_path):
    from tests.rasterenc import to_pwg
    img = rasterin.load(CARRIER, 150)[0].image
    pages = rasterin.load(to_pwg(img, 150), 72)
    assert pages[0].dpi == 150  # Editor rechnet mm aus Raster-DPI


def test_timing_label_block():
    img = rasterin.load(CARRIER, 203)[0]
    from labelbridge import detect
    t = time.time()
    assert detect.label_block(img.image, img.dpi) is not None
    assert time.time() - t < 2.0
