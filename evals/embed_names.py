"""Embed every name in some suites, for SavedVectors in name_matchers.py.

    python -m evals.embed_names OUT_DIR MODEL SUITE_DIR [SUITE_DIR ...] [--prompt TEXT]

MODEL is a sentence-transformers name or folder. Writes OUT_DIR/names.json and
OUT_DIR/<model>.npy. All models in one folder must cover the same suites. bfloat16
moved cosines by at most 0.005 on these text models, and is about three times faster.
"""
import argparse
import json
from pathlib import Path

import numpy as np

from .name_matchers import embedding_key
from .suite import Suite


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("out", type=Path)
    parser.add_argument("model")
    parser.add_argument("suites", type=Path, nargs="+")
    parser.add_argument("--prompt", default="")
    args = parser.parse_args()
    names = sorted({embedding_key(m.text) for s in args.suites for m in Suite.load(s).marks.values() if m.text})
    listed = args.out / "names.json"
    if listed.exists() and json.loads(listed.read_text(encoding="utf-8")) != names:
        parser.error(f"{listed} holds a different list of names: use another folder")

    import torch
    from sentence_transformers import SentenceTransformer
    model = SentenceTransformer(args.model, device="cpu", model_kwargs={"dtype": torch.bfloat16})
    vectors = model.encode([args.prompt + n for n in names], batch_size=128, show_progress_bar=True,
                           convert_to_tensor=True).float().numpy()
    vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)
    args.out.mkdir(parents=True, exist_ok=True)
    listed.write_text(json.dumps(names, ensure_ascii=False), encoding="utf-8")
    np.save(args.out / f"{Path(args.model).name}.npy", vectors.astype(np.float16))


if __name__ == "__main__":
    main()
