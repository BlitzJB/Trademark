"""Every figure in a logo on its own, including the ones inside, behind or touching the lettering.

Two finders, because each misses what the other sees:
  colour   blobs of one ink colour, with nothing joined up. Finds a device whose words run into it.
  model    a vision model lists every drawn figure with a box. Finds a cat that touches the letters around it.

    python -m evals.visual_alarms.figures find      needs vllm and a GPU; writes WORK/vec/figures.json
    python -m evals.visual_alarms.figures embed     what each figure is, in words; writes WORK/vec/figure_words.npz
"""
import json
import re
import sys

import cv2
import numpy as np
from PIL import Image

from .common import WORK, load, old, save
from .views import background, plain

MODEL = "Qwen/Qwen3-VL-8B-Instruct-FP8"
QUESTION = """List every separate drawn figure in this trademark picture: animals, people, plants, objects, emblems, badges, geometric symbols, and letters drawn as a symbol. Include small figures and figures inside, behind or touching the lettering. Do not list ordinary words. Answer with a JSON list and nothing else, at most 6 items, [] if there are only words:
[{"what": "1 to 4 words", "bbox_2d": [x1, y1, x2, y2]}]"""


def overlap(a, b):
    """Shared area over joint area of two (x, y, width, height) boxes."""
    w, h = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0]), min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
    both = max(w, 0) * max(h, 0)
    return both / (a[2] * a[3] + b[2] * b[3] - both)


def blobs(a, most, largest=0.85):
    """[(box, silhouette or cut-out)] of the biggest one-colour blobs of picture a, no two in the same place.
    A blob over `largest` of the picture is the picture itself, so it is left out."""
    bg = background(a)
    ink = np.abs(a.astype(int) - bg).max(2) > 60
    if ink.sum() < 50:
        return []
    ys, xs = np.where(ink)
    height, width = np.ptp(ys) + 1, np.ptp(xs) + 1
    lab = cv2.cvtColor(a, cv2.COLOR_RGB2LAB).astype(np.float32)
    sample = lab[ink]
    sample = sample[np.random.default_rng(0).choice(len(sample), min(4000, len(sample)), replace=False)]
    cv2.setRNGSeed(0)
    _, _, centres = cv2.kmeans(sample, min(4, len(sample)), None, (3, 15, 1.0), 2, cv2.KMEANS_PP_CENTERS)
    colours = []
    for c in centres:
        if all(np.linalg.norm(c - k) > 35 for k in colours):
            colours.append(c)
    masks = [ink]
    if len(colours) > 1:
        nearest = np.stack([((lab - c) ** 2).sum(2) for c in colours]).argmin(0)
        masks += [cv2.morphologyEx((ink & (nearest == i)).astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)) > 0 for i in range(len(colours))]
    found = []
    for i, mask in enumerate(masks):
        _, label, stats, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8), connectivity=4)
        for j, (x, y, w, h, n) in enumerate(stats):
            if j and min(w, h) >= 0.1 * max(height, width) and max(w, h) <= 4 * min(w, h) and w * h <= largest * height * width and n >= 0.06 * w * h:
                found.append((w * h, i, (x, y, w, h), label[y:y + h, x:x + w] == j))
    out = []
    for _, i, box, mask in sorted(found, key=lambda f: (-f[0], f[1])):
        if len(out) < most and all(overlap(box, other) <= 0.8 for other, _ in out):
            x, y, w, h = box
            if i:
                out.append((box, Image.fromarray(np.where(mask, 0, 255).astype(np.uint8)).convert("RGB")))
            else:
                part = a[y:y + h, x:x + w].copy()
                part[~mask] = bg
                out.append((box, plain(Image.fromarray(part), bg)))
    return out


def silhouettes(part):
    """The darkest and the lightest colour inside a box, each as a black shape on white. The figure is often one of them,
    whatever lies behind it; the lightest is left out where it is only the paper."""
    lab = cv2.cvtColor(part, cv2.COLOR_RGB2LAB).astype(np.float32)
    flat = lab.reshape(-1, 3)
    cv2.setRNGSeed(0)
    _, label, centres = cv2.kmeans(flat, 3, None, (3, 15, 1.0), 2, cv2.KMEANS_PP_CENTERS)
    order, paper, out = np.argsort(centres[:, 0]), cv2.cvtColor(background(part).astype(np.uint8)[None, None], cv2.COLOR_RGB2LAB)[0, 0, 0], []
    for c in (order[0], order[-1]) if paper < 200 else (order[0],):
        _, where, stats, _ = cv2.connectedComponentsWithStats((label.reshape(lab.shape[:2]) == c).astype(np.uint8), connectivity=8)
        if len(stats) < 2:
            continue
        i = 1 + stats[1:, 4].argmax()
        x, y, w, h, n = stats[i]
        if min(w, h) >= 12 and 0.05 * w * h <= n <= 0.9 * w * h:
            out.append(Image.fromarray(np.where(where[y:y + h, x:x + w] == i, 0, 255).astype(np.uint8)).convert("RGB"))
    return out


def within_shapes(a, most=3):
    """The picture inside each filled shape of a logo, largest first. What lies outside the shape is painted in its colour."""
    h, w = a.shape[:2]
    lab = cv2.cvtColor(cv2.bilateralFilter(a, 7, 40, 7), cv2.COLOR_RGB2LAB).astype(np.float32)
    cv2.setRNGSeed(0)
    colours = 5
    _, label, _ = cv2.kmeans(lab.reshape(-1, 3), colours, None, (3, 20, 1.0), 2, cv2.KMEANS_PP_CENTERS)
    label = label.reshape(h, w)
    ground = np.bincount(np.concatenate([label[0], label[-1], label[:, 0], label[:, -1]]), minlength=colours).argmax()
    out = []
    for colour in set(range(colours)) - {ground}:
        area = cv2.morphologyEx((label == colour).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
        for outline in cv2.findContours(area, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]:
            hull = cv2.convexHull(outline)
            size = cv2.contourArea(hull)
            x, y, ww, hh = cv2.boundingRect(hull)
            if not 0.02 * h * w <= size <= 0.8 * h * w or min(ww, hh) < 0.12 * max(h, w) or max(ww, hh) > 4 * min(ww, hh):
                continue
            mask = np.zeros((h, w), np.uint8)
            cv2.fillPoly(mask, [hull], 1)
            if not 0.08 < ((mask == 1) & (label != colour)).sum() / size < 0.85:      # nothing drawn in it, or hardly any fill
                continue
            part = a.copy()
            part[mask == 0] = np.median(a[(label == colour) & (mask == 1)], 0)
            out.append((size, part[y:y + hh, x:x + ww]))
    return [Image.fromarray(p) for _, p in sorted(out, key=lambda o: -o[0])[:most]]


def read(answer):
    """[(what, box in thousandths)] from the model's answer; a cut-off answer keeps its complete items."""
    out = []
    for item in re.findall(r"\{[^{}]*\}", answer or ""):
        try:
            found = json.loads(item)
            x0, y0, x1, y1 = (min(1000.0, max(0.0, float(v))) for v in found["bbox_2d"])
        except (ValueError, KeyError, TypeError):
            continue
        if x1 - x0 >= 20 and y1 - y0 >= 20:
            out.append((str(found.get("what") or "").strip().lower(), (x0, y0, x1, y1)))
    return out[:6]


def figure_views(image, answer=None):
    """f: a colour blob alone. h: everything inside that blob's box. i: what is drawn inside a
    filled shape. g: a box the model named. m: the main blob inside it.
    n and o: the darkest and the lightest shape inside it."""
    a = np.asarray(image.convert("RGB"))
    scale = 256 / max(a.shape[:2])
    if scale > 1:
        a = np.asarray(image.convert("RGB").resize((max(1, round(a.shape[1] * scale)), max(1, round(a.shape[0] * scale))), Image.BICUBIC))
    height, width = a.shape[:2]
    bg, out = background(a), {}
    for i, ((x, y, w, h), alone) in enumerate(blobs(a, 6)):
        out[f"f{i}"] = alone
        inside = plain(Image.fromarray(a[y:y + h, x:x + w]), bg)
        if (np.asarray(inside)[..., 0] < 128).sum() > 1.15 * (np.asarray(alone)[..., 0] < 128).sum():
            out[f"h{i}"] = inside
    for i, part in enumerate(within_shapes(np.asarray(image.convert("RGB")))):
        out[f"i{i}"] = plain(part)
    for i, (_, (x0, y0, x1, y1)) in enumerate(read(answer)):
        margin = 0.03 * max(x1 - x0, y1 - y0)
        left, top = int(max(0, x0 - margin) * width / 1000), int(max(0, y0 - margin) * height / 1000)
        right, bottom = int(np.ceil(min(1000, x1 + margin) * width / 1000)), int(np.ceil(min(1000, y1 + margin) * height / 1000))
        part = a[top:bottom, left:right]
        if min(part.shape[:2]) >= 12:
            out[f"g{i}"] = plain(Image.fromarray(part), bg)
            by_colour = [alone for _, alone in blobs(part, 1, largest=1)]
            if by_colour:
                out[f"m{i}"] = by_colour[0]
            for kind, shape in zip("no", silhouettes(part)):
                out[f"{kind}{i}"] = shape
    return out


def _asked(key):
    image = Image.open(WORK / f"store/img/{key}.png").convert("RGB")
    scale = 512 / max(image.size)
    return image.resize(tuple(max(32, round(v * scale)) for v in image.size), Image.BICUBIC)


def find(limit=None):
    from vllm import LLM, SamplingParams
    keys = sorted(k for k in load("store/index.json") if not k.startswith("cmad"))
    keys = keys[::max(1, len(keys) // limit)] if limit else keys
    model = LLM(MODEL, max_model_len=2048, gpu_memory_utilization=0.92, limit_mm_per_prompt={"image": 1, "video": 0}, max_num_seqs=96)
    prompt = f"<|im_start|>user\n<|vision_start|><|image_pad|><|vision_end|>{QUESTION}<|im_end|>\n<|im_start|>assistant\n"
    out = old("vec/figures.json", {})
    keys = [k for k in keys if k not in out]
    for i in range(0, len(keys), 1000):
        batch = keys[i:i + 1000]
        answers = model.generate([{"prompt": prompt, "multi_modal_data": {"image": _asked(k)}} for k in batch], SamplingParams(temperature=0, max_tokens=260), use_tqdm=False)
        out.update((k, a.outputs[0].text) for k, a in zip(batch, answers))
        save("vec/figures.json", out)
        print(len(out), len(keys), flush=True)


def embed():
    import torch
    from sentence_transformers import SentenceTransformer
    rows = [(key, what) for key, answer in load("vec/figures.json").items() for what, _ in read(answer) if what]
    model = SentenceTransformer("google/embeddinggemma-2", device="cuda", model_kwargs={"dtype": torch.bfloat16})
    encode = lambda texts: np.asarray(model.encode(texts, batch_size=256, normalize_embeddings=True, show_progress_bar=False), np.float16)
    names = sorted({t.casefold() for t in load("store/texts.json")})  # typed names in small letters, as the figures are named
    np.savez(WORK / "vec/figure_words.npz", id=np.array([k for k, _ in rows]), what=np.array([w for _, w in rows]), v=encode([w for _, w in rows]),
             name=np.array(names), name_v=encode(names))


if __name__ == "__main__":
    find(int(sys.argv[2]) if len(sys.argv) > 2 else None) if sys.argv[1] == "find" else embed()
