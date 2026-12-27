"""Does part of the client's logo sit anywhere inside the application? Compares small tiles of the two pictures. Wants a GPU.

    python -m evals.visual_alarms.tiles dinol|pel        writes WORK/vec/patch_MODEL.npz, about 10 minutes on an A5000

fwd: average best match of every client tile; top: of its best 30%; rev: of every application tile.
"""
import sys

import cv2
import numpy as np
import torch
from PIL import Image

from .common import WORK, load
from .describe import lettering as word_boxes
from .views import background, square, views

GRID, INK = 16, 0.04


def main(model):
    device = "cuda" if torch.cuda.is_available() else "cpu"
    half = torch.float16 if device == "cuda" else torch.float32
    lettering, r = word_boxes(), load("store/roles.json")
    clients = list(dict.fromkeys(r["open_clients"] + list(r["open_bg"].values()) + r["heldout_clients"] + list(r["heldout_bg"].values()) + r["cal"]))
    applications = list(dict.fromkeys(r["w1"] + r["w2"] + r["open_applications"] + r["heldout_applications"]))
    if model == "dinol":
        import timm
        size, net = 256, timm.create_model("vit_large_patch16_dinov3.lvd1689m", pretrained=True, num_classes=0).eval().to(device)
        mean, std = (0.485, 0.456, 0.406), (0.229, 0.224, 0.225)
    else:
        import open_clip
        clip, _, prepare = open_clip.create_model_and_transforms("PE-Core-L-14-336", pretrained="meta")
        size, net = 336, clip.visual.eval().to(device, half).trunk
        mean, std = prepare.transforms[-1].mean, prepare.transforms[-1].std
    mean, std = (torch.tensor(v, device=device)[None, :, None, None] for v in (mean, std))

    def picture(key, no_words):
        looks = views(Image.open(WORK / f"store/img/{key}.png").convert("RGB"), lettering[key][0], ["full", "art"])
        a = np.asarray(square(looks.get("art", looks["full"]) if no_words else looks["full"]).resize((size, size), Image.BICUBIC)).copy()
        ink = (np.abs(a.astype(int) - background(a)).max(2) > 30).astype(np.float32)
        return a, cv2.resize(ink, (GRID, GRID), interpolation=cv2.INTER_AREA) > INK

    @torch.inference_mode()
    def tiles(keys, no_words, flip=False):
        out, inked = [], []
        for i in range(0, len(keys), 128):
            pairs = [picture(k, no_words) for k in keys[i:i + 128]]
            x, ink = np.stack([p[0] for p in pairs]), np.stack([p[1] for p in pairs])
            if flip:
                x, ink = x[:, :, ::-1].copy(), ink[:, :, ::-1].copy()
            x = (torch.from_numpy(x).to(device).permute(0, 3, 1, 2).float() / 255 - mean) / std
            with torch.autocast("cuda", torch.bfloat16, enabled=device == "cuda" and model == "dinol"):
                y = net.forward_features(x if model == "dinol" else x.to(half))[:, getattr(net, "num_prefix_tokens", 1):]
            y, n = y.float(), int(y.shape[1] ** 0.5)
            if n != GRID:
                y = torch.nn.functional.adaptive_avg_pool2d(y.transpose(1, 2).reshape(len(y), -1, n, n), GRID).flatten(2).transpose(1, 2)
            assert torch.isfinite(y).all()
            out.append(y.to(torch.float16)), inked.append(torch.from_numpy(ink.reshape(len(ink), -1)).to(device))
        return torch.cat(out), torch.cat(inked)

    result = {}
    for no_words in (True, False):
        theirs, their_ink = tiles(applications, no_words)
        shared = theirs[:2000].float().mean((0, 1), keepdim=True)  # what every tile has in common
        unit = lambda t: torch.nn.functional.normalize(t.float() - shared, dim=-1).to(half)
        for i in range(0, len(theirs), 500):
            theirs[i:i + 500] = unit(theirs[i:i + 500]).to(theirs.dtype)
        for flip in ((False, True) if no_words else (False,)):
            ours, our_ink = tiles(clients, no_words, flip)
            ours = unit(ours)
            score = {k: np.zeros((len(clients), len(applications)), np.float16) for k in ("fwd", "rev", "top")}
            with torch.inference_mode():
                for i in range(len(clients)):
                    mine = ours[i][our_ink[i]] if our_ink[i].any() else ours[i]
                    for j in range(0, len(applications), 2048):
                        ink = their_ink[j:j + 2048]
                        s = torch.matmul(theirs[j:j + 2048].to(half), mine.T).float().masked_fill(~ink[:, :, None], -1)
                        best, k = s.max(1).values, min(len(mine), max(4, int(0.3 * len(mine))))
                        score["fwd"][i, j:j + 2048] = best.mean(1).cpu()
                        score["top"][i, j:j + 2048] = best.topk(k, 1).values.mean(1).cpu()
                        score["rev"][i, j:j + 2048] = ((s.max(2).values * ink).sum(1) / ink.sum(1).clamp(min=1)).cpu()
            result.update({f"{'art' if no_words else 'full'}{'_flip' if flip else ''}_{k}": v for k, v in score.items()})
    (WORK / "vec").mkdir(exist_ok=True)
    np.savez(WORK / f"vec/patch_{model}.npz", C=np.array(clients), A=np.array(applications), **result)


if __name__ == "__main__":
    main(sys.argv[1])
