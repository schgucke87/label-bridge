"""Test-Hilfen: PWG-Raster/URF erzeugen (wie Android es schickt) und ZPL zurücklesen."""
import re
import struct

from PIL import Image


def _pack_line(line: bytes) -> bytes:
    out, i, n = bytearray(), 0, len(line)
    while i < n:
        j = i
        while j + 1 < n and line[j + 1] == line[i] and j - i < 127:
            j += 1
        if j > i:  # Wiederholung
            out += bytes([j - i, line[i]])
            i = j + 1
        else:  # Literal-Lauf
            k = i
            while k + 1 < n and line[k + 1] != line[k] and k - i < 127:
                k += 1
            cnt = k - i + 1
            out += (bytes([0]) if cnt == 1 else bytes([257 - cnt])) + line[i:i + cnt]
            i += cnt
    return bytes(out)


def _lines(img: Image.Image) -> bytes:
    raw, w = img.tobytes(), img.width
    out, y = bytearray(), 0
    while y < img.height:
        line = raw[y * w:(y + 1) * w]
        rep = 1
        while y + rep < img.height and rep < 256 and raw[(y + rep) * w:(y + rep + 1) * w] == line:
            rep += 1
        out += bytes([rep - 1]) + _pack_line(line)
        y += rep
    return bytes(out)


def to_pwg(img: Image.Image, dpi: int) -> bytes:
    img = img.convert("L")
    h = bytearray(1796)
    h[0:8] = b"PwgRaster"[:8]
    struct.pack_into(">II", h, 276, dpi, dpi)
    struct.pack_into(">II", h, 372, img.width, img.height)
    struct.pack_into(">IIIII", h, 384, 8, 8, img.width, 0, 18)  # sgray_8
    return b"RaS2" + bytes(h) + _lines(img)


def to_urf(img: Image.Image, dpi: int) -> bytes:
    img = img.convert("L")
    hdr = struct.pack(">BBBBII", 8, 0, 1, 4, 0, 0) + struct.pack(">III", img.width, img.height, dpi) + bytes(8)
    return b"UNIRAST\x00" + struct.pack(">I", 1) + hdr + _lines(img)


def zpl_to_image(zpl: bytes) -> Image.Image:
    m = re.search(rb"\^GFA,(\d+),\d+,(\d+),([0-9A-F]+)", zpl)
    total, row = int(m[1]), int(m[2])
    width = int(re.search(rb"\^PW(\d+)", zpl)[1])
    raw = bytes(b ^ 0xFF for b in bytes.fromhex(m[3].decode()))
    return Image.frombytes("1", (row * 8, total // row), raw).crop((0, 0, width, total // row))
