"""Turn every look of every picture into a vector, and every typed name where the model reads text. Wants a GPU.

    python -m evals.visual_alarms.embed MODEL [--plain | --figures | --windows]      writes WORK/vec/MODEL[_plain|_figures|_windows].npz and MODEL_text.npz

Pictures and names that already have vectors are skipped. MODEL is one of the names below. --plain embeds the plain-style whole logo and its pieces instead;
--figures embeds every figure on its own (run `figures find` first). --windows embeds overlapping squares of packs and other busy pictures.
"""
import argparse
import multiprocessing as mp
import os
from concurrent.futures import ProcessPoolExecutor

import cv2
import numpy as np
from PIL import Image

from .common import WORK, load
from .describe import busy, lettering as word_boxes
from .figures import figure_views, read
from .views import PARTS, TURNED, plain_views, square, views, windows

CLIP = {"peb": ("PE-Core-B-16", "meta", 224), "pel": ("PE-Core-L-14-336", "meta", 336),
        "so384": ("ViT-SO400M-16-SigLIP2-384", "webli", 384), "pebig": ("PE-Core-bigG-14-448", "meta", 448)}
IMAGE_ONLY = {"dinol": ("vit_large_patch16_dinov3.lvd1689m", 256)}
UNIVERSAL = {"qwen2b": ("Qwen/Qwen3-VL-Embedding-2B", 384), "qwen8b": ("Qwen/Qwen3-VL-Embedding-8B", 384), "gemma": ("google/embeddinggemma-2", 384)}
PROMPTS = {"raw": "{}", "logo": "a logo with the word {}", "pic": "a logo with a picture of {}"}
ALL = ["full"] + TURNED + PARTS


def wanted(model, key):
    if key.startswith("rend") or model in UNIVERSAL or model == "pebig":
        return ["full"]
    if key.startswith("cmad"):
        return ["full", "art"]
    return [v for v in ALL if v not in ("gray", "r90", "r270", "inv")] if model in IMAGE_ONLY else ALL


def extend(path, new):
    """Add rows to a saved file of vectors, or start one."""
    if path.exists():
        saved = np.load(path)
        new = {k: np.concatenate([saved[k], v]) for k, v in new.items()}
    np.savez(path, **new)


def looks_of(job):
    key, boxes, looks, size, figures = job
    image = Image.open(WORK / f"store/img/{key}.png").convert("RGB")
    found = figure_views(image, figures) if looks == "figures" else windows(image) if looks == "windows" else plain_views(image, boxes) if looks == "plain" else views(image, boxes, looks)
    return [(key, name, square(v).resize((size, size), Image.BICUBIC)) for name, v in found.items()]


def unit(x):
    return x / x.norm(dim=-1, keepdim=True)


def encoder(model, device):
    """Returns (pictures -> vectors, texts -> vectors or None)."""
    import torch
    half = torch.float16 if device == "cuda" and model not in IMAGE_ONLY else torch.float32  # DINOv3 overflows in float16
    if model in UNIVERSAL:
        from sentence_transformers import SentenceTransformer
        net = SentenceTransformer(UNIVERSAL[model][0], device=device, model_kwargs={"dtype": torch.bfloat16 if device == "cuda" else torch.float32})
        encode = lambda x: np.asarray(net.encode(x, batch_size=32, normalize_embeddings=True, show_progress_bar=False))
        return encode, encode
    if model in CLIP:
        import open_clip
        name, weights, _ = CLIP[model]
        net, _, prepare = open_clip.create_model_and_transforms(name, pretrained=weights)
        net, tokens = net.eval().to(device, half), open_clip.get_tokenizer(name)
        mean, std, image = prepare.transforms[-1].mean, prepare.transforms[-1].std, net.encode_image
    else:
        import timm
        net = timm.create_model(IMAGE_ONLY[model][0], pretrained=True, num_classes=0).eval().to(device)
        config = timm.data.resolve_model_data_config(net)
        mean, std, image = config["mean"], config["std"], net
    mean, std = (torch.tensor(v, device=device)[None, :, None, None] for v in (mean, std))

    @torch.inference_mode()
    def pictures(batch):
        x = torch.from_numpy(np.stack([np.asarray(p) for p in batch])).to(device).permute(0, 3, 1, 2).float() / 255
        with torch.autocast("cuda", torch.bfloat16, enabled=device == "cuda" and model in IMAGE_ONLY):
            y = image(((x - mean) / std).to(half))
        return unit(y.float()).cpu().numpy()

    @torch.inference_mode()
    def texts(batch):
        return unit(net.encode_text(tokens(batch).to(device)).float()).cpu().numpy()

    return pictures, texts if model in CLIP else None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("model", choices=[*CLIP, *IMAGE_ONLY, *UNIVERSAL])
    ap.add_argument("--plain", action="store_true")
    ap.add_argument("--figures", action="store_true")
    ap.add_argument("--windows", action="store_true")
    args = ap.parse_args()
    lettering, keys = word_boxes(), sorted(load("store/index.json"))
    kind = "plain" if args.plain else "figures" if args.figures else "windows" if args.windows else ""
    if kind:
        keys = [k for k in keys if not k.startswith("cmad")]
    elif args.model in IMAGE_ONLY or args.model in UNIVERSAL:  # drawn names and training pictures are not needed
        keys = [k for k in keys if not k.startswith("cmad")]
    else:
        styles = (0, 1) if args.model in ("pel", "so384") else (0,)
        keys = [k for k in keys if len(styles) == 2 or not k.startswith("cmad")]
        keys += [f"rend{s}__{i}" for s in styles for i in range(len(load("store/drawn_names.json")))]
    answers = load("vec/figures.json") if args.figures or args.windows else {}
    if args.windows:
        said = load("vec/describe.json")
        keys = [k for k in keys if busy(said[k], read(answers[k]))]
    size = {**{k: v[2] for k, v in CLIP.items()}, **{k: v[1] for k, v in {**IMAGE_ONLY, **UNIVERSAL}.items()}}[args.model]
    jobs = [(k, lettering.get(k, [[]])[0], kind or wanted(args.model, k), size, answers.get(k)) for k in keys]

    path, text_path = WORK / f"vec/{args.model}{'_' + kind if kind else ''}.npz", WORK / f"vec/{args.model}_text.npz"
    done = set(np.load(path)["id"]) if path.exists() else set()
    jobs = [j for j in jobs if j[0] not in done]
    cv2.setNumThreads(1)
    pool = ProcessPoolExecutor(min(24, os.cpu_count() or 4), mp_context=mp.get_context("fork"))
    list(pool.map(looks_of, jobs[:48]))  # start the workers before the GPU is touched
    import torch
    pictures, texts = encoder(args.model, "cuda" if torch.cuda.is_available() else "cpu")
    ids, looks, vectors, waiting, step = [], [], [], [], 64 if args.model in UNIVERSAL or args.model == "pebig" else 256

    def flush(batch):
        y = pictures([p for _, _, p in batch])
        assert np.isfinite(y).all(), "the model returned broken numbers"
        ids.extend(b[0] for b in batch), looks.extend(b[1] for b in batch), vectors.append(y.astype(np.float16))

    for start in range(0, len(jobs), 512):
        for found in pool.map(looks_of, jobs[start:start + 512], chunksize=8):
            waiting += found
        while len(waiting) >= step:
            flush(waiting[:step])
            waiting = waiting[step:]
        print(args.model, start, len(jobs), len(ids), flush=True)
    if waiting:
        flush(waiting)
    (WORK / "vec").mkdir(exist_ok=True)
    if vectors:
        extend(path, {"id": np.array(ids), "view": np.array(looks), "v": np.concatenate(vectors)})
    known = set(np.load(text_path)["id"]) if text_path.exists() else set()
    names = [n for n in load("store/texts.json") if n not in known]
    if texts and names and not kind:
        out = {tag: np.concatenate([texts([p.format(n) for n in names[i:i + 256]]) for i in range(0, len(names), 256)]).astype(np.float16)
               for tag, p in PROMPTS.items()}
        extend(text_path, {"id": np.array(names), **out})


if __name__ == "__main__":
    main()
