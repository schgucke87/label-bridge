"""Ausgeschnittenen Bereich drehen und auf das Etikettenformat setzen."""
from __future__ import annotations

import numpy as np
from PIL import Image

from .detect import barcode_score

MM = 25.4


def compose(img: Image.Image, src_dpi: float, *, width_mm: float, height_mm: float, dpi: int,
            rotate: str = "auto", mode: str = "fit", threshold: int = 150,
            offset_x_mm: float = 0.0, offset_y_mm: float = 0.0,
            scale_percent: float = 100.0) -> Image.Image:
    """Gibt ein 1-bit-Bild in Etikettengröße (Hochformat) zurück.

    rotate: auto | none | cw | ccw | 180 | auto-cw | auto-ccw
            auto-*: dreht nur, wenn quer.  auto: wie auto-cw, danach um 180° drehen,
            falls die Strichcodes oben liegen (bei DHL-Etiketten stehen sie unten).
    mode:   fit    = auf Etikett skalieren (Seitenverhältnis bleibt; gleicht verkleinert
                     gedruckte A4-Seiten aus, max. Faktor 1.25)
            actual = Originalgröße (1:1), verkleinert nur, falls es nicht passt
    scale_percent: zusätzliche Skalierung danach (z. B. 97 = etwas kleiner, Rand gewinnen)
    """
    flip_check = rotate == "auto"
    if rotate.startswith("auto"):
        rotate = (rotate[5:] or "cw") if img.width > img.height else "none"
    angle = {"none": 0, "ccw": 90, "cw": -90, "180": 180}[rotate]
    if angle:
        img = img.rotate(angle, expand=True, fillcolor=255)
    if flip_check:
        dark = np.asarray(img) < 160
        half = dark.shape[0] // 2
        if barcode_score(dark[:half]) > barcode_score(dark[half:]):
            img = img.rotate(180)

    cw, ch = round(width_mm / MM * dpi), round(height_mm / MM * dpi)
    scale = dpi / src_dpi
    fit = min(cw / img.width, ch / img.height)
    if mode == "fit":
        scale = min(fit, scale * 1.25)
    elif img.width * scale > cw or img.height * scale > ch:
        scale = fit
    scale *= float(scale_percent or 100) / 100
    if abs(scale - 1.0) > 1e-3:
        img = img.resize((max(1, round(img.width * scale)), max(1, round(img.height * scale))),
                         Image.LANCZOS)

    canvas = Image.new("L", (cw, ch), 255)
    x = (cw - img.width) // 2 + round(offset_x_mm / MM * dpi)
    y = (ch - img.height) // 2 + round(offset_y_mm / MM * dpi)
    canvas.paste(img, (x, y))
    # harter Schwellwert statt Dithering → scharfe Barcodekanten
    return canvas.point(lambda v: 0 if v < threshold else 255).convert("1", dither=Image.NONE)
