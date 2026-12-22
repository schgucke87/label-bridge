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


def label_block(img: Image.Image, dpi: float, gap_mm: float = 4.0):
    """Zusammenhängender Druckblock mit den meisten Strichcodes (ohne Schnittlinie).

    Die Seite wird grob gerastert (≈20 dpi), Druck um gap_mm/2 „verbreitert“, und die so
    entstehenden Blöcke werden verglichen. Hinweistexte, die durch Weißraum vom Etikett
    getrennt sind, bleiben eigene Blöcke. Gibt (box, score) oder None zurück.
    """
    grid = 20.0
    f = grid / dpi
    small = img.resize((max(1, round(img.width * f)), max(1, round(img.height * f))), Image.BOX)
    mask = np.asarray(small) < 235
    r = max(1, round(gap_mm / 2 / MM * grid))
    grown = mask.copy()
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            grown |= np.roll(np.roll(mask, dy, axis=0), dx, axis=1)
    h, w = grown.shape
    seen = np.zeros_like(grown)
    dark = _dark(img)
    best = None
    for y0 in range(h):
        for x0 in range(w):
            if not grown[y0, x0] or seen[y0, x0]:
                continue
            stack, cells = [(y0, x0)], 0
            seen[y0, x0] = True
            t, l, b, rr = y0, x0, y0, x0
            while stack:
                y, x = stack.pop()
                cells += 1
                t, b, l, rr = min(t, y), max(b, y), min(l, x), max(rr, x)
                for ny, nx in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
                    if 0 <= ny < h and 0 <= nx < w and grown[ny, nx] and not seen[ny, nx]:
                        seen[ny, nx] = True
                        stack.append((ny, nx))
            if cells < 50:  # zu klein für ein Etikett
                continue
            box = (int(max(0, (l - r) / f)), int(max(0, (t - r) / f)),
                   int(min(img.width, (rr + 1 + r) / f)), int(min(img.height, (b + 1 + r) / f)))
            score = barcode_score(dark[box[1]:box[3], box[0]:box[2]])
            if best is None or score > best[1]:
                best = (box, score)
    if best is None or best[1] < 15:
        return None
    bb = ink_bbox(dark[best[0][1]:best[0][3], best[0][0]:best[0][2]])
    if bb is None:
        return None
    x, y = best[0][0], best[0][1]
    return (x + bb[0], y + bb[1], x + bb[2], y + bb[3]), best[1]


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
    if cut is None and pick in ("auto", "page"):
        found = label_block(img, dpi)
        if found is not None:
            (l, t, r, b), score = found
            m = int(margin_mm / MM * dpi)
            return Region((max(0, l - m), max(0, t - m), min(w, r + m), min(h, b + m)),
                          f"keine Schnittlinie, Etikett-Block mit Strichcodes (Score {score})")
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


def region_box(img: Image.Image, dpi: float, x_mm: float, y_mm: float, w_mm: float, h_mm: float,
               trim: bool = True, margin_mm: float = 0.5) -> Region | None:
    """Fester Bereich in mm (von links oben). Mit trim: auf den bedruckten Inhalt darin verkleinern."""
    px = lambda mm: int(round(mm / MM * dpi))  # noqa: E731
    w, h = img.size
    l, t = max(0, px(x_mm)), max(0, px(y_mm))
    r, b = min(w, px(x_mm + w_mm)), min(h, px(y_mm + h_mm))
    if r - l < 5 or b - t < 5:
        return None
    reason = f"Bereich {x_mm:g}/{y_mm:g} mm, {w_mm:g}×{h_mm:g} mm"
    if not trim:
        return Region((l, t, r, b), reason)
    bb = ink_bbox(_dark(img.crop((l, t, r, b))))
    if bb is None:
        return None
    m = px(margin_mm)
    return Region((max(l, l + bb[0] - m), max(t, t + bb[1] - m), min(r, l + bb[2] + m), min(b, t + bb[3] + m)),
                  reason + ", auf Inhalt zugeschnitten")


def whole_page(img: Image.Image, dpi: float, margin_mm: float = 0.5) -> Region | None:
    bb = ink_bbox(_dark(img))
    if bb is None:
        return None
    m = int(round(margin_mm / MM * dpi))
    w, h = img.size
    return Region((max(0, bb[0] - m), max(0, bb[1] - m), min(w, bb[2] + m), min(h, bb[3] + m)),
                  "ganze Seite, auf Inhalt zugeschnitten")


def find(img: Image.Image, dpi: float, det: dict) -> Region | None:
    """Etikett nach der eingestellten Methode finden (auto | region | page)."""
    method = det.get("method", "auto")
    margin = float(det.get("margin_mm", 0.5))
    if method == "region":
        return region_box(img, dpi, float(det["region_x_mm"]), float(det["region_y_mm"]),
                          float(det["region_w_mm"]), float(det["region_h_mm"]),
                          bool(det.get("region_trim", True)), margin)
    if method == "page":
        return whole_page(img, dpi, margin)
    return locate(img, dpi, det.get("pick", "auto"), margin)
