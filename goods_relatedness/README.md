# Goods and services relatedness

Scores how related two marks' goods and services are, from 0 to 1, including
across Nice classes. It is separate from the matching app in this repository.

Use it to **rank** matches, never to drop them. In Brazilian refusals, 16% of
the conflicting marks were in a different class from the refused one.

```python
from goods_relatedness import GoodsRelatedness, combine

scorer = GoodsRelatedness()                        # downloads a 130 MB model once
related = scorer.scores(clients, applications)     # clients x applications
ranking = combine(name_scores, related)            # name_scores also 0 to 1
```

A mark is any object with `classes` (Nice class numbers) and `goods` (text).
Multi-class filings can use `Class 9: ... Class 42: ...` in `goods`. Missing
goods and classes score 0.5, which moves a match neither up nor down.

Needs `numpy` and `model2vec`. It runs on a CPU: 1,000 client marks against
the 5,898 applications of journal 2291 took 2 seconds.

## How it scores

- **Goods wording:** the text is split into items, each item is turned into a
  vector by [potion-base-32M](https://huggingface.co/minishlab/potion-base-32M)
  (MIT), and the averages are compared. This does most of the work.
- **Class relations:** `data/class_relations.json` combines the UK
  cross-search list, the US coordinated classes, and how often Indian
  applicants file in both classes. It matters most when goods text is missing.
- **Calibration:** `data/calibration.json` turns both into one 0-1 score. It
  was fitted on half of the US board cases.

## Results

US Trademark Trial and Appeal Board, the half of the cases not used for
fitting: 2,228 upheld conflicts, each hidden among 2,622 applications.

| Ranking | Conflict in top 1 | top 10 | top 100 | top 300 |
|---|---|---|---|---|
| Spelling only | 67.7% | 90.2% | 93.8% | 94.7% |
| Spelling + 0.5 x relatedness | 81.0% | 93.2% | 98.2% | 99.3% |

Relatedness alone puts 94.8% of the conflicts in the top 20% of the pool, and
88.0% of the 117 conflicts known to be in different classes.

Class relations alone, on 17,136 Brazilian refusals that were not used to build
them: reviewing the closest 20% of a week's India applications finds 89.1% of
all conflicts, but only 32.1% of the ones in different classes.

Limits:

- There are no labelled Indian conflicts yet, so none of this is measured on
  Indian decisions. The goods calibration comes from US wording.
- The spelling score is a simple baseline. A better name matcher may gain less.
- The 0.5 weight was the best of six tried on the reported cases. Weights from
  0.25 to 0.75 gave similar results.

## Rebuilding

`python -m goods_relatedness.build_class_relations --help` rebuilds the class
data, and `python -m goods_relatedness.evaluate --help` refits the calibration
or repeats the measurements.

## Sources

- UK Intellectual Property Office,
  [Trade mark cross search list](https://www.gov.uk/government/publications/searching-for-similar-trade-mark-goodsservices-in-other-classes/trade-mark-cross-search-list).
  Contains public sector information licensed under the
  [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/).
- USPTO, [coordinated classes](https://www.uspto.gov/trademarks/search/using-coordinated-classes-your-federal-trademark-search).
- India co-filing: 24,191 applications in the saved files of journals 2285 and
  2289 to 2292. Only class-level totals are stored here.
- [TTAB pairs](https://huggingface.co/datasets/kevintheo-ai/ttab-2d-confusion)
  (CC0), for fitting and testing.
- [CMAD](https://doi.org/10.5281/zenodo.10608109) (CC BY 4.0), for testing only.
