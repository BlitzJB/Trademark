"""Picture alarms added after reading the filings behind the conflicts no alarm caught (evals/FILINGS.md).

  logo: name, pictured        the application's drawing shows what the client's name names. A court stopped CHETTINAD oil
                              because its label showed Hanuman, the client's name and device.
  logo: inside a shape        a drawing inside a filled shape, cut out and compared on its own (the PUMA cat on a yellow disc).
  logo: same figurative code  both marks carry the same rare Vienna code, the code offices give to what a logo shows.

    python -m evals.filing_picture_alarms --strictness 0.5 --out DIR      the first alarm; needs WORK from evals.visual_alarms
"""
import argparse
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

RARE_CODE = 0.005                         # a code on more than this share of marks says little
LETTERING_CODES = ("27.", "28.", "29.")   # lettering, inscriptions and colours, not things drawn
DRAWN = ["art", "sym0", "sym1", "sym2"]   # looks without words, so that a name spelled out does not count


def same_code(ours, theirs, share):
    """1 when the two sets of codes have a rare one in common. share: how often each code is used, from 0 to 1."""
    common = [c for c in set(ours) & set(theirs) if not c.startswith(LETTERING_CODES)]
    return max((1.0 for c in common if share.get(c, 0) <= RARE_CODE), default=0.0)


def inside(image, most=3):
    """The picture inside each filled shape of a logo, largest first. What lies outside the shape is painted in its colour."""
    a = np.asarray(image.convert("RGB"))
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


def pictured_check(vectors):
    """The client's typed name, read as "a logo with a picture of NAME", against an application's drawings."""
    from .visual_alarms.scores import best
    return lambda clients, applications: best(*vectors.typed(clients, "pic"), len(clients), *vectors.looks(applications, DRAWN), len(applications))


def main():
    from .visual_alarms.alarms import write
    from .visual_alarms.common import WORK
    from .visual_alarms.scores import Data, Vectors, cutoff, everything
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--part", choices=["open", "heldout"], default="open")
    parser.add_argument("--strictness", type=float, default=0.5)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    data, pairs, week = Data(args.part), {}, {}
    for model in ("pel", "so384"):
        vectors = Vectors(model, data)
        vectors.texts["pic"] = np.load(WORK / f"vec/{model}_text.npz")["pic"].astype(np.float32)
        scores = everything(data, pictured_check(vectors), ["TI"])
        at = cutoff(scores["cal"]["TI"], args.strictness)
        for pair, (_, score) in scores["pair"].items():
            pairs[pair] = max(pairs.get(pair, -99), score - at)
        table, clients, applications = scores["week"]["TI"]
        for i, j in zip(*(table > at).nonzero()):
            key = clients[i], applications[j]
            week[key] = max(week.get(key, -99), float(table[i, j]) - at)
    name = "logo: name, pictured"
    write(args.out / "pairs.csv", ["pair_id", "alarm", "tripped", "score"], [(p, name, int(v > 0), round(v, 3)) for p, v in sorted(pairs.items())])
    write(args.out / "week.csv", ["client_id", "application_id", "alarm", "score"], [(c, a, name, round(v, 3)) for (c, a), v in sorted(week.items())])


if __name__ == "__main__":
    main()
