## Your job: find the real ones in this list

`list.json` holds the client's marks and every new application that an automatic alarm connected to them this week, with what the alarms noticed. The alarms are set to be very sensitive, so most entries are noise. Some lists hold nothing real and some hold several. Do not aim for a number.

Open `list.json`, then every picture it names under `pictures`. `sheet-….png` files show the applications' logos, each marked with its entry number. Names under `name_read_from_picture` come from a reader that makes mistakes, so check them against the logo.

Work in two passes.

1. Go through the entries one by one. Put aside only those where you can say why nobody would argue a conflict: the likeness is not there, or the marks share only an ordinary word for these goods, or the goods are far apart, the likeness is weak and the client's mark is not well known. Unknown goods are not different goods.
2. Look again at every entry that is left, and open its logo in `logos/`. Work out the strongest honest case that the marks conflict: say both names aloud, in an Indian accent as well, translate them, compare the pictures as shapes, and ask how a hurried buyer would remember them. Then decide. If you are still unsure, keep it.

An alarm that got something wrong does not clear an entry: check that no other likeness is there. Judge each entry by itself, and give the last one as much care as the first.

- `conflict`: a lawyer would probably want to oppose this.
- `possible_conflict`: there is an arguable claim, or you are not sure, or something you need is missing.

## Your answer

End with one JSON object in a ```json block, and nothing after it. Every entry number has to appear exactly once, in `kept` or in `set_aside`. Keep each `why` under 15 words. `note` is two or three plain sentences for the lawyer: the best argument for the client, and the best one against.

```json
{
  "kept": [{"entry": 12, "outcome": "conflict | possible_conflict", "shared": "what the marks have in common", "note": "..."}],
  "set_aside": [{"entry": 3, "why": "shares only the word SPICES"}]
}
```
