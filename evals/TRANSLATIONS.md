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

Open corpus and journal 2292, 100 famous brands, after `flag_filter.py`. Two sets of glosses were written independently for the
test names; 523 of 854 are word for word the same.

| | Today | Glosses, set 1 | Set 2 | No glosses at all |
|---|---|---|---|---|
| Flags a week, 100 clients | 3,196 | 3,058 | 3,054 | 3,213 |
| Flags with a translation alarm | 293 | 135 | 130 | 332 |
| Flags resting on it alone | 196 | 55 | 51 | 208 |
| Real conflicts caught, first records | 726 of 741 | 726 | 726 | 726 |
| Real conflicts caught, corrected records | 733 of 741 | 733 | 733 | 733 |
| Constructed conflicts caught | 381 of 381 | 381 | 381 | 381 |

With the visual alarms published later the same day, a separate rerun gave 3,240 flags before, and 3,103 and 3,099 after, at the same recall.

The whole load falls by only 4%, because most flags come from other alarms.

Translation pairs that were not used to choose anything, all alarms together: 65 of 83 caught, against 58 today. This was measured
once, at a same-goods cut-off of 0.55. It is now 0.50, chosen on the open cases so that either set of glosses keeps all 726. Looser
can only catch more.

## Missing glosses

A name the model skipped is not a name without meaning. If any name on either side has no gloss, today's alarm still counts for that pair,
beside the new one. "-" is an answer: the name says nothing. A run stops if today's results or the glosses are not where they should be.

This means today's alarm must keep running. It also means that the results above include the old alarm where corpus names had no gloss
(2,956 of 10,605 names, mostly pairs that test spelling or sound). Without that help the new alarms still keep all 726 and 381, and lose one
harmless near miss.

## Running it

Install first: `wordfreq`, `nltk` with WordNet, and what `filing_alarms.py` needs. Without the first two, `tests/test_translations.py`
is skipped, not failed. Run it after `filing_alarms` and `same_goods`, and before `flag_filter`.

    python -m evals.translations --dictionary foreign-words.tsv --today RESULTS --models DIR --corpus DIR --week SUITE --classes FILE...
        --clients FILE... --readings FILE... --list-missing NAMES.txt
    # give the model alarm_data/gloss_prompt.txt and NAMES.txt; its answers go to ANSWERS.txt
    python -m evals.translations (the same) --glosses NAMES.txt=ANSWERS.txt --out OUT

Then leave `meaning: dictionary` and `same goods, meaning: dictionary` out of RESULTS and put OUT beside it. `flag_filter.py` counts the two
translation alarms as one kind of evidence.

## Cost, and what is not known

- About 8,300 names a journal need a gloss, once each. Estimate: well under $1 a journal with Claude Haiku 5.5 at $0.10 per million tokens
  in and $0.50 out (December 2026), before the 50% batch discount. Not measured on the API: the test glosses came from a Claude subscription.
  Nothing here calls the model; that step is still by hand.
- It is a new outside dependency, and every applied-for name is sent to it. The names are already public.
- No speaker of the Indian languages has checked the glosses.
- Names of famous brands cause many of the flags that remain: TATA means "goodbye", and nobody reads it so. Recording at intake
  what a client's name means to its buyers would fix this.

Word meanings: Wiktionary contributors, CC BY-SA 4.0.
