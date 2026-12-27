"""Two small linear layers on top of a frozen picture model, trained in seconds on Brazilian (CMAD) marks outside the corpus.

safety  (head):  a refused logo and the earlier logo it was refused for should be close.
symbol  (head2): a logo with its words painted out and the same logo whole should be close, so a shared symbol still
                 counts under other words. Needs no labels.

Only the corpus's names are read here, to leave out every training mark that shares a name or a rare word with it.
"""
import collections
import re
from pathlib import Path

import numpy as np

from .common import CORPUS, SOURCES, WORK, fingerprint, jsonl, key


def _plain(text):
    return re.sub(r"[\W_]+", "", (text or "").casefold())


def _words(text, shortest):
    return set(re.findall(rf"\w{{{shortest},}}", (text or "").casefold()))


def training_marks(shortest):
    """CMAD marks with a picture that share no name and no rare word with any corpus mark, held-out part included."""
    marks = {m["id"]: m for m in jsonl(SOURCES["cmad"] / "marks.jsonl")}
    corpus = [m["text"] for part in ("open", "heldout") for m in jsonl(CORPUS / part / "marks.jsonl") if m.get("text")]
    names, common = {_plain(t) for t in corpus}, collections.Counter(w for m in marks.values() for w in _words(m["text"], shortest))
    words = {w for t in corpus for w in _words(t, shortest) if common[w] <= 15}
    return {i: key("cmad", i) for i, m in marks.items() if m.get("image") and _plain(m["text"]) not in names and not _words(m["text"], shortest) & words}


def _fit(batches, size, epochs, pull=0.02):
    import torch
    torch.manual_seed(0)
    w, s = torch.nn.Parameter(torch.eye(size)), torch.nn.Parameter(torch.tensor(3.0))
    opt = torch.optim.AdamW([{"params": [w], "lr": 3e-4}, {"params": [s], "lr": 1e-3}], weight_decay=0)
    unit = lambda x: torch.nn.functional.normalize(x @ w, dim=1)
    for _ in range(epochs):
        for a, b, others, hide in batches():
            a, b, y = unit(a), unit(b), torch.arange(len(a))
            same = (a @ b.T).masked_fill(hide, -9)
            left, right = [same], [same.T]
            if others is not None:
                z = unit(others)
                left, right = left + [a @ z.T], right + [b @ z.T]
            loss = sum(torch.nn.functional.cross_entropy(s.exp() * torch.cat(side, 1), y) for side in (left, right))
            loss = loss + pull * ((w - torch.eye(size)) ** 2).sum()  # stay close to the original model
            opt.zero_grad(), loss.backward(), opt.step()
    return w.detach().numpy()


def safety(vectors, data):
    import torch
    allowed = training_marks(3)
    pairs = [(allowed[p["client_id"]], allowed[p["application_id"]]) for p in jsonl(SOURCES["cmad"] / "pairs.jsonl")
             if p["label"] == 1 and p["client_id"] in allowed and p["application_id"] in allowed]
    pairs = [p for p in pairs if all((k, "full") in vectors.at for k in p)]
    pick = lambda keys: torch.tensor(vectors.v[[vectors.at[(k, "full")] for k in keys]])
    a, b, neutral = pick([p[0] for p in pairs]), pick([p[1] for p in pairs]), pick([m.image for m in data.neutral["I"]])
    client = torch.tensor(np.unique([p[0] for p in pairs], return_inverse=True)[1])  # one client's other refusals are not negatives

    def batches():
        for i in torch.randperm(len(pairs)).split(256):
            yield a[i], b[i], neutral[torch.randint(len(neutral), (1024,))], (client[i][:, None] == client[i][None]) & ~torch.eye(len(i), dtype=bool)
    print("safety net: refusal pairs", len(pairs))
    return _fit(batches, a.shape[1], 30)


def symbol(vectors, data):
    import torch
    keys = sorted(k for k in training_marks(2).values() if (k, "art") in vectors.at and (k, "full") in vectors.at)
    a, b = (torch.tensor(vectors.v[[vectors.at[(k, look)] for k in keys]]) for look in ("art", "full"))

    def batches():
        for i in torch.randperm(len(keys)).split(384):
            if len(i) >= 50:
                yield a[i], b[i], None, torch.zeros(len(i), len(i), dtype=bool)
    print("symbol: logos", len(keys))
    return _fit(batches, a.shape[1], 25)


def layer(kind, model, vectors, data):
    inputs = [Path(__file__), WORK / f"vec/{model}.npz", SOURCES["cmad"] / "marks.jsonl", SOURCES["cmad"] / "pairs.jsonl",
              SOURCES["w1"] / "marks.jsonl", *(CORPUS / part / "marks.jsonl" for part in ("open", "heldout"))]
    path = WORK / f"sc/{kind}_{model}_{fingerprint(*inputs)}.npy"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        np.save(path, {"safety": safety, "symbol": symbol}[kind](vectors, data))
    return np.load(path)
