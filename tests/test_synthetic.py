"""Tests mit synthetischem Etikett – laufen ohne echte Daten, auch in der CI."""
import http.client
import threading
import time

import pytest
from PIL import Image

from labelbridge import core, ipp, rasterin
from labelbridge.ipp import Attr
from tests.fixtures import CODES, a4_pdf
from tests.rasterenc import to_pwg, zpl_to_image

PDF = a4_pdf()


def _cfg(tmp_path):
    cfg = core.load_config(None, environ={})
    cfg["archive"]["dir"] = str(tmp_path)
    return cfg


def _decode(img: Image.Image) -> set[str]:
    zxingcpp = pytest.importorskip("zxingcpp")
    return {r.text for r in zxingcpp.read_barcodes(img.convert("L"))}


@pytest.mark.parametrize("dpi", [203, 300])
def test_pdf_to_zpl(tmp_path, dpi):
    cfg = _cfg(tmp_path)
    cfg["label"]["dpi"] = dpi
    core.process(PDF, cfg, tmp_path)
    label = zpl_to_image((tmp_path / "label.zpl").read_bytes())
    assert abs(label.width / dpi * 25.4 - 103) < 0.5
    assert abs(label.height / dpi * 25.4 - 199) < 0.5
    assert _decode(label) >= set(CODES)


def test_pwg_raster(tmp_path):
    page = rasterin.load(PDF, 300)[0].image
    core.process(to_pwg(page, 300), _cfg(tmp_path), tmp_path)
    assert _decode(Image.open(tmp_path / "label.png")) >= set(CODES)


def test_no_label_fails(tmp_path):
    import pymupdf
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "Nur Text, kein Etikett")
    with pytest.raises(RuntimeError, match="kein Etikett"):
        core.process(doc.tobytes(), _cfg(tmp_path), tmp_path)


def test_env_overrides():
    cfg = core.load_config(None, environ={"LB_OUTPUT_HOST": "10.0.0.9", "LB_LABEL_DPI": "300",
                                          "LB_LABEL_WIDTH_MM": "100,5", "LB_SERVER_MDNS": "false",
                                          "LB_SERVER_NAME": "", "LB_OUTPUT_OPTIONS": "a=1 b=2"})
    assert cfg["output"]["host"] == "10.0.0.9" and cfg["label"]["dpi"] == 300
    assert cfg["label"]["width_mm"] == 100.5 and cfg["server"]["mdns"] is False
    assert cfg["server"]["name"] == "DHL Etikett" and cfg["output"]["options"] == ["a=1", "b=2"]


def test_ipp_codec_roundtrip():
    msg = ipp.Message((2, 0), ipp.OK, 7, [(ipp.PRINTER, [
        Attr(ipp.KEYWORD, "k", ["a", "b"]), Attr(ipp.INTEGER, "i", [5]),
        Attr(ipp.BEGIN_COLL, "c", [ipp.coll(x_dimension=(ipp.INTEGER, 21000))]),
        Attr(ipp.RESOLUTION, "r", [(300, 300, 3)])])], b"DATA")
    back = ipp.decode(ipp.encode(msg))
    g = back.group(ipp.PRINTER)
    assert g["k"].values == ["a", "b"] and g["i"].values == [5] and g["r"].values == [(300, 300, 3)]
    assert g["c"].values[0][0].name == "x-dimension" and back.data == b"DATA"


# ------------------------------------------------------------------ IPP-Server
def _req(op, *attrs, data=b"", rid=1):
    ops = [Attr(ipp.CHARSET, "attributes-charset", ["utf-8"]),
           Attr(ipp.LANG, "attributes-natural-language", ["en"]),
           Attr(ipp.URI, "printer-uri", ["ipp://localhost/ipp/print"]), *attrs]
    return ipp.encode(ipp.Message((2, 0), op, rid, [(ipp.OPERATION, ops)], data))


@pytest.fixture
def server(tmp_path):
    from http.server import ThreadingHTTPServer

    from labelbridge import server as srv
    cfg = _cfg(tmp_path)
    cfg["server"]["mdns"] = False
    srv.Handler.printer = srv.Printer(cfg)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), srv.Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield httpd.server_address[1], tmp_path
    httpd.shutdown()


def _post(port, body, chunked=False):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    if chunked:
        c.putrequest("POST", "/ipp/print")
        c.putheader("Content-Type", "application/ipp")
        c.putheader("Transfer-Encoding", "chunked")
        c.endheaders()
        for i in range(0, len(body), 4096):
            part = body[i:i + 4096]
            c.send(b"%x\r\n" % len(part) + part + b"\r\n")
        c.send(b"0\r\n\r\n")
    else:
        c.request("POST", "/ipp/print", body, {"Content-Type": "application/ipp"})
    return ipp.decode(c.getresponse().read())


def test_ipp_print_job(server):
    port, tmp = server
    attrs = _post(port, _req(ipp.GET_PRINTER_ATTRIBUTES)).group(ipp.PRINTER)
    assert "application/pdf" in attrs["document-format-supported"].values
    assert attrs["media-default"].values == ["iso_a4_210x297mm"]

    r = _post(port, _req(ipp.PRINT_JOB, Attr(ipp.MIME, "document-format", ["application/pdf"]), data=PDF),
              chunked=True)
    assert r.code == ipp.OK
    jid = r.group(ipp.JOB)["job-id"].values[0]
    for _ in range(100):
        j = _post(port, _req(ipp.GET_JOB_ATTRIBUTES, Attr(ipp.INTEGER, "job-id", [jid]))).group(ipp.JOB)
        if j["job-state"].values[0] >= 7:
            break
        time.sleep(0.1)
    assert j["job-state"].values[0] == 9, j["job-state-message"].values
    pngs = list(tmp.glob("*/label.png"))
    assert pngs and _decode(Image.open(pngs[0])) >= set(CODES)
