"""A small name matcher trained on known conflicts.

Every name becomes a bag of letter runs, pronunciation runs and lookalike-letter
runs, each run with its own learned vector. Training pulls names in conflict
together and pushes the other names in the batch away. Made-up misspellings of
real names are mixed in, because there are few labelled conflicts.

Train only on pairs that are not used to measure anything.
"""
import random
import zlib

import numpy as np

from .matchers import normalise
from .name_matchers import NameMatcher, Pronouncer, folded, framed

BUCKETS, SIZE = 1 << 17, 384
VOWELS = "aeiou"
SWAPS = [("c", "k"), ("k", "c"), ("s", "z"), ("z", "s"), ("ph", "f"), ("f", "ph"), ("i", "y"), ("y", "i"), ("ee", "i"),
         ("i", "ee"), ("oo", "u"), ("u", "oo"), ("ks", "x"), ("x", "ks"), ("v", "w"), ("w", "v"), ("w", "vv"),
         ("o", "0"), ("m", "rn"), ("l", "i"), ("t", "th"), ("d", "dh"), ("a", "aa"), ("q", "k")]
EXTRAS = ("india", "foods", "plus", "gold", "group", "care", "tech", "pro", "royal", "new", "sri", "global", "star")


def _runs(text, low, high):
    return [text[i:i + n] for n in range(low, high + 1) for i in range(len(text) - n + 1)]


class Learned(NameMatcher):
    def __init__(self, name="trained on conflicts", seed=0):
        super().__init__(name)
        self.pronounce, self.seed, self.model = Pronouncer("en-us"), seed, None
        self.kept = {}

    def _features(self, name):
        if name not in self.kept:
            runs = ["s" + r for r in _runs(framed(name), 2, 4)]
            for word in normalise(name).split():
                runs += ["w" + r for r in _runs(f" {word} ", 2, 4)] + ["W" + word]
            for sound in self.pronounce(name).split():
                runs += ["p" + r for r in _runs(f" {sound} ", 1, 3)]
            runs += ["l" + r for r in _runs(folded(name), 2, 3)]
            self.kept[name] = np.unique([zlib.crc32(r.encode()) % BUCKETS for r in runs] or [0])
        return self.kept[name]

    def _embed(self, names):
        import torch
        features = [self._features(n) for n in names]
        starts = np.cumsum([0] + [len(f) for f in features[:-1]])
        ids = torch.from_numpy(np.concatenate(features))
        vectors = self.model["runs"](ids, torch.from_numpy(starts),
                                     per_sample_weights=self.model["weight"](ids)[:, 0].exp())
        return torch.nn.functional.normalize(vectors, dim=1)

    def train(self, pairs, names, steps=1500, batch=512, invented=0.5):
        """pairs: [(name, conflicting name)]. names: real names, for the made-up pairs and the rarity of runs."""
        import torch
        torch.manual_seed(self.seed)
        rng = random.Random(self.seed)
        seen = np.ones(BUCKETS, dtype=np.float32)
        for name in names:
            seen[self._features(name)] += 1
        rarity = np.log((len(names) + 1) / seen) / np.log(len(names) + 1)
        self.model = torch.nn.ModuleDict({
            "runs": torch.nn.EmbeddingBag(BUCKETS, SIZE, mode="sum", sparse=True), "weight": torch.nn.Embedding(BUCKETS, 1, sparse=True)})
        # Starts out as an ordinary rarity-weighted comparison of runs, then learns from there.
        self.model["weight"].weight.data[:, 0] = torch.from_numpy(np.log(np.maximum(rarity, 0.05)))
        optimiser = torch.optim.SparseAdam(list(self.model.parameters()), lr=0.01)
        for step in range(steps):
            chosen = rng.sample(pairs, min(len(pairs), int(batch * (1 - invented))))
            chosen += [(n, invent(n, rng)) for n in rng.sample(names, batch - len(chosen))]
            left, right = self._embed([a for a, _ in chosen]), self._embed([b for _, b in chosen])
            alike = left @ right.T * 20
            target = torch.arange(len(chosen))
            loss = (torch.nn.functional.cross_entropy(alike, target) + torch.nn.functional.cross_entropy(alike.T, target)) / 2
            optimiser.zero_grad()
            loss.backward()
            optimiser.step()
            if step % 250 == 0:
                print(f"  step {step}: loss {loss.item():.3f}", flush=True)
            if len(self.kept) > 300_000:
                self.kept.clear()
        return self

    def _vectors(self, names):
        import torch
        with torch.inference_mode():
            return np.concatenate([self._embed(names[i:i + 2048]).numpy() for i in range(0, len(names), 2048)])

    def fit(self, names):
        self.right = self._vectors(names)

    def compare(self, names):
        return self._vectors(names) @ self.right.T


def invent(name, rng):
    """A made-up lookalike of a name."""
    words = normalise(name).split() or ["x"]
    for _ in range(rng.choice((1, 1, 2, 3))):
        i = rng.randrange(len(words))
        word, change = words[i], rng.randrange(7)
        at = rng.randrange(len(word))
        if change == 0:
            fits = [(a, b) for a, b in SWAPS if a in word]
            if fits:
                words[i] = word.replace(*rng.choice(fits), 1)
        elif change == 1 and word[at] in VOWELS:
            words[i] = word[:at] + rng.choice(VOWELS) + word[at + 1:]
        elif change == 2 and len(word) > 3:
            words[i] = word[:at] + word[at + 1:]
        elif change == 3:
            words[i] = word[:at] + word[at] + word[at:]
        elif change == 4:
            words.insert(rng.choice((0, len(words))), rng.choice(EXTRAS))
        elif change == 5 and len(words) > 1:
            if rng.random() < 0.5:
                words.pop(i)
            else:
                words[i - 1:i + 1] = ["".join(words[i - 1:i + 1])] if i else words[:1]
        elif change == 6 and len(word) > 5:
            words[i] = word[:-2] + rng.choice(("a", "o", "ex", "ia", "on", "y", "um", "in"))
    return " ".join(words) or name


class Tuned(NameMatcher):
    """Saved embeddings turned by one linear map that was trained on known conflicts."""

    def __init__(self, name, encode, seed=0):
        super().__init__(name)
        self.encode, self.seed, self.map = encode, seed, None

    def train(self, pairs, names, steps=400, batch=1024, others=4096, rate=1e-3, hold=0.1):
        """hold pulls the map towards leaving the embeddings as they are, since there are few conflicts."""
        import torch
        torch.manual_seed(self.seed)
        rng = np.random.default_rng(self.seed)
        left = torch.from_numpy(self.encode([a for a, _ in pairs])[0])
        right = torch.from_numpy(self.encode([b for _, b in pairs])[0])
        crowd = torch.from_numpy(self.encode(names)[0])
        same = torch.eye(left.shape[1])
        turn = torch.nn.Parameter(same.clone())
        optimiser = torch.optim.Adam([turn], lr=rate)
        unit = torch.nn.functional.normalize
        for _ in range(steps):
            chosen = rng.choice(len(pairs), min(batch, len(pairs)), replace=False)
            a, b = unit(left[chosen] @ turn, dim=1), unit(right[chosen] @ turn, dim=1)
            c = unit(crowd[rng.integers(0, len(crowd), others)] @ turn, dim=1)
            alike = torch.cat([a @ b.T, a @ c.T], dim=1) * 30
            loss = torch.nn.functional.cross_entropy(alike, torch.arange(len(chosen))) + hold * ((turn - same) ** 2).sum()
            optimiser.zero_grad()
            loss.backward()
            optimiser.step()
        self.map = turn.detach().numpy()
        return self

    def _vectors(self, names):
        vectors = self.encode(names)[0] @ self.map
        return vectors / np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-6)

    def fit(self, names):
        self.right = self._vectors(names)

    def compare(self, names):
        return self._vectors(names) @ self.right.T
