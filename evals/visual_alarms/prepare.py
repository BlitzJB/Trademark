"""Copy the pictures, find their lettering, draw the typed names, and list who is compared with whom.

    VISUAL_WORK=work python -m evals.visual_alarms.prepare        # about 15 minutes on 4 cores

Run it again after marks are added: only the new ones are done.

Needs rapidocr. Fonts for Indian scripts go in WORK/fonts/<Script>.ttf (Noto Sans <Script> Bold).
"""
import random
import re
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import Pool

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from ..matchers import open_image
from .common import CORPUS, SCRIPTS, SOURCES, WORK, jsonl, key, load, old, save

PLAIN_FONTS = ["/usr/share/fonts/truetype/freefont/FreeSansBold.ttf", "/usr/share/fonts/truetype/freefont/FreeSerif.ttf"]
CJK_FONT = "/usr/share/fonts/opentype/unifont/unifont_jp.otf"


def shrink(job):
    name, path = job
    image = open_image(path)
    scale = 512 / max(image.size)
    if scale < 1:
        image = image.resize((max(1, round(image.width * scale)), max(1, round(image.height * scale))), Image.BICUBIC)
    image.save(WORK / f"store/img/{name}.png")


def start_reader():
    global reader
    from rapidocr import RapidOCR
    reader = RapidOCR(params={"EngineConfig.onnxruntime.intra_op_num_threads": 1, "EngineConfig.onnxruntime.inter_op_num_threads": 1,
                              "Global.log_level": "critical", "Det.limit_type": "max", "Det.limit_side_len": 544})


def find_lettering(name):
    """Boxes, words and confidence. A box only counts if something can be read in it, or symbols would be taken for words."""
    import cv2
    image = cv2.imread(str(WORK / f"store/img/{name}.png"))
    margin, scale = 24, max(1, 448 / max(image.shape[:2]))
    background = np.median(np.concatenate([image[0], image[-1], image[:, 0], image[:, -1]]), 0)
    big = cv2.resize(image, None, fx=scale, fy=scale) if scale > 1 else image
    big = cv2.copyMakeBorder(big, margin, margin, margin, margin, cv2.BORDER_CONSTANT, value=[float(v) for v in background])
    result = reader(big, use_det=True, use_cls=False, use_rec=True)
    boxes = [] if result.boxes is None else [((np.array(b) - margin) / scale).round(1).tolist() for b in result.boxes]
    return name, [boxes, list(result.txts or []), [round(float(s), 3) for s in (result.scores or [])]]


def font_for(text, style, size=72):
    for low, high, script in SCRIPTS:
        if any(low <= ord(c) <= high for c in text):
            return ImageFont.truetype(str(WORK / f"fonts/{script}.ttf"), size)
    if any(0x2E80 <= ord(c) <= 0x9FFF or 0xAC00 <= ord(c) <= 0xD7FF for c in text):
        return ImageFont.truetype(CJK_FONT, size)
    return ImageFont.truetype(PLAIN_FONTS[style], size)


def wrap(text):
    width = max(10, int((len(text) * 2.2) ** 0.5 * 1.3))
    lines, line = [], ""
    for word in text.split():
        if line and len(line) + 1 + len(word) > width:
            lines.append(line)
            line = word
        else:
            line = f"{line} {word}".strip()
    return "\n".join(lines + [line])


def draw_name(job):
    """A typed name as a plain picture, so it can be compared by eye with a logo or another name."""
    number, text, style = job
    text = wrap(re.sub(r"\s+", " ", text)[:120])
    font = font_for(text, style)
    x0, y0, x1, y1 = ImageDraw.Draw(Image.new("RGB", (4, 4))).multiline_textbbox((0, 0), text, font=font, align="center")
    image = Image.new("RGB", (int(x1 - x0) + 30, int(y1 - y0) + 30), "white")
    ImageDraw.Draw(image).multiline_text((15 - x0, 15 - y0), text, font=font, fill="black", align="center")
    if max(image.size) > 512:
        scale = 512 / max(image.size)
        image = image.resize((max(8, int(image.width * scale)), max(8, int(image.height * scale))), Image.BICUBIC)
    image.save(WORK / f"store/img/rend{style}__{number}.png")


def roles(index):
    """Which pictures act as clients: the test pairs, the watch list, and 500 neutral ones from journal 2291 for setting cut-offs."""
    out = {}
    for part, source in (("open", "open"), ("heldout", "held")):
        marks, pairs = {m["id"]: m for m in jsonl(CORPUS / part / "marks.jsonl")}, jsonl(CORPUS / part / "pairs.jsonl")
        for side in ("client", "application"):
            out[f"{part}_{side}s"] = sorted({key(source, p[f"{side}_id"]) for p in pairs if marks[p[f"{side}_id"]]["image"]})
        out[part + "_bg"] = {m["id"]: key(source, m["image"].split("/")[-1][:-4])
                             for m in jsonl(CORPUS / f"background/clients-{part}.jsonl") if m["image"]}
    out["w1"], out["w2"] = ([k for k in index if k.startswith(s)] for s in ("w1__", "w2__"))
    random.seed(5)
    out["cal"] = sorted(random.sample(out["w1"], 500))
    return out


def main():
    (WORK / "store/img").mkdir(parents=True, exist_ok=True)
    marks = {s: jsonl(folder / "marks.jsonl") for s, folder in SOURCES.items()}
    index = {key(s, m["id"]): str(SOURCES[s] / m["image"]) for s, ms in marks.items() for m in ms if m.get("image")}
    with ProcessPoolExecutor() as pool:
        list(pool.map(shrink, [(k, p) for k, p in index.items() if not (WORK / f"store/img/{k}.png").exists()], chunksize=64))
    save("store/index.json", index)
    save("store/roles.json", roles(index))
    watch = [m for part in ("open", "heldout") for m in jsonl(CORPUS / f"background/clients-{part}.jsonl")]
    typed = {m["text"] for m in watch + [m for s in ("open", "held", "w1", "w2") for m in marks[s]] if (m.get("text") or "").strip()}
    # a drawn name is known by its place in this list, so new names go at the end
    drawn, texts = old("store/drawn_names.json", []), old("store/texts.json", [])
    new = sorted(typed - set(drawn))
    everything = typed | {m["text"] for m in marks["cmad"] if m.get("image") and m.get("text")}
    save("store/drawn_names.json", drawn + new)
    save("store/texts.json", texts + sorted(everything - set(texts)))
    with ProcessPoolExecutor() as pool:
        list(pool.map(draw_name, [(i, t, s) for i, t in enumerate(new, len(drawn)) for s in (0, 1)], chunksize=100))
    lettering = old("store/lettering.json", {})
    with Pool(initializer=start_reader) as pool:
        lettering.update(pool.imap_unordered(find_lettering, [k for k in index if k not in lettering], chunksize=16))
    save("store/lettering.json", lettering)


if __name__ == "__main__":
    main()
