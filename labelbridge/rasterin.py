"""Druckjob einlesen: PDF, PWG-Raster (image/pwg-raster) oder Apple-Raster (image/urf).

Android schickt je nach Druckerfähigkeiten PDF oder Rasterdaten. Alles wird hier
zu einer Liste von Graustufen-Bildern (PIL "L") mit bekannter Auflösung normalisiert.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass

from PIL import Image


@dataclass
class Page:
    image: Image.Image  # Modus "L" (0 = schwarz, 255 = weiß)
    dpi: float


def sniff(data: bytes) -> str:
    if data[:5] == b"%PDF-":
        return "application/pdf"
    if data[:4] in (b"RaS2", b"2SaR"):
        return "image/pwg-raster"
    if data[:8] == b"UNIRAST\x00":
        return "image/urf"
    if data[:4] == b"\x89PNG" or data[:3] == b"\xff\xd8\xff":
        return "image/*"
    raise ValueError("Unbekanntes Dokumentformat")


def load(data: bytes, dpi: int) -> list[Page]:
    kind = sniff(data)
    if kind == "application/pdf":
        return _load_pdf(data, dpi)
    if kind == "image/pwg-raster":
        return _load_pwg(data)
    if kind == "image/urf":
        return _load_urf(data)
    img = Image.open(__import__("io").BytesIO(data))
    return [Page(img.convert("L"), float(img.info.get("dpi", (dpi, dpi))[0]))]


def _load_pdf(data: bytes, dpi: int) -> list[Page]:
    import pypdfium2 as pdfium

    doc = pdfium.PdfDocument(data)
    pages = []
    try:
        for page in doc:
            bmp = page.render(scale=dpi / 72, grayscale=True, may_draw_forms=True)
            pages.append(Page(bmp.to_pil().convert("L"), float(dpi)))
    finally:
        doc.close()
    return pages


def _decode_lines(buf: memoryview, pos: int, width: int, height: int, bpp: int, white: int):
    """PackBits-Variante aus PWG 5102.4 (identisch bei URF)."""
    out = bytearray()
    line_len = width * bpp
    y = 0
    while y < height:
        repeat = buf[pos] + 1
        pos += 1
        line = bytearray()
        while len(line) < line_len:
            c = buf[pos]
            pos += 1
            if c == 128:  # Rest der Zeile mit Weiß füllen
                line.extend(bytes([white]) * (line_len - len(line)))
            elif c < 128:  # nächstes Pixel (c+1)-mal wiederholen
                line.extend(bytes(buf[pos:pos + bpp]) * (c + 1))
                pos += bpp
            else:  # (257-c) Pixel literal
                n = (257 - c) * bpp
                line.extend(buf[pos:pos + n])
                pos += n
        del line[line_len:]
        for _ in range(min(repeat, height - y)):
            out.extend(line)
        y += repeat
    return bytes(out), pos


def _to_gray(raw: bytes, w: int, h: int, bpp: int, inverted: bool) -> Image.Image:
    if bpp == 1:
        img = Image.frombytes("L", (w, h), raw)
    elif bpp == 3:
        img = Image.frombytes("RGB", (w, h), raw).convert("L")
    else:
        raise ValueError(f"Nicht unterstützte Farbtiefe: {bpp * 8} bit")
    if inverted:
        img = img.point(lambda v: 255 - v)
    return img


def _load_pwg(data: bytes) -> list[Page]:
    buf = memoryview(data)
    pos, pages = 4, []
    while pos + 1796 <= len(buf):
        hdr = bytes(buf[pos:pos + 1796])
        pos += 1796
        res = struct.unpack(">I", hdr[276:280])[0]
        w, h = struct.unpack(">II", hdr[372:380])
        bits_color, bits_px = struct.unpack(">II", hdr[384:392])
        cspace = struct.unpack(">I", hdr[400:404])[0]
        if bits_color != 8:
            raise ValueError("Nur 8 bit pro Farbe unterstützt")
        bpp = bits_px // 8
        inverted = cspace == 3  # CUPS_CSPACE_K: 0 = weiß
        white = 0x00 if inverted else 0xFF
        raw, pos = _decode_lines(buf, pos, w, h, bpp, white)
        pages.append(Page(_to_gray(raw, w, h, bpp, inverted), float(res)))
    return pages


def _load_urf(data: bytes) -> list[Page]:
    buf = memoryview(data)
    count = struct.unpack(">I", data[8:12])[0]
    pos, pages = 12, []
    for _ in range(count):
        bpp = buf[pos] // 8
        w, h, res = struct.unpack(">III", bytes(buf[pos + 12:pos + 24]))
        pos += 32
        raw, pos = _decode_lines(buf, pos, w, h, bpp, 0xFF)
        pages.append(Page(_to_gray(raw, w, h, bpp, False), float(res)))
    return pages
