# Matching names across Indian scripts, spellings and translations

Finds applications whose name sounds like, or means the same as, a client's mark:
DHANLAXMI / தனலட்சுமி, Laxmi / Lakshmi, MAYUR / PEACOCK. It is separate from the
app's own text scorer and needs only `numpy` and `rapidfuzz`; no model or network.

    from indic_matching import IndicNameMatcher
    matcher = IndicNameMatcher().fit(application_names)
    matcher.search("MAYUR", k=50)    # [(index, score), ...]
    matcher.scores(client_names)     # clients x applications, NaN where a side has no words

## How it works

1. `sounds.py` turns each word into sound keys, whatever its script. Nine Indian
   scripts are covered: Devanagari, Bengali, Gurmukhi, Gujarati, Odia, Tamil,
   Telugu, Kannada and Malayalam. Urdu script is not.
2. A dictionary (75,844 words from Wiktionary) links words that share an English
   meaning, including Indian words typed in Latin letters.
3. `matcher.py` compares names word by word, giving rare words more weight, and
   also as one run-together string.

## Results, 26 Dec 2026

Share of true matches found in the first 10 and first 50 results for each client
name. Each search pool is 7,772 distinct typed marks from India journals
2289-2292 plus all the true matches in that test. The two baselines use
rapidfuzz `WRatio`.

| Test | Pairs | anyascii + spelling (10 / 50) | IndicXlit + spelling (10 / 50) | This matcher (10 / 50) |
|---|---|---|---|---|
| Indian and foreign names, 9 languages (Aksharantar test split) | 2,160 | 64% / 79% | 84% / 91% | 98% / 99% |
| Company and brand names (Wikidata labels) | 1,881 | 51% / 70% | 72% / 85% | 93% / 95% |
| Hand-written translations (from PR 2) | 48 | 25% / 42% | 25% / 40% | 77% / 88% |

Of eight mark pairs from Indian court cases, seven were in the first 50. The miss
is Fruit Salt / Falaxar.

- The first two rows were held out from tuning, except that one Tamil spelling rule
  was added after their first run, prompted by a court case. They did not move. The hand-written pairs and
  the court cases were, so read those as optimistic.
- Every pool holds Indian-script names only as true matches, and far fewer than a
  full register would.
- Some Wikidata labels are not the same name at all (Mercedes-Benz Group is
  labelled Daimler), so 100% is not reachable there.
- Adding IndicXlit's spellings (MIT licence, 124 MB, needs PyTorch) as extra keys
  raised the first row from 98% to 99% in the first 10 and the second from 93% to 94%.
  It is not included here.

## Limits

- English synonyms (LUNAR / MOON) are only linked when an Indian word happens to
  carry both meanings.
- Coined or multi-word translations are mostly missed.
- It needs text. None of the 22,274 applications read from journals 2289-2292 has a mark
  typed in an Indian script; those marks appear only as images, so
  their text has to be read from the logo first.

## Data

`data/` is rebuilt by `python -m indic_matching.build_data`. `lexicon.tsv.gz` is
derived from Wiktionary through https://kaikki.org and stays under CC BY-SA 4.0.
`english_sounds.tsv.gz` is derived from the CMU Pronouncing Dictionary (BSD).
