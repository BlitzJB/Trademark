"""Matchers the harness can score, and the naive baselines.

A matcher has a name and scores(clients, applications), which takes two lists
of Mark and returns a float array of shape (clients, applications). Higher
means more alike; the scale is the matcher's own. NaN means "cannot score this
pair", for example an image matcher given a word mark, and such a pair is never
flagged. Wrap a ready-made search index with SearchAdapter instead.
"""
import re
import unicodedata
from pathlib import Path

import numpy as np

_CONFUSABLE_MARKS = re.compile("[\u0300-\u036f]")


def normalise(text):
    """Casefold, drop Latin accents, and turn punctuation into spaces."""
    text = _CONFUSABLE_MARKS.sub("", unicodedata.normalize("NFKD", text or ""))
    text = unicodedata.normalize("NFC", text).casefold().replace("&", " and ")
    return " ".join("".join(c if c.isalnum() or unicodedata.category(c).startswith("M") else " "
                            for c in text).split())


def compact(text):
    return normalise(text).replace(" ", "")


class TextMatcher:
    """Compares names. Marks without a name cannot be scored."""

    def __init__(self, name, key, compare):
        self.name, self.key, self.compare = name, key, compare

    def scores(self, clients, applications):
        left = [self.key(m.text) for m in clients]
        right = [self.key(m.text) for m in applications]
        result = np.asarray(self.compare(left, right), dtype=np.float32)
        result[[not k for k in left], :] = np.nan
        result[:, [not k for k in right]] = np.nan
        return result


def _rapidfuzz(scorer):
    def compare(left, right):
        from rapidfuzz.process import cdist
        return cdist(left, right, scorer=scorer, workers=-1, dtype=np.float32)
    return compare


def _exact(left, right):
    return np.asarray(left, dtype=object)[:, None] == np.asarray(right, dtype=object)[None, :]


def _trigram_cosine(left, right):
    from sklearn.feature_extraction.text import TfidfVectorizer
    vectorizer = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 3), lowercase=False, dtype=np.float32)
    # The rarity of a trigram is learnt from the applications being searched.
    apps = vectorizer.fit_transform(right)
    return (vectorizer.transform(left) @ apps.T).toarray()


def phonetic_key(text):
    import jellyfish
    return " ".join(filter(None, (jellyfish.metaphone(word) for word in normalise(text).split()))).replace(" ", "")


def text_baselines():
    from rapidfuzz import fuzz
    from rapidfuzz.distance import JaroWinkler
    return [
        TextMatcher("exact name", compact, _exact),
        TextMatcher("edit distance", compact, _rapidfuzz(fuzz.ratio)),
        TextMatcher("jaro-winkler", compact, _rapidfuzz(JaroWinkler.normalized_similarity)),
        TextMatcher("best substring", compact, _rapidfuzz(fuzz.partial_ratio)),
        TextMatcher("shared words", normalise, _rapidfuzz(fuzz.token_set_ratio)),
        TextMatcher("trigram tf-idf", normalise, _trigram_cosine),
        TextMatcher("sounds alike", phonetic_key, _rapidfuzz(fuzz.ratio)),
    ]


class ImageMatcher:
    """Cosine similarity of image embeddings, cached on disk per image.

    embed takes a list of paths and returns one unit vector per path.
    """

    def __init__(self, name, embed, cache_dir):
        self.name, self.embed = name, embed
        self.cache = Path(cache_dir) / (re.sub(r"\W+", "-", name) + ".npz")
        self.vectors = {}
        if self.cache.exists():
            with np.load(self.cache) as saved:
                self.vectors = dict(zip(saved["keys"].tolist(), saved["vectors"]))

    def _vectors(self, marks):
        # Keyed by suite folder and file, so a cache can serve every suite.
        paths = {"/".join(m.image_path.parts[-3:]): m.image_path for m in marks if m.image_path}
        todo = [k for k in paths if k not in self.vectors]
        if todo:
            self.vectors.update(zip(todo, self.embed([paths[k] for k in todo])))
            self.cache.parent.mkdir(parents=True, exist_ok=True)
            np.savez(self.cache, keys=np.array(list(self.vectors)), vectors=np.stack(list(self.vectors.values())))
        size = len(next(iter(self.vectors.values()))) if self.vectors else 1
        blank = np.full(size, np.nan, dtype=np.float32)
        return np.stack([self.vectors["/".join(m.image_path.parts[-3:])] if m.image_path else blank for m in marks])

    def scores(self, clients, applications):
        left, right = self._vectors(clients), self._vectors(applications)
        result = np.nan_to_num(left) @ np.nan_to_num(right).T
        result[np.isnan(left[:, 0]), :] = np.nan
        result[:, np.isnan(right[:, 0])] = np.nan
        return result


def open_image(path):
    """The image on white, since logos are often transparent."""
    from PIL import Image
    with Image.open(path) as image:
        image = image.convert("RGBA")
        white = Image.new("RGBA", image.size, "white")
        return Image.alpha_composite(white, image).convert("RGB")


def embed_phash(paths):
    """64-bit perceptual hash as a +-1 vector, so the dot product is 1 - 2 x Hamming/64."""
    import imagehash
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor() as pool:
        bits = np.stack(list(pool.map(lambda p: imagehash.phash(open_image(p)).hash.ravel(), paths)))
    return np.where(bits, 0.125, -0.125).astype(np.float32)


def embed_clip(paths, model_name="ViT-B-32", weights="laion2b_s34b_b79k", batch=64):
    import open_clip
    import torch
    model, _, preprocess = open_clip.create_model_and_transforms(model_name, pretrained=weights)
    model.eval()
    loader = torch.utils.data.DataLoader(
        paths, batch_size=batch, num_workers=2,
        collate_fn=lambda items: torch.stack([preprocess(open_image(p)) for p in items]))
    vectors = []
    # Full precision on purpose: bfloat16 moved cosines by up to 0.12.
    with torch.inference_mode():
        for done, images in enumerate(loader):
            features = model.encode_image(images)
            vectors.append((features / features.norm(dim=-1, keepdim=True)).numpy())
            if done % 50 == 0:
                print(f"  {model_name}: {done * batch}/{len(paths)} images", flush=True)
    return np.concatenate(vectors).astype(np.float32)


def image_baselines(cache_dir):
    return [ImageMatcher("perceptual hash", embed_phash, cache_dir),
            ImageMatcher("CLIP ViT-B/32", embed_clip, cache_dir)]


class AnyOf:
    """Flags a pair if any of its matchers would, on a common scale.

    Each matcher's scores are replaced by how rare they are among all pairs of
    a calibration suite, so a score only one pair in 10,000 reaches counts the
    same whichever matcher gave it. No labels are used.
    """

    def __init__(self, name, matchers, sample=2_000_000):
        self.name, self.matchers, self.sample = name, matchers, sample
        self.background = {}

    def calibrate(self, clients, applications):
        rng = np.random.default_rng(0)
        for matcher in self.matchers:
            scores = matcher.scores(clients, applications).ravel()
            scores = scores[~np.isnan(scores)]
            if len(scores) > self.sample:
                scores = rng.choice(scores, self.sample, replace=False)
            self.background[matcher.name] = np.sort(scores)
        return self

    def scores(self, clients, applications):
        best = np.full((len(clients), len(applications)), np.nan, dtype=np.float32)
        for matcher in self.matchers:
            reference = self.background.get(matcher.name)
            if reference is None:
                raise RuntimeError(f"{self.name} needs calibrate() first")
            if not len(reference):
                continue
            scores = matcher.scores(clients, applications)
            at_least = len(reference) - np.searchsorted(reference, scores, side="left")
            rarity = -np.log10((at_least + 1) / (len(reference) + 1)).astype(np.float32)
            rarity[np.isnan(scores)] = np.nan
            best = np.fmax(best, rarity)
        return best


class SearchAdapter:
    """Lets the harness score an index with fit(names) and search(name, k).

    search returns [(position in names, score), ...]. A name it does not
    return counts as never flagged, so k should be generous.
    """

    def __init__(self, name, index, k=1000):
        self.name, self.index, self.k = name, index, k

    def scores(self, clients, applications):
        result = np.full((len(clients), len(applications)), np.nan, dtype=np.float32)
        named = [i for i, m in enumerate(applications) if m.text]
        self.index.fit([applications[i].text for i in named])
        for row, client in enumerate(clients):
            if client.text:
                for position, score in self.index.search(client.text, self.k):
                    result[row, named[position]] = score
        return result
