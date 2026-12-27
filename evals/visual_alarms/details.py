"""Is the client's device printed on someone else's pack? Matches small details (SIFT points) that keep their arrangement.

A picture model sees a pack as a pack, and a small device on it is lost. This finds the very same drawing at any size, place
or turn of up to a few degrees, and needs no box and no GPU. It cannot see a device that was drawn again by hand.
Only packs and other busy pictures are searched, for a device of either mark.

    python -m evals.visual_alarms.details      writes WORK/vec/details.npz, about 5 minutes on 4 cores
"""
from concurrent.futures import ProcessPoolExecutor

import cv2
import numpy as np
from PIL import Image
from threadpoolctl import threadpool_limits

from .common import WORK, load
from .describe import busy, lettering
from .figures import read
from .views import views

DEVICE, PACK = 400, 2500  # points kept


def points(image, most):
    """Places and descriptors of the clearest details of a picture."""
    a = np.asarray(image.convert("RGB"))
    scale = max(1, 640 / max(a.shape[:2]))
    if scale > 1:
        a = cv2.resize(a, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    found, d = cv2.SIFT_create(most, contrastThreshold=0.02).detectAndCompute(cv2.cvtColor(a, cv2.COLOR_RGB2GRAY), None)
    if d is None or len(found) < 6:
        return np.zeros((0, 2), np.float16), np.zeros((0, 128), np.uint8)
    return np.float16([p.pt for p in found[:most]]), np.uint8(np.round(255 * np.sqrt(d[:most] / (d[:most].sum(1, keepdims=True) + 1e-6))))


def shared(device, pack):
    """How many details of the device sit in the pack in the same arrangement, plus their share of the device's details."""
    (p, d), (q, e) = device, pack
    if len(p) < 6 or len(q) < 6:
        return 0.0
    s = (d.astype(np.float32) / 255) @ (e.astype(np.float32) / 255).T
    rows, two = np.arange(len(s)), np.argpartition(-s, 1, axis=1)[:, :2]
    x, y = s[rows, two[:, 0]], s[rows, two[:, 1]]
    nearest = np.where(x >= y, two[:, 0], two[:, 1])
    clear = 1 - np.maximum(x, y) < 0.72 * (1 - np.minimum(x, y))  # clearly closer than the second best
    if clear.sum() < 5:
        return 0.0
    p, q = p[clear].astype(np.float32), q[nearest[clear]].astype(np.float32)
    cv2.setRNGSeed(0)
    move, fits = cv2.estimateAffinePartial2D(p, q, ransacReprojThreshold=6, maxIters=500)
    if move is None or not 0.05 < np.hypot(move[0, 0], move[1, 0]) < 3:
        return 0.0
    fits = fits.ravel() > 0
    n = min(len(set(map(tuple, (side[fits] // 4).astype(int)))) for side in (p, q))  # many matches on one spot count once
    return n + n / (len(d) + 1)


def _both(job):
    key, boxes, pack = job
    cv2.setNumThreads(1)
    image = Image.open(WORK / f"store/img/{key}.png").convert("RGB")
    looks = views(image, boxes, ["full", "art"])
    return points(looks.get("art", looks["full"]), DEVICE), points(image, PACK) if pack else None


class Details:
    def __init__(self):
        z = np.load(WORK / "vec/details.npz")
        parts = lambda name: {k: (p, d) for k, p, d in zip(z[f"{name}_id"], *(np.split(z[f"{name}_{f}"], np.cumsum(z[f"{name}_n"])[:-1]) for f in ("at", "what")))}
        self.device, self.pack = parts("device"), parts("pack")


def _row(job):
    device, pack, others = job
    cv2.setNumThreads(1)
    out = []
    for their_device, their_pack in others:
        tries = [shared(device, their_pack)] if their_pack else []
        out.append(max(tries + ([shared(their_device, pack)] if pack else []), default=np.nan))
    return out


def details_check():
    """An absolute count, so it is not measured against neutral likenesses. Marks without a busy picture on either side have none."""
    store = Details()

    def f(clients, applications):
        out = np.full((len(clients), len(applications)), np.nan, np.float32)
        packs = [j for j, m in enumerate(applications) if m.image in store.pack]
        both = lambda m: (store.device[m.image], store.pack.get(m.image))
        chunks = lambda js, n=200: [js[i:i + n] for i in range(0, len(js), n)]
        jobs = [(i, js) for i, m in enumerate(clients) for js in chunks(list(range(len(applications))) if m.image in store.pack else packs)]
        with ProcessPoolExecutor(initializer=threadpool_limits, initargs=(1,)) as pool:  # else every worker wants all the cores
            work = ((*both(clients[i]), [both(applications[j]) for j in js]) for i, js in jobs)
            for start in range(0, len(jobs), 200):
                some = jobs[start:start + 200]
                for (i, js), row in zip(some, pool.map(_row, [next(work) for _ in some], chunksize=4)):
                    out[i, js] = row
        return out
    f.absolute = True
    return f


def main():
    boxes, said, figures = lettering(), load("vec/describe.json"), load("vec/figures.json")
    keys = sorted(k for k in load("store/index.json") if not k.startswith("cmad"))
    with ProcessPoolExecutor() as pool:
        found = list(pool.map(_both, [(k, boxes[k][0], busy(said[k], read(figures[k]))) for k in keys], chunksize=32))
    out = {}
    for name, some in (("device", [(k, f[0]) for k, f in zip(keys, found)]), ("pack", [(k, f[1]) for k, f in zip(keys, found) if f[1] is not None])):
        out |= {f"{name}_id": np.array([k for k, _ in some]), f"{name}_n": np.array([len(p) for _, (p, _) in some]),
                f"{name}_at": np.concatenate([p for _, (p, _) in some]), f"{name}_what": np.concatenate([d for _, (_, d) in some])}
    np.savez_compressed(WORK / "vec/details.npz", **out)


if __name__ == "__main__":
    main()
