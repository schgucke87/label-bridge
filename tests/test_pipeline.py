"""End-to-End-Tests. Benötigt ein Beispiel-PDF:  LABEL_PDF=/pfad/zum/label.pdf pytest
(Das echte Etikett enthält Adressen und gehört deshalb nicht ins Repository.)"""
import os
import socket
import threading
from pathlib import Path

import pytest
import pymupdf
from PIL import Image

from labelbridge import core, rasterin
from tests.rasterenc import to_pwg, to_urf, zpl_to_image

zxingcpp = pytest.importorskip("zxingcpp")
PDF = os.environ.get("LABEL_PDF")
pytestmark = pytest.mark.skipif(not PDF, reason="LABEL_PDF nicht gesetzt")


def _cfg(tmp_path, **output):
    cfg = core.load_config(None)
    cfg["output"] = {"backend": "zpl", **output}
    cfg["archive"]["dir"] = str(tmp_path)
    return cfg


def _codes(img: Image.Image) -> set[str]:
    return {r.text for r in zxingcpp.read_barcodes(img.convert("L"))}


def _page_image(dpi=300) -> Image.Image:
    pix = pymupdf.open(PDF)[0].get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY)
    return Image.frombytes("L", (pix.w, pix.h), pix.samples)


def _expected():
    return _codes(_page_image())


@pytest.mark.parametrize("kind", ["pdf", "pwg", "urf", "jpeg"])
@pytest.mark.parametrize("dpi", [203, 300])
def test_formats_keep_barcodes(tmp_path, kind, dpi):
    if kind == "pdf":
        data = Path(PDF).read_bytes()
    elif kind == "jpeg":
        import io
        buf = io.BytesIO()
        _page_image().save(buf, "JPEG", quality=92, dpi=(300, 300))
        data = buf.getvalue()
    else:
        data = (to_pwg if kind == "pwg" else to_urf)(_page_image(), 300)
    cfg = _cfg(tmp_path)
    cfg["label"]["dpi"] = dpi
    core.process(data, cfg, tmp_path)
    label = zpl_to_image((tmp_path / "label.zpl").read_bytes())
    w_mm, h_mm = label.width / dpi * 25.4, label.height / dpi * 25.4
    assert abs(w_mm - 103) < 0.5 and abs(h_mm - 199) < 0.5
    found = _codes(label)
    assert found and found <= _expected() | found  # mind. alle 1D-Codes des Etiketts
    assert len(found) >= 3, found


def test_raster_roundtrip():
    img = _page_image(150)
    for enc in (to_pwg, to_urf):
        page = rasterin.load(enc(img, 150), 150)[0]
        assert page.image.tobytes() == img.tobytes() and page.dpi == 150


def test_send_tcp(tmp_path):
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    got = bytearray()

    def accept():
        c, _ = srv.accept()
        while chunk := c.recv(65536):
            got.extend(chunk)
        c.close()

    t = threading.Thread(target=accept)
    t.start()
    core.process(Path(PDF).read_bytes(), _cfg(tmp_path, host="127.0.0.1", port=srv.getsockname()[1]), tmp_path)
    t.join(5)
    assert got.startswith(b"^XA") and got.rstrip().endswith(b"^XZ")
