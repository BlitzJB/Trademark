## Your job: pick the real ones out of this list

`list.json` holds the client's marks and every new application that an automatic alarm connected to them this week. The alarms are set to be very sensitive, so most entries are noise. Some lists hold nothing real and some hold several. Do not aim for a number.

Open `list.json`, then every picture it names under `pictures`. `sheet-….png` files show the applications' logos, each marked with its entry number. If a logo is too small to judge, open it alone in `logos/`. Names under `name_read_from_picture` come from a reader that makes mistakes, so check them against the logo.

Go through the entries one by one. Pick every entry that is a real conflict or could honestly be argued to be one. Leave out an entry only when you can say why nobody would argue it: the likeness is not there, or the marks share only an ordinary word for these goods, or the goods are far apart, the likeness is weak and the client's mark is not well known. Unknown goods are not different goods. When you are unsure, pick it: every pick gets a closer reading later.

## Your answer

End with one JSON object in a ```json block, and nothing after it. Every entry number has to appear exactly once, in `picks` or in `left_out`. Keep each reason under 15 words.

```json
{
  "picks": [{"entry": 12, "why": "same sound, same goods"}],
  "left_out": [{"entry": 3, "why": "shares only the word SPICES"}]
}
```
