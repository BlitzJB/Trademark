"""Is the client's device printed on someone else's pack? Matches small details (SIFT points) that keep their arrangement.

A picture model sees a pack as a pack, and a small device on it is lost. This finds the very same drawing at any size, place
or turn, also mirrored or with light and dark swapped, and needs no box and no GPU. It rarely sees a device that was drawn again.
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


def turns(device):
    """The device's details as they are, with light and dark swapped, mirrored, and both. Only reorders the saved numbers: swapping
    light and dark turns every detail half round, mirroring flips its rows and runs its directions the other way."""
    def swapped(at, what):
        return at, what.reshape(-1, 4, 4, 8)[:, ::-1, ::-1].reshape(-1, 128)

    def mirrored(at, what):
        return at * np.float16([-1, 1]), what.reshape(-1, 4, 4, 8)[:, ::-1][..., [0, 7, 6, 5, 4, 3, 2, 1]].reshape(-1, 128)
    return [device, swapped(*device), mirrored(*device), mirrored(*swapped(*device))]


def shared(device, pack):
    """How many details of the device sit in the pack in the same arrangement, plus their share of the device's details.
    Unknown when either picture has too few details to tell."""
    (p, d), (q, e) = device, pack
    if len(p) < 6 or len(q) < 6:
        return np.nan
    s = (d.astype(np.float32) / 255) @ (e.astype(np.float32) / 255).T
    rows, nearest = np.arange(len(s)), s.argmax(1)
    first = s[rows, nearest].copy()
    s[rows, nearest] = -1
    clear = 1 - first < 0.72 * (1 - s.max(1))  # clearly closer than the second best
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
    """Best of the four turns, for the client's device on their pack and for their device on the client's pack."""
    device, pack, others = job
    cv2.setNumThreads(1)
    mine, out = turns(device), []
    for their_device, their_pack in others:
        out.append((max((shared(t, their_pack) for t in mine), default=np.nan) if their_pack else np.nan,
                    max((shared(t, pack) for t in turns(their_device)), default=np.nan) if pack else np.nan))
    return out


class DetailsCheck:
    """An absolute count, so it is not measured against neutral likenesses. Marks without a busy picture on either side have none.

    A logo of words only has no drawing, so its letters are the device, and letters turn up on every pack. Logos with a drawing
    therefore also have a check, and so a cut-off, of their own."""

    def __init__(self, drawn):
        self.store, self.drawn, self.tables = Details(), drawn, {}

    def table(self, clients, applications):
        """Two scores for every pair: the client's device on their pack, and their device on the client's pack."""
        key = tuple(m.id for m in clients), tuple(m.id for m in applications)
        if key not in self.tables:
            out, store = np.full((len(clients), len(applications), 2), np.nan, np.float32), self.store
            packs = [j for j, m in enumerate(applications) if m.image in store.pack]
            both = lambda m: (store.device[m.image], store.pack.get(m.image))
            chunks = lambda js, n=100: [js[i:i + n] for i in range(0, len(js), n)]
            jobs = [(i, js) for i, m in enumerate(clients) for js in chunks(list(range(len(applications))) if m.image in store.pack else packs)]
            with ProcessPoolExecutor(initializer=threadpool_limits, initargs=(1,)) as pool:  # else every worker wants all the cores
                work = ((*both(clients[i]), [both(applications[j]) for j in js]) for i, js in jobs)
                for start in range(0, len(jobs), 200):
                    some = jobs[start:start + 200]
                    for (i, js), row in zip(some, pool.map(_row, [next(work) for _ in some], chunksize=4)):
                        out[i, js] = row
            self.tables[key] = out
        return self.tables[key]

    def check(self, drawings_only):
        def f(clients, applications):
            table = self.table(clients, applications)
            if drawings_only:
                ours, theirs = (np.array([m.image in self.drawn for m in marks]) for marks in (clients, applications))
                table = np.stack([np.where(ours[:, None], table[..., 0], np.nan), np.where(theirs[None], table[..., 1], np.nan)], -1)
            return np.fmax(table[..., 0], table[..., 1])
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
