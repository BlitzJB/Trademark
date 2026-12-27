# Fewer false flags at the same recall

`flag_filter.py` runs once after all alarms and drops flags that nothing but a chance likeness supports. No alarm or cut-off changes.

| Open corpus, journal 2292, 100 famous brands | Before | After |
|---|---|---|
| Flags per client a week | 48.4 | 29.7 |
| Middle client | 43 | 26 |
| Clients with typed names only | 37.5 | 22.1 |
| Real conflicts caught, first records | 726 of 741 | 726 of 741 |
| Real conflicts caught, corrected records | 733 of 741 | 733 of 741 |
| Constructed conflicts caught | 381 of 381 | 381 of 381 |
| Harmless near misses flagged | 146 of 253 | 130 of 253 |

2,534 of the week's flags had been read one by one before the filter was written. It drops 686 of them, all judged false, and
keeps all 64 that were not.

## The rules, and what each removes

| Rule | Flags a client a week | Why |
|---|---|---|
| Unrelated goods need two kinds of alarm | 12.3 | A faint likeness matters when buyers could meet both marks. Related classes come from the UK cross-search list and the US coordinated classes, not from our cases. |
| Small print: a likeness with only a second line of the application's logo needs two kinds | 3.6 | Mostly slogans and trade words |
| "Weak signs together" with a single kind of sign | 1.4 | Nothing came together |
| Shared common words (INDIA, PHARMA, INSTITUTE) | 1.0 | Nobody owns them. Words with a picture of their own, such as STAR or TIGER, are not on the list. |
| Four or more words read off the client's own pack need two kinds | 0.5 | The likeness is with "natural trace minerals", not with TATA |

These always pass alone: a copied picture, the same name read in both logos, the same short code, and any flag where a goods class is unknown.

## Checked on conflicts nobody tuned on

2,406 refusals and board decisions from Brazil and the US (test side of `cmad` and `ttab`, no name from the open corpus), 1,306 of
them across classes, and the review thread's 222 real and 293 invented pairs. Name and filing alarms only, as most have no picture.

- Of the 2,864 that trip an alarm, the filter drops none. That includes all 168 in unrelated classes.
- Had none of the 1,306 cross-class pairs been on the lists of related classes, 30 would have been dropped. 20 of those are one dispute
  (MELISSA / MELLIZOS). So the lists matter, and a class that is not on them is the filter's main risk.
- Had every likeness been in small print, 73 of 2,864 would have been dropped, 29 of them among the 515 outside pairs, mostly translations.

## Tried and not taken

- Dropping "weak signs together". It was alone in 5.3 flags a client a week (3.1 after this filter), and none of 100 we read was real, but it alone catches 7 of
  the 2,921 outside conflicts (FERTUM / FOR SOIL FERTILIZERS, CHATORI / CHIKU). A higher cut-off loses some of them as well.
- Dropping flags that rest on one name alarm on related goods. That loses real conflicts, GUARANÁ JESUS / GZUS among them.
- Asking for two families of alarm, not two kinds, on unrelated goods. It loses VARA / AVARA.

## Limits

- The rules came from reading flags of this one week and these 100 brands. The saving may be smaller elsewhere.
- The outside conflicts are mostly foreign. Of the 202 Indian real cases, 74 have a class missing and pass the goods rule for that reason.
  If every missing class in the open corpus were unrelated, it would lose two real cases (SUKKI / NATURALSUQ and OCB / OOBERG) and two
  constructed ones.
- Weak likenesses across unrelated classes, such as a translation, are now dropped. No known conflict is of that kind, but a very famous
  mark could make such a claim.
- Two of 106 built test packs with a copied symbol trip only "logo: picture idea in words", which therefore also passes alone.
- The list of common words was written by hand and has few Indian words.

    python -m evals.flag_filter RESULTS OUT --corpus DIR --week SUITE_DIR --classes FILE... --clients FILE...

Class lists: UK Intellectual Property Office, Trade mark cross search list, public sector information under the Open Government Licence
v3.0; USPTO coordinated classes. Links are in `alarm_data/related_classes.json`.
