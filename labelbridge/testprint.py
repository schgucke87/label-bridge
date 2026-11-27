"""Kalibrier-Etikett: Rahmen 2 mm vom Rand, Mittelkreuz, mm-Skalen und aktuelle Einstellungen.

Liegt der Rahmen nicht gleichmäßig auf dem Etikett, zeigt die Skala direkt, um wie viele
Millimeter „Versatz X/Y“ korrigiert werden muss.
"""
from __future__ import annotations

import datetime as dt

from PIL import Image, ImageDraw, ImageFont

from . import layout

MM = 25.4


def _font(size: int):
    for name in ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf", "Arial.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size)
    except TypeError:
        return ImageFont.load_default()


def pattern(cfg: dict) -> Image.Image:
    lab, out = cfg["label"], cfg["output"]
    dpi = int(lab["dpi"])
    px = lambda mm: round(mm / MM * dpi)  # noqa: E731
    w, h = px(lab["width_mm"]), px(lab["height_mm"])
    img = Image.new("L", (w, h), 255)
    d = ImageDraw.Draw(img)
    lw = max(2, px(0.4))

    d.rectangle((px(2), px(2), w - 1 - px(2), h - 1 - px(2)), outline=0, width=lw)
    # Mittelkreuz
    cx, cy = w // 2, h // 2
    d.line((cx - px(10), cy, cx + px(10), cy), fill=0, width=lw)
    d.line((cx, cy - px(10), cx, cy + px(10)), fill=0, width=lw)
    # mm-Skalen oben und links (ab Etikettenrand), Striche alle 1 mm, lang alle 5/10 mm
    small = _font(px(2.2))
    for mm in range(0, int(lab["width_mm"]) + 1):
        ln = px(5) if mm % 10 == 0 else px(3.5) if mm % 5 == 0 else px(2)
        x = px(mm)
        d.line((x, px(4), x, px(4) + ln), fill=0, width=1 if mm % 5 else 2)
        if mm % 10 == 0 and 0 < mm < lab["width_mm"] - 4:
            d.text((x + 2, px(4) + ln), str(mm), fill=0, font=small)
    for mm in range(0, int(lab["height_mm"]) + 1):
        ln = px(5) if mm % 10 == 0 else px(3.5) if mm % 5 == 0 else px(2)
        y = px(mm)
        d.line((px(4), y, px(4) + ln, y), fill=0, width=1 if mm % 5 else 2)
        if mm % 10 == 0 and 0 < mm < lab["height_mm"] - 4:
            d.text((px(4) + ln + 2, y - px(1)), str(mm), fill=0, font=small)

    big, mid = _font(px(5)), _font(px(3.2))
    lines = [
        ("label-bridge Testdruck", big),
        (f"Etikett {lab['width_mm']:g} × {lab['height_mm']:g} mm · {dpi} dpi", mid),
        (f"Versatz X {lab['offset_x_mm']:+g} mm · Y {lab['offset_y_mm']:+g} mm", mid),
        (f"Skalierung {lab.get('scale_percent', 100):g} % · Schwelle {lab['threshold']}", mid),
        (f"Dichte {out.get('darkness') or '–'} · Tempo {out.get('speed') or '–'}", mid),
        (dt.datetime.now().strftime("%d.%m.%Y %H:%M"), mid),
        ("", mid),
        ("Rahmen = 2 mm vom Rand.", mid),
        ("Ungleichmäßig? Versatz anpassen.", mid),
    ]
    y = px(22)
    for text, f in lines:
        d.text((px(14), y), text, fill=0, font=f)
        y += px(6.5) if f is big else px(5)
    # Strichcode-artige Balken unten zum Prüfen der Schärfe (1, 2, 3 Punkte breit)
    yb = h - px(40)
    for i, width in enumerate((1, 2, 3)):
        x0 = px(14) + i * px(26)
        x = x0
        while x < x0 + px(22):
            d.rectangle((x, yb, x + width - 1, yb + px(18)), fill=0)
            x += width * 2
        d.text((x0, yb + px(19)), f"{width} Punkt", fill=0, font=small)
    return img


def render(cfg: dict) -> Image.Image:
    """Muster wie ein normales Etikett durch die Layout-Stufe schicken (Versatz wirkt, 1:1)."""
    lab = cfg["label"]
    return layout.compose(pattern(cfg), int(lab["dpi"]), width_mm=lab["width_mm"], height_mm=lab["height_mm"],
                          dpi=int(lab["dpi"]), rotate="none", mode="actual", threshold=128,
                          offset_x_mm=lab["offset_x_mm"], offset_y_mm=lab["offset_y_mm"])
