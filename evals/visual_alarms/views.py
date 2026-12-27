"""Every way of looking at one logo: whole, turned, words painted out, symbol alone, lettering alone, crops, plain style."""
import cv2
import numpy as np
from PIL import Image, ImageOps

TURNED = ["flip", "r90", "r180", "r270", "inv", "gray"]
PARTS = ["art", "sym0", "sym1", "sym2", "txt0", "txt", "c0", "c1", "c2", "c3", "c4", "L", "R", "T"]
PLAIN = {"bfull": "full", "bart": "art", "bsym0": "sym0", "bsym1": "sym1", "bL": "L", "bR": "R", "bT": "T"}


def background(a):
    return np.median(np.concatenate([a[0], a[-1], a[:, 0], a[:, -1]]), 0)


def trim(a, step=24):
    ys, xs = np.where(np.abs(a.astype(int) - background(a)).max(2) > step)
    return a if len(ys) < 20 else a[ys.min():ys.max() + 1, xs.min():xs.max() + 1]


def square(image):
    """Pad to a square of the logo's own background, so no model crops or squeezes it."""
    image = image.convert("RGB")
    side = int(max(image.size) * 1.08) + 2
    canvas = Image.new("RGB", (side, side), tuple(int(v) for v in background(np.asarray(image))))
    canvas.paste(image, ((side - image.width) // 2, (side - image.height) // 2))
    return canvas


def _box(quad, w, h):
    q = np.array(quad)
    (x0, y0), (x1, y1) = q.min(0), q.max(0)
    x0, y0, x1, y1 = (int(round(v)) for v in (x0, y0, x1, y1))
    return max(0, x0), max(0, y0), min(w, x1), min(h, y1)


def views(image, boxes, wanted):
    """boxes are the lettering found in the picture. Returns {look: picture}; a look that does not exist is left out."""
    a = np.asarray(image.convert("RGB"))
    h, w = a.shape[:2]
    whole = trim(a)
    if min(whole.shape[:2]) < 6:
        whole = a
    make = {"full": lambda: Image.fromarray(whole), "flip": lambda: ImageOps.mirror(Image.fromarray(whole)),
            "r90": lambda: Image.fromarray(np.rot90(whole).copy()), "r180": lambda: Image.fromarray(np.rot90(whole, 2).copy()),
            "r270": lambda: Image.fromarray(np.rot90(whole, 3).copy()), "inv": lambda: ImageOps.invert(Image.fromarray(whole)),
            "gray": lambda: ImageOps.grayscale(Image.fromarray(whole)).convert("RGB")}
    out = {k: f() for k, f in make.items() if k in wanted}
    if not set(wanted) & set(PARTS):
        return out

    # paint the words out
    mask, found = np.zeros((h, w), np.uint8), []
    for quad in boxes or []:
        x0, y0, x1, y1 = _box(quad, w, h)
        if x1 - x0 >= 4 and y1 - y0 >= 4:
            found.append((x0, y0, x1, y1))
            cv2.fillPoly(mask, [np.array(quad).round().astype(np.int32)], 255)
    art, bg = a, background(a)
    if found:
        k = max(3, int(0.015 * max(h, w)) | 1)
        mask = cv2.dilate(mask, np.ones((k, k), np.uint8))
        art = cv2.inpaint(a, mask, 3, cv2.INPAINT_TELEA) if mask.mean() < 255 * 0.93 else np.full_like(a, bg.astype(np.uint8))
        x0, y0, x1, y1 = max(found, key=lambda b: (b[3] - b[1]) * (b[2] - b[0]))
        out["txt0"] = Image.fromarray(a[y0:y1, x0:x1])
        e = np.array(found)
        out["txt"] = Image.fromarray(a[e[:, 1].min():e[:, 3].max(), e[:, 0].min():e[:, 2].max()])

    # what is left is the drawing; its largest blobs are the symbols
    ink = (np.abs(art.astype(int) - bg).max(2) > 40) & (mask == 0)
    if ink.mean() > 0.004:
        if found:
            out["art"] = Image.fromarray(trim(art))
        k = max(3, int(0.03 * max(h, w)) | 1)
        n, label, stats, _ = cv2.connectedComponentsWithStats(cv2.morphologyEx(ink.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((k, k), np.uint8)), connectivity=8)
        blobs = sorted(((s[4], *s[:4], i) for i, s in enumerate(stats) if i and s[4] >= 0.008 * h * w and min(s[2], s[3]) >= 0.08 * max(h, w)), reverse=True)
        j = 0
        for _, x, y, ww, hh, i in blobs[:3]:
            if ww * hh > 0.9 * whole.shape[0] * whole.shape[1] and not found:
                continue
            part = art[y:y + hh, x:x + ww].copy()
            part[label[y:y + hh, x:x + ww] != i] = bg
            out[f"sym{j}"] = Image.fromarray(part)
            j += 1

    H, W = whole.shape[:2]
    ch, cw = int(0.6 * H), int(0.6 * W)
    if min(ch, cw) >= 24:
        for i, (y, x) in enumerate([(0, 0), (0, W - cw), (H - ch, 0), (H - ch, W - cw), ((H - ch) // 2, (W - cw) // 2)]):
            out[f"c{i}"] = Image.fromarray(whole[y:y + ch, x:x + cw])
    if W > 1.5 * H and H >= 20:  # where a symbol usually sits
        out["L"], out["R"] = Image.fromarray(whole[:, :int(H * 1.05)]), Image.fromarray(whole[:, W - int(H * 1.05):])
    elif H >= 40:
        out["T"] = Image.fromarray(whole[:int(0.55 * H)])
    return {k: v for k, v in out.items() if k in wanted and (min(v.size) >= 4 or k == "full")}


def windows(image, sizes=(0.2, 0.3, 0.45)):
    """Overlapping squares of three sizes, for a pack that may carry a device anywhere. Nearly empty ones are left out."""
    a = np.asarray(image.convert("RGB"))
    h, w = a.shape[:2]
    out, done = {}, set()
    for size in sizes:
        side = min(int(size * max(h, w)), h, w)
        if side < 32 or side in done:
            continue
        done.add(side)
        starts = lambda length: np.linspace(0, length - side, 1 + int(np.ceil((length - side) / (side / 2)))).astype(int)
        for y in starts(h):
            for x in starts(w):
                part = a[y:y + side, x:x + side]
                if (np.abs(part.astype(int) - background(part)).max(2) > 40).mean() > 0.03:
                    out[f"w{len(out)}"] = Image.fromarray(part)
    return out or {"w0": Image.fromarray(a)}


def plain(image, bg=None):
    """One plain style: dark on white, whatever the colours or the scan."""
    a = np.asarray(image.convert("RGB")).astype(np.float32)
    d = np.abs(a - (background(a) if bg is None else bg)).max(2)
    d = np.clip(d / max(np.percentile(d, 98), 30), 0, 1) ** 0.6
    return Image.fromarray((255 * (1 - d)).astype(np.uint8)).convert("RGB")


def pieces(image, boxes, most=4):
    """Separate blobs of the untouched logo, and each lettering box alone, because a reader can take a symbol for letters."""
    a = np.asarray(image.convert("RGB"))
    h, w = a.shape[:2]
    bg, out = background(a), {}
    ink = (np.abs(a.astype(int) - bg).max(2) > 40).astype(np.uint8)
    ys, xs = np.where(ink)
    extent = max(1, (ys.max() - ys.min() + 1) * (xs.max() - xs.min() + 1)) if len(ys) else 1
    k = max(3, int(0.02 * max(h, w)) | 1)
    _, label, stats, _ = cv2.connectedComponentsWithStats(cv2.morphologyEx(ink, cv2.MORPH_CLOSE, np.ones((k, k), np.uint8)), connectivity=8)
    blobs = []
    for i, (x, y, ww, hh, _) in enumerate(stats):
        if i and min(ww, hh) >= max(14, 0.1 * min(h, w)) and max(ww, hh) <= 4 * min(ww, hh) and ww * hh <= 0.85 * extent:
            blobs.append((ww * hh * min(ww, hh) / max(ww, hh), x, y, ww, hh, i))
    for j, (_, x, y, ww, hh, i) in enumerate(sorted(blobs, reverse=True)[:most]):
        part = a[y:y + hh, x:x + ww].copy()
        part[label[y:y + hh, x:x + ww] != i] = bg
        out[f"k{j}"] = plain(Image.fromarray(part), bg)
    words = []
    for quad in boxes or []:
        q = np.array(quad)
        x0, y0 = np.maximum(q.min(0), 0).astype(int)
        x1, y1 = np.minimum(np.ceil(q.max(0)), (w, h)).astype(int)
        if min(x1 - x0, y1 - y0) >= 10 and (x1 - x0) * (y1 - y0) < 0.85 * extent:
            words.append(((x1 - x0) * (y1 - y0), x0, y0, x1, y1))
    if len(words) > 1 or not blobs:
        for j, (_, x0, y0, x1, y1) in enumerate(sorted(words, reverse=True)[:most]):
            out[f"b{j}"] = plain(Image.fromarray(a[y0:y1, x0:x1]), bg)
    return out


def plain_views(image, boxes):
    looks, bg = views(image, boxes, list(PLAIN.values())), background(np.asarray(image.convert("RGB")))
    return {name: plain(looks[v], bg) for name, v in PLAIN.items() if v in looks} | pieces(image, boxes)
