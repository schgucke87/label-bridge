"""Etikett auf einer A4-Seite finden.

Vorgehen (rein bildbasiert, funktioniert für PDF und Rasterjobs gleich):
  1. Schnittlinie suchen: eine (gestrichelte) Linie, die fast über die ganze
     Seitenbreite bzw. -höhe läuft und grob in der Seitenmitte liegt.
  2. Die Seite an der Linie teilen und die Hälfte mit Strichcodes wählen.
     1D-Strichcodes erkennt man daran, dass viele aufeinanderfolgende Bildzeilen
     (oder -spalten) identisch sind und viele Schwarz/Weiß-Wechsel enthalten.
  3. Auf den bedruckten Bereich zuschneiden (ohne Scheren-Symbol an der Linie).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from PIL import Image

MM = 25.4


@dataclass
class Region:
    box: tuple[int, int, int, int]  # left, top, right, bottom in Pixeln
    reason: str


def _dark(img: Image.Image, threshold: int = 160) -> np.ndarray:
    return np.asarray(img) < threshold


def find_cut_line(dark: np.ndarray, dpi: float):
    """Gibt ('h'|'v', position) oder None zurück."""
    h, w = dark.shape
    best = None
    for axis, length, profile in (("h", w, dark.sum(1)), ("v", h, dark.sum(0))):
        n = len(profile)
        lo, hi = int(n * 0.3), int(n * 0.7)
        idx = lo + int(np.argmax(profile[lo:hi]))
        frac = profile[idx] / length
        if frac > 0.6 and (best is None or frac > best[2]):
            best = (axis, idx, frac)
    return None if best is None else (best[0], best[1])


def barcode_score(dark: np.ndarray) -> int:
    """Längster Lauf identischer, wechselreicher Scanlinien (in beiden Richtungen)."""
    score = 0
    for a in (dark, dark.T):
        if a.shape[0] < 2:
            continue
        transitions = np.count_nonzero(a[:, 1:] != a[:, :-1], axis=1)
        same = np.count_nonzero(a[1:] != a[:-1], axis=1) <= max(2, a.shape[1] // 500)
        good = (transitions[1:] >= 40) & same
        run = cur = 0
        for g in good:
            cur = cur + 1 if g else 0
            run = max(run, cur)
        score = max(score, run)
    return score


def ink_bbox(dark: np.ndarray, min_px: int = 2):
    rows = np.where(dark.sum(1) >= min_px)[0]
    cols = np.where(dark.sum(0) >= min_px)[0]
    if len(rows) == 0:
        return None
    return int(cols[0]), int(rows[0]), int(cols[-1]) + 1, int(rows[-1]) + 1


def locate(img: Image.Image, dpi: float, pick: str = "auto", margin_mm: float = 0.5) -> Region | None:
    dark = _dark(img)
    h, w = dark.shape
    gap = int(10 / MM * dpi)  # Abstand zur Schnittlinie (Schere, Strichelung)

    cut = find_cut_line(dark, dpi)
    if cut is None:
        candidates = {"page": (0, 0, w, h)}
        reason = "keine Schnittlinie, ganze Seite"
    elif cut[0] == "h":
        y = cut[1]
        candidates = {"top": (0, 0, w, max(0, y - gap)), "bottom": (0, min(h, y + gap), w, h)}
        reason = f"waagerechte Schnittlinie bei {y / dpi * MM:.0f} mm"
    else:
        x = cut[1]
        candidates = {"left": (0, 0, max(0, x - gap), h), "right": (min(w, x + gap), 0, w, h)}
        reason = f"senkrechte Schnittlinie bei {x / dpi * MM:.0f} mm"

    if pick != "auto" and pick in candidates:
        name = pick
    else:
        scores = {}
        for k, (l, t, r, b) in candidates.items():
            scores[k] = barcode_score(dark[t:b, l:r])
        name = max(scores, key=scores.get)
        if scores[name] < 15:
            return None
        reason += f", Barcode-Score {scores}"

    l, t, r, b = candidates[name]
    bb = ink_bbox(dark[t:b, l:r])
    if bb is None:
        return None
    m = int(margin_mm / MM * dpi)
    box = (max(0, l + bb[0] - m), max(0, t + bb[1] - m), min(w, l + bb[2] + m), min(h, t + bb[3] + m))
    return Region(box, f"{reason} → {name}")
