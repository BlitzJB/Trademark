# Translations with fewer false flags

`translations.py` replaces `meaning: dictionary`, the noisiest alarm that a flag can rest on alone. Not switched on: it writes its own
results folder, which takes the place of the old alarm's rows.

- **Dictionary, stricter.** The same word list, but a meaning counts by how likely a shopper is to know it, and the score moves with how
  close a multilingual model finds the two names. The model can only confirm a dictionary match, never trip the alarm.
- **Gloss, new.** A language model writes what each name means in a few English words, once, without seeing any other name. Two names
  trip when those meanings match. Same or unknown goods only.
- **Fixed cut-offs.** The old alarm lowered its cut-off for a client with no close names in past journals, so that client's least bad
  translations tripped every week. This caused much of the noise.

## Results

Open corpus and journal 2292, 100 famous brands, after `flag_filter.py`, with the alarms as published on 27 December, 18:59 UTC, and
the filter's list of well-known marks on. Two sets of glosses were written independently for the test names; 523 of 854 are word for word the
same, and the second gives 3,147 flags and 59 alone.

| | Today | Dictionary alone | + Indian words | Glosses | Glosses + Indian words |
|---|---|---|---|---|---|
| Flags a week, 100 clients | 3,290 | 3,125 | 3,137 | 3,151 | 3,162 |
| Flags with a translation alarm | 304 | 103 | 123 | 142 | 161 |
| Flags resting on it alone | 206 | 37 | 48 | 63 | 73 |
| Real conflicts caught, first records | 726 of 741 | 726 | 726 | 726 | 726 |
| Real conflicts caught, corrected records | 733 of 741 | 733 | 733 | 733 | 733 |
| Constructed conflicts caught | 381 of 381 | 381 | 381 | 381 | 381 |

The whole load falls by 4 to 5%, because most flags come from other alarms.

## Indian words, without a language model

`build_indian_words.py` makes a list of Indian words in nine languages from free sources: about 2 million translated sentences a
language, and spellings people really use. Dictionaries give a word once; names use any form of it, and spell it many ways.
`--indian-words` adds the list. It can add trips, never take one away. A match that only this list shows needs 1.2 times the usual score.

270 pairs that were fixed before the first list was built, by the translation alarms alone on the same goods. They were scored once with a first
list (179), and again after a review removed sentences and two dictionaries for their licences. No setting changed in between, but the pairs are no longer unseen:

| | Today | Dictionary alone | + Indian words | Glosses | Glosses + Indian words |
|---|---|---|---|---|---|
| All | 141 of 270 | 132 | 182 | 179 | 205 |
| Hindi, Tamil, Bengali, from a public word list | 67 of 150 | 61 | 99 | 97 | 114 |
| Marathi, Telugu, Gujarati, Kannada, Malayalam, Punjabi, written by a model | 74 of 120 | 71 | 83 | 82 | 91 |
| Mismatched pairs that trip, of 72,630 | not measured | 208 | 271 | 318 | 376 |

**The free list finds as many Indian words as the language model, and the two find different ones.** It does not help with Portuguese, Spanish and the like:
there the glosses still catch more (60 of 64 real disputes, against 49). These are pairs of single words, not disputes. No speaker checked them.

The older 82 Indian pairs below go from 53 to 73 with the list, but some of them shaped its spelling rules, so that figure flatters it.

Translation pairs from outside the corpus, by the translation alarms alone, same goods:

| | Today | Dictionary alone | With glosses |
|---|---|---|---|
| Real disputes | 52 of 64 | 49 | 60 |
| Indian word pairs | 55 of 82 | 53 | 58 |
| Pairs built after the settings were fixed (9 real, 74 Indian) | 58 of 83 | 58 | 65 |

With every alarm and the filter, on the same goods and both ways round, a reviewer found:

| | Today | Dictionary alone | With glosses |
|---|---|---|---|
| 44 of the real disputes | 86 of 88 | 86 | 88 |
| Indian word pairs | 116 of 164 | 113 | 121, or 136 with the reviewer's own glosses |

**The noise falls because of the stricter dictionary; the glosses catch translations it misses.** Other alarms cover the real
disputes that the dictionary alone misses, but not all the Indian words, so it is a step on the way, not a full replacement. Totals of the first two rows were seen while the alarm was
built. The third was scored first at a same-goods cut-off of 0.55 (65 with glosses) and again at today's 0.50.

**The same-goods cut-off, 0.50,** was chosen on the open cases. REISOLAR / KING SUN (0.547) and VOE VIAGENS / FLY VISTOS (about 0.53) need it when
glosses are poor or missing. Against 0.55 it adds 48 flags a week for the 100 clients, before the filter.

## Missing glosses

A name the model skipped is not a name without meaning. If any name on either side has no gloss, today's alarm still counts for that pair,
beside the new one, so today's alarm must keep running. "-" is an answer: the name says nothing. If the model fails for a whole week, the
result is today's load and a little more (3,213 flags against 3,196, on the day's earlier results).

The model has to repeat each name. An answer under the wrong name is thrown away, and that name counts as missing. ELEPHANT / HAATHI goes along in
every list, and a run stops if either alarm misses it.

The results above include today's alarm where corpus names had no gloss (2,956 of 10,605 names, mostly pairs that test spelling or sound).
Without that help the new alarms still keep all 726 and 381, and lose one harmless near miss.

`--no-glosses` is for running without a language model on purpose. It does not bring today's alarm back.

## Running it

For the Indian words, add `--indian-words indian-words.tsv` to the last command below (8 GB of memory). A ready list is in the project files, under
`eval/meaning-alarms/indian-words/`, with the word pairs learned from the sentences; how to build it is in `build_indian_words.py`.

Install first: `wordfreq`, `nltk` with WordNet, and what `filing_alarms.py` needs. Without the first two, `tests/test_translations.py`
is skipped, not failed. Run it after `filing_alarms` and `same_goods`, and before `flag_filter`.

    python -m evals.translations --dictionary foreign-words.tsv --today RESULTS --models DIR --corpus DIR --week SUITE --classes FILE...
        --clients FILE... --readings FILE... --list-missing DIR
    # give the model alarm_data/gloss_prompt.txt and DIR/journal-names.txt; its answers go to ANSWERS.txt
    python -m evals.translations (the same) --glosses DIR/journal-names.txt=ANSWERS.txt CLIENT_GLOSSES.tsv --out OUT

Then leave `meaning: dictionary` and `same goods, meaning: dictionary` out of RESULTS and put OUT beside it. `flag_filter.py` counts the two
translation alarms as one kind of evidence.

## Cost, and what is not known

- About 8,300 names a journal need a gloss, once each. Estimate: well under $1 a journal with Claude Haiku 5.5 at $0.10 per million tokens
  in and $0.50 out (December 2026), before the 50% batch discount. Not measured on the API: the test glosses came from a Claude subscription.
  Nothing here calls the model; that step is still by hand.
- It is a new outside dependency, and every applied-for name is sent to it. Those names are already public. A list of client names is not: it
  shows who the clients are. `--list-missing` puts them in a file of their own, `client-names.txt`. Don't send it to an outside provider;
  write those glosses at intake, as lines of name TAB gloss.
- Known losses against today: PATTHAR / KAL on the same goods; TREE / MARA and LAMP LIGHT / DEEPAK JYOT on unrelated goods.
- The test glosses came from instructions that did not ask for the name back. In review, Claude Haiku repeated all 292 names correctly.
- No speaker of the Indian languages has checked the glosses.
- Names of famous brands cause many of the flags that remain: TATA means "goodbye", and nobody reads it so. Recording at intake
  what a client's name means to its buyers would fix this.

Word meanings: Wiktionary contributors, CC BY-SA 4.0. Indian words: NLLB mined bitext, ODC-BY 1.0; Aksharantar, AI4Bharat, CC BY 4.0 and CC0.
All allow commercial use with credit. CC BY-SA also asks that a list made from it be shared under the same terms if it is given to others.
NLLB binds its user to the terms of each original source, so only sentences from Common Crawl and ParaCrawl are used: XL-Sum forbids commercial
use, and the terms of others are unclear. The owners of the crawled pages never gave a licence, and learning word pairs from their text is a
question for a lawyer before the product ships. Two free dictionaries, Alar and Olam, are left out because the ODbL may ask to share the whole
list once its results are shown to others. Leaving all this out cost no catches on the 270 pairs.
