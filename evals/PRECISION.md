# Fewer false flags at the same recall

`flag_filter.py` runs once after all alarms and drops flags that nothing but a chance likeness supports. No alarm or cut-off changes.

| Open corpus, journal 2292, 100 famous brands | Before | After |
|---|---|---|
| Flags per client a week | 48.3 | 31.7 |
| The same, with filings of one mark joined | not measured | 29.8 |
| Middle client | 43 | 28 |
| Clients with typed names only | 37.5 | 23.8 |
| Real conflicts caught, first records | 726 of 741 | 726 of 741 |
| Real conflicts caught, corrected records | 733 of 741 | 733 of 741 |
| Constructed conflicts caught | 381 of 381 | 381 of 381 |
| Harmless near misses flagged | 146 of 253 | 130 of 253 |

These are the results with the visual alarms of 27 December, 18:59 UTC. The per-rule and per-line figures below were measured on the results
just before that, which left 32.0.

2,534 of the week's flags had been read one by one before the filter was written. It drops 659 of them, all judged false, and
keeps all 64 that were not.

## The rules, and what each removes

| Rule | Flags a client a week | Why |
|---|---|---|
| Unrelated goods need two kinds of alarm | 12.2 | A faint likeness matters when buyers could meet both marks. Related classes come from the UK cross-search list and the US coordinated classes, not from our cases. |
| "Weak signs together" with a single kind of sign | 1.4 | Nothing came together |
| Small print: a likeness only with a slogan or trade words in a second line of the application's logo needs two kinds | 1.3 | "Taste of India" is nobody's brand. Shorter second lines may be a second brand and count in full. |
| Shared common words (INDIA, PHARMA, INSTITUTE) | 1.1 | Nobody owns them. Words with a picture of their own, such as STAR or TIGER, are not on the list. A word that opens the client's name (ROYAL ENFIELD) still counts on the same goods. |
| Four or more words read off the client's own pack need two kinds | 0.5 | The likeness is with "natural trace minerals", not with TATA |

These always pass alone: a copied picture, the same name read in both logos, the same short code, and any flag where a goods class is unknown.

**Well-known clients.** A client whose record says `"well_known": true` skips the goods rule, because such a mark can object on any goods.
None of the 100 brands is marked so in the figures above. With all of them marked, the filter leaves 43.2 flags a client a week.

Whom to mark can rest on the Trade Marks Registry's own list of well-known marks: 345 entries (10 February 2025), each with the court or
registrar behind it. `python -m evals.well_known LIST.pdf CLIENTS.jsonl` prints the entries that name a client, for a person to read. It
finds 25 of the 100 brands. In 4 of them the name is only an opponent's, an address or an entry's number. The other 21 are findings, and one more brand is
a second mark of a listed owner that holds the listed name. Marking those 22, on the latest visual alarms:

| | Flags a client a week, all 100 | The 22 listed clients |
|---|---|---|
| Nobody marked | 31.7 | 31.7 |
| The 22 marked | 34.0 | 41.7 |

Recall on the open cases, 726 of 741, does not change, because the filter lost none of them. What it buys shows only in the forced worst case: with
unrelated goods on every pair of the Indian court suite, the filter loses 6 of 227 caught disputes, and 3 of those 6 belong to owners on the
list. It hardly helps on the outside pairs (at most 2 of 97), whose owners are mostly American or Brazilian. The list is short and leaves out
some household names, so ask each client for court findings of its own as well.

**One line for one mark.** `items.tsv` joins filings of the same mark (same typed name, or same names read in the logo), which leaves 30.0 lines
a client a week and hides nothing. Lines with more kinds of alarm come first: the 9% with five or more hold 39 of the 63 lines known
to be true, and the 63% with one kind or none hold 3.

**A second week.** On the 2,278 typed names of journal 2291, which had no part in the rules, the filter removes 31% of the flags. On the
typed names of 2292 it removes 32%. Name and filing alarms only; the logos of 2291 were not read.

## Checked on conflicts nobody tuned on

2,406 refusals and board decisions from Brazil and the US (test side of `cmad` and `ttab`, no name from the open corpus), 1,306 of
them across classes, and the review thread's 222 real and 293 invented pairs. Name and filing alarms only, as most have no picture.

- Of the 2,864 that trip an alarm, the filter drops none. That includes all 168 in unrelated classes.
- Had none of the 1,306 cross-class pairs been on the lists of related classes, 30 would have been dropped. 20 of those are one dispute
  (MELISSA / MELLIZOS). So the lists matter, and a class that is not on them is the filter's main risk.
- The outside pairs mostly have unknown or related goods and a main name, so they say little about the goods and small-print rules.
  The review thread therefore forced the worst case. With unrelated classes on every pair and no same-goods alarms, the goods rule drops 11 of 204
  real disputes (McDONALD'S / MACCOFFEE, COCA-COLA / KOKE) and 37 of 286 invented ones. Most of those were fought over related goods.
- Had every likeness been in a second line, 5 of 2,864 would be dropped, none of them a real dispute from the review thread's list.

**Fresh Indian disputes**, collected by another thread and scored once: 224 disputes, 219 caught before the filter and 219 after. All 17 over
goods in neither the same nor a related class survive. Most of those have the same or nearly the same name, so this is a weak test of the goods
rule. Name and filing alarms only, so it hardly tests the small-print and pack-text rules.

A second Indian set holds 39 disputes between parties who sell different things, scored once: 39 caught, 39 left. Only 7 of them are in classes
that neither office relates. In a forced worst case, with every pair of both Indian sets put into unrelated classes, 196 of 204 upheld or agreed
disputes are caught and 189 are left. The 7 that go share a class in their real filings. Several of the owners are household names, so mark such
clients `well_known` when they join.

## Tried and not taken

- Dropping "weak signs together". It was alone in 5.3 flags a client a week (3.4 after this filter), and none of 100 we read was real, but it alone catches 7 of
  the 2,921 outside conflicts (FERTUM / FOR SOIL FERTILIZERS, CHATORI / CHIKU). A higher cut-off loses some of them as well.
- Dropping flags that rest on one name alarm on related goods. That loses real conflicts, GUARANÁ JESUS / GZUS among them.
- Asking for two families of alarm, not two kinds, on unrelated goods. It loses VARA / AVARA.

- A trained score over all name alarms, near misses included, learned on the open conflicts and tested on the outside ones. It looked at the
  1,798 remaining flags that rest on spelling, sound or look. Dropping the weakest 395 (4 a client a week) loses OLD MONK / TOLD MOM and
  CHATORI / CHIKU. The step below that already loses the open case MANKIND / KINDPAN. So these alarms' own scores can't take out many
  more false flags without losing real ones. The next gain needs other evidence: what the goods are, who applied, or an agent's look.
- Reading the goods text of class 35 (retail) filings, to see what is sold. About 2 flags a client a week rest only on a tie to class 35, but
  the test conflicts have too little goods text to show whether a real one would be lost.

## Limits

- The rules came from reading flags of one week, for these 100 brands. Smaller clients were not measured.
- Dropped flags are listed in `dropped.tsv` with their rule. Until the goods rule has been tested on Indian disputes across classes,
  pass them to the agent's short check and don't delete them.
- The outside conflicts are mostly foreign. Of the 202 Indian real cases, 74 have a class missing and pass the goods rule for that reason.
  If every missing class in the open corpus were unrelated, it would lose two real cases (SUKKI / NATURALSUQ and OCB / OOBERG) and two
  constructed ones.
- Weak likenesses across unrelated classes, such as a translation, are now dropped. No known conflict is of that kind, but a very famous
  mark could make such a claim.
- The list of common words was written by hand and has few Indian words.

    python -m evals.flag_filter RESULTS OUT --corpus DIR --week SUITE_DIR --classes FILE... --clients FILE... --readings FILE...

Class lists: UK Intellectual Property Office, Trade mark cross search list, public sector information under the Open Government Licence
v3.0; USPTO coordinated classes. Links are in `alarm_data/related_classes.json`.
