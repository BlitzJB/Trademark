"""Read the name out of a logo picture.

Recall comes first, so a logo gives back every plausible reading rather than one
answer, and a failure is reported instead of looking like a logo without text.
Runs on a CPU with PP-OCRv6 (Apache-2.0); nothing leaves the machine.
"""

from __future__ import annotations

import unicodedata
from dataclasses import asdict, dataclass, field
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageChops

MIN_SCORE = 0.3


@dataclass
class Line:
    text: str
    score: float
    height: float  # share of the logo's height
    view: str


@dataclass
class Reading:
    """status is "text", "no_text" (read fine, nothing there) or "failed"."""

    status: str
    names: list[str] = field(default_factory=list)  # best guess first
    lines: list[Line] = field(default_factory=list)
    error: str | None = None

    def as_dict(self) -> dict:
        return asdict(self)


def key(text: str) -> str:
    """Letters and digits only, any script, for comparing readings."""
    return "".join(
        c
        for c in unicodedata.normalize("NFKD", text).casefold()
        if unicodedata.category(c)[0] in "LN" or (unicodedata.category(c) in ("Mc", "Mn") and ord(c) > 0x900)
    )


def _background(image: Image.Image) -> tuple[int, ...]:
    a = np.asarray(image)
    edge = np.concatenate([a[0], a[-1], a[:, 0], a[:, -1]])
    return tuple(int(v) for v in np.median(edge, 0))


def _fit(image: Image.Image, size: int, margin: int) -> np.ndarray:
    """Scale the long side to size, add a plain margin, return BGR."""
    scale = size / max(image.size)
    image = image.resize((max(1, round(image.width * scale)), max(1, round(image.height * scale))), Image.LANCZOS)
    canvas = Image.new("RGB", (image.width + 2 * margin, image.height + 2 * margin), _background(image))
    canvas.paste(image, (margin, margin))
    return np.asarray(canvas)[:, :, ::-1].copy()


def _trim(image: Image.Image) -> Image.Image:
    flat = Image.new("RGB", image.size, _background(image))
    box = ImageChops.difference(image, flat).convert("L").point(lambda v: 255 * (v > 40)).getbbox()
    return image.crop(box) if box else image


def _unrolled(image: Image.Image) -> list[np.ndarray]:
    """Text set around a badge, straightened: the top arc and the bottom arc."""
    square = cv2.resize(np.asarray(image)[:, :, ::-1], (600, 600))
    polar = cv2.warpPolar(square, (300, 1800), (300, 300), 300, cv2.WARP_POLAR_LINEAR)
    strip = cv2.rotate(polar, cv2.ROTATE_90_COUNTERCLOCKWISE)  # angle left to right, rim on top
    top = np.concatenate([strip[:, 900:], strip[:, :900]], 1)
    bottom = cv2.rotate(np.concatenate([strip[:, 1350:], strip[:, :1350]], 1), cv2.ROTATE_180)
    return [top[:270].copy(), bottom[-270:].copy()]


def _straighten(image: np.ndarray, box: np.ndarray) -> np.ndarray:
    box = np.asarray(box, np.float32)
    w = max(8, int(max(np.linalg.norm(box[0] - box[1]), np.linalg.norm(box[2] - box[3]))))
    h = max(8, int(max(np.linalg.norm(box[0] - box[3]), np.linalg.norm(box[1] - box[2]))))
    target = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    return cv2.warpPerspective(image, cv2.getPerspectiveTransform(box, target), (w, h), borderMode=cv2.BORDER_REPLICATE)


def split_by_size(line: np.ndarray, ratio: float = 1.35) -> tuple[np.ndarray, np.ndarray] | None:
    """Cut a text line where its letters change size, as in a large OCB then a small ERG."""
    grey = cv2.cvtColor(line, cv2.COLOR_BGR2GRAY)
    grey = cv2.resize(grey, None, fx=96 / grey.shape[0], fy=96 / grey.shape[0], interpolation=cv2.INTER_CUBIC)
    _, ink = cv2.threshold(grey, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    if ink.mean() > 127:
        ink = 255 - ink
    _, _, stats, _ = cv2.connectedComponentsWithStats(ink)
    pieces = sorted((x, y, x + w, y + h) for x, y, w, h, area in stats[1:] if h > 22 and area > 60 and w < 2.5 * h)
    merged: list[list[int]] = []
    for x0, y0, x1, y1 in pieces:  # a broken letter is one letter: join pieces stacked above each other
        if merged and min(x1, merged[-1][2]) - x0 > 0.5 * min(x1 - x0, merged[-1][2] - merged[-1][0]):
            last = merged[-1]
            merged[-1] = [last[0], min(last[1], y0), max(last[2], x1), max(last[3], y1)]
        else:
            merged.append([x0, y0, x1, y1])
    letters = [(x0, x1 - x0, y1 - y0) for x0, y0, x1, y1 in merged]
    best = None
    for cut in range(2, len(letters) - 1):
        left, right = [h for _, _, h in letters[:cut]], [h for _, _, h in letters[cut:]]
        big, small = (left, right) if np.median(left) > np.median(right) else (right, left)
        gap = min(big) / max(small)
        if gap >= ratio and (best is None or gap > best[0]):
            best = gap, (letters[cut - 1][0] + letters[cut - 1][1] + letters[cut][0]) / 2
    if best is None:
        return None
    x = int(best[1] * line.shape[1] / ink.shape[1])
    return (line[:, :x], line[:, x:]) if 8 < x < line.shape[1] - 8 else None


LOOKALIKE_LETTERS = (("vv", "w"), ("rn", "m"), ("cl", "d"), ("q", "o"), ("0", "o"), ("1", "l"), ("5", "s"), ("8", "b"))


def at_a_glance(text: str) -> str | None:
    """What the lettering passes for: WQVV reads as wow. None if nothing changes."""
    glance = key(text)
    if glance.isdigit() or not glance.isascii() or len(glance) > 12:
        return None
    for drawn, seen in LOOKALIKE_LETTERS:
        glance = glance.replace(drawn, seen)
    return glance if glance != key(text) else None


class LogoReader:
    """Reads one logo at several sizes, because the text finder misses words that
    fill the frame and words that curve around a badge."""

    def __init__(self, models: str | Path, threads: int = 4):
        from rapidocr import RapidOCR

        models = Path(models)
        self.ocr = RapidOCR(
            params={
                "Global.log_level": "error",
                "Global.text_score": 0.0,
                "EngineConfig.onnxruntime.intra_op_num_threads": threads,
                "Det.model_path": str(models / "det.onnx"),
                "Rec.model_path": str(models / "rec.onnx"),
                "Rec.rec_keys_path": str(models / "keys.txt"),
            }
        )

    def _find(self, image: np.ndarray, view: str) -> list[tuple[Line, np.ndarray]]:
        found = self.ocr(image, use_det=True, use_cls=True, use_rec=True)
        if found.txts is None:
            return []
        out = []
        for box, text, score in zip(found.boxes, found.txts, found.scores):
            box = np.asarray(box)
            out.append((Line(text, float(score), float(np.linalg.norm(box[0] - box[3]) / image.shape[0]), view), box))
        return out

    def _recognise(self, image: np.ndarray, view: str) -> list[Line]:
        found = self.ocr(image, use_det=False, use_cls=False, use_rec=True)
        return [Line(t, float(s), 1.0, view) for t, s in zip(found.txts or [], found.scores or [])]

    def read(self, path: str | Path) -> Reading:
        try:
            image = Image.open(path).convert("RGB")
            views = [self._lines(_fit(image, 640, 30), "normal"), self._lines(_fit(image, 320, 160), "small")]
            trimmed = _trim(image)
            views.append(self._recognise(np.asarray(trimmed)[:, :, ::-1].copy(), "whole"))
            if 0.75 < trimmed.width / trimmed.height < 1.33:
                views += [self._lines(arc, "badge") for arc in _unrolled(trimmed)]
        except Exception as error:  # one unreadable file must not stop a whole issue
            return Reading("failed", error=f"{type(error).__name__}: {error}")
        views = [[line for line in view if _plausible(line)] for view in views]
        names = readings(views)
        return Reading("text" if names else "no_text", names, [line for view in views for line in view])

    def _lines(self, image: np.ndarray, view: str) -> list[Line]:
        lines = []
        for line, box in self._find(image, view):
            lines.append(line)
            if line.text.isupper() and len(key(line.text)) >= 4:
                for part in split_by_size(_straighten(image, box)) or ():
                    lines += self._recognise(part.copy(), "part")
        return lines


def _plausible(line: Line) -> bool:
    """Decorative shapes often come back as faint Chinese characters; a real Chinese name scores high."""
    chinese = any("\u3040" <= c <= "\u9fff" for c in line.text)
    return bool(key(line.text)) and line.score >= (0.8 if chinese else MIN_SCORE)


def readings(views: list[list[Line]]) -> list[str]:
    """Each line alone, largest first, and each view's lines joined in reading order."""
    order: list[str] = []
    for view in views:
        whole = [line for line in view if line.view != "part"]
        order += [line.text for line in sorted(whole, key=lambda line: -line.height)[:1]]
        if 1 < len(whole) <= 4:
            order.append(" ".join(line.text for line in whole))
    rest = [line for view in views for line in view]
    order += [line.text for line in sorted(rest, key=lambda line: -line.height)]
    seen, names = set(), []
    for text in order:
        k = key(text)
        if k and k not in seen:
            seen.add(k)
            names.append(text)
    if any(len(key(name)) > 1 for name in names):  # stray strokes, unless a single letter is all there is
        names = [name for name in names if len(key(name)) > 1]
    glances = [g for g in map(at_a_glance, names) if g and g not in seen]
    return names + list(dict.fromkeys(glances))
