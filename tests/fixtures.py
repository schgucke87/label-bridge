"""Synthetisches A4-Etikett (ohne echte Adressdaten) im Stil der DHL-Retoure:
obere Hälfte = um 90° gedrehtes 103×199-mm-Etikett mit ITF-Strichcodes,
untere Hälfte = Infotext + QR-artiges Muster, dazwischen gestrichelte Schnittlinie."""
import random

import pymupdf

MM = 72 / 25.4
ITF = {"0": "nnwwn", "1": "wnnnw", "2": "nwnnw", "3": "wwnnn", "4": "nnwnw",
       "5": "wnwnn", "6": "nwwnn", "7": "nnnww", "8": "wnnwn", "9": "nwnwn"}
CODES = ["400310098892", "27601458990009"]


def _itf(page, x, y, digits, height, narrow=0.33 * MM, wide=0.9 * MM):
    seq = "nnnn"  # Start: Strich, Lücke, Strich, Lücke
    for a, b in zip(digits[::2], digits[1::2]):
        seq += "".join(p + q for p, q in zip(ITF[a], ITF[b]))
    seq += "wnn"  # Stopp
    for i, c in enumerate(seq):
        w = wide if c == "w" else narrow
        if i % 2 == 0:
            page.draw_rect(pymupdf.Rect(x, y, x + w, y + height), color=None, fill=(0, 0, 0))
        x += w


def label_pdf() -> pymupdf.Document:
    doc = pymupdf.open()
    p = doc.new_page(width=103 * MM, height=199 * MM)
    p.insert_text((6 * MM, 10 * MM), "PAKET Retoure", fontsize=16)
    for i, line in enumerate(["FROM Max Muster", "Musterweg 1", "12345 Musterstadt"]):
        p.insert_text((6 * MM, (18 + i * 5) * MM), line, fontsize=10)
    for i, line in enumerate(["TO Beispiel GmbH", "Lager 5", "54321 Beispielort"]):
        p.insert_text((8 * MM, (45 + i * 7) * MM), line, fontsize=14)
    _itf(p, 12 * MM, 110 * MM, CODES[0], 25 * MM)
    _itf(p, 8 * MM, 150 * MM, CODES[1], 28 * MM)
    return doc


def a4_pdf() -> bytes:
    a4 = pymupdf.open()
    page = a4.new_page(width=595.28, height=841.89)
    half = 841.89 / 2
    page.show_pdf_page(pymupdf.Rect(16, 8, 595.28 - 16, half - 8), label_pdf(), 0, rotate=-90)
    page.draw_line((5, half), (590, half), color=(0, 0, 0), width=0.8, dashes="[4 2] 0")
    rnd = random.Random(1)
    for i in range(12):
        page.insert_text((40, half + 40 + i * 14), "Sendungsinformation für Ihre Unterlagen " * 2, fontsize=9)
    for r in range(25):  # QR-artiges Muster: darf NICHT als Etikett erkannt werden
        for c in range(25):
            if rnd.random() < 0.5:
                page.draw_rect(pymupdf.Rect(40 + c * 3, 700 + r * 3, 43 + c * 3, 703 + r * 3),
                               color=None, fill=(0, 0, 0))
    return a4.tobytes(garbage=3, deflate=True)
