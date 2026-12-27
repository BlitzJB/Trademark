"""Have a vision model say what is drawn, then turn those words into vectors. Wants a GPU.

    python -m evals.visual_alarms.describe write     needs vllm, about 15 minutes on an A5000; writes WORK/vec/describe.json
    python -m evals.visual_alarms.describe embed     needs sentence-transformers; writes WORK/vec/desc.npz
"""
import json
import re
import sys

import numpy as np
from PIL import Image

from .common import WORK, load, old, save

MODEL = "Qwen/Qwen3-VL-8B-Instruct-FP8"
FIELDS = ("text", "picture", "subject", "pose", "colours", "type")
QUESTION = """Look at this trademark picture. Answer with one line of JSON and nothing else:
{"text": "all words exactly as written, keep odd spellings, empty if none", "picture": "the drawing apart from the words, in at most 12 plain words, empty if words only", "subject": "the one main thing drawn, 1 to 3 words, e.g. elephant, crown, bottle, abstract swirl, empty if words only", "pose": "how it is drawn or arranged, at most 8 words", "colours": "main colours, at most 4", "type": "word only | symbol only | symbol and words | pack or label | product photo"}"""


def small(key):
    image = Image.open(WORK / f"store/img/{key}.png").convert("RGB")
    scale = 384 / max(image.size)
    image = image.resize((max(32, round(image.width * scale)), max(32, round(image.height * scale))), Image.BICUBIC)
    if max(image.size) > 20 * min(image.size):
        canvas = Image.new("RGB", (384, 64), "white")
        canvas.paste(image.resize((384, 32)))
        return canvas
    return image


def write():
    from vllm import LLM, SamplingParams
    keys = sorted(k for k in load("store/index.json") if not k.startswith("cmad"))
    model = LLM(MODEL, max_model_len=2048, gpu_memory_utilization=0.92, limit_mm_per_prompt={"image": 1, "video": 0}, max_num_seqs=96)
    prompt = f"<|im_start|>user\n<|vision_start|><|image_pad|><|vision_end|>{QUESTION}<|im_end|>\n<|im_start|>assistant\n"
    out = old("vec/describe.json", {})
    keys = [k for k in keys if k not in out]
    for i in range(0, len(keys), 1000):
        batch = keys[i:i + 1000]
        answers = model.generate([{"prompt": prompt, "multi_modal_data": {"image": small(k)}} for k in batch], SamplingParams(temperature=0, max_tokens=500), use_tqdm=False)
        out.update((k, a.outputs[0].text) for k, a in zip(batch, answers))
        save("vec/describe.json", out)
        print(len(out), len(keys), flush=True)


def read(answer):
    match = re.search(r"\{.*\}", answer, re.S)
    try:
        found = json.loads(match.group(0))
    except (AttributeError, ValueError):
        found = {f: (re.search(rf'"{f}"\s*:\s*"([^"]*)', answer) or ["", ""])[1] for f in FIELDS}
    clean = {f: str(found.get(f) or "").strip() for f in FIELDS}
    return {f: "" if v.lower() in ("empty", "none", "n/a") else v for f, v in clean.items()}


def lettering():
    """The word finder's boxes, words and confidence for each picture. It reads letters in half of all wordless symbols (a wave
    as 水, a ring as O), so its boxes are dropped where the vision model reads no text; else the symbol would be painted out."""
    out, said = load("store/lettering.json"), load("vec/describe.json")
    return {k: [[], [], []] if v[0] and k in said and len(read(said[k])["text"]) < 2 else v for k, v in out.items()}


def busy(answer, figures):
    """Is this a pack, a label, a photo, or a logo with many figures? answer and figures are the two answers of the vision model.
    An answer without a type was cut off because the picture is full of text, and those are packs too."""
    kind = read(answer)["type"]
    return not kind or bool(re.search("pack|label|photo", kind)) or len(figures) >= 6


def embed():
    import torch
    from sentence_transformers import SentenceTransformer
    said = {k: read(v) for k, v in load("vec/describe.json").items()}
    keys = [k for k, v in said.items() if v["subject"] or v["picture"]]
    words = {"subj": [said[k]["subject"] or said[k]["picture"] for k in keys],
             "pic": [f"{said[k]['picture']}. {said[k]['pose']}".strip(". ") for k in keys], "names": load("store/texts.json")}
    out = {"id": np.array(keys)}
    for tag, name in (("qwen2b", "Qwen/Qwen3-VL-Embedding-2B"), ("gemma", "google/embeddinggemma-2")):
        model = SentenceTransformer(name, device="cuda", model_kwargs={"dtype": torch.bfloat16})
        for field, texts in words.items():
            out[f"{tag}_{field}"] = np.asarray(model.encode(texts, batch_size=256, normalize_embeddings=True, show_progress_bar=False), np.float16)
    np.savez(WORK / "vec/desc.npz", **out)


if __name__ == "__main__":
    {"write": write, "embed": embed}[sys.argv[1]]()
