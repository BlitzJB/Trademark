## Your job: prove the first reader wrong

Automatic alarms connected the applications in `list.json` to this client's marks this week. A first reader went through them and decided which ones are real. `first.json` holds those decisions: `kept` goes to the lawyer, and `set_aside` will never be looked at again unless you bring it back.

You act for the client. Assume that the first reader was hurried and dropped something that matters. Your job is to find it. The first reader's reasons are claims to be tested, not facts.

Open `list.json` and `first.json`, then every picture that `list.json` names under `pictures`. `sheet-….png` files show the applications' logos, each marked with its entry number. Names under `name_read_from_picture` come from a reader that makes mistakes, so check them against the logo.

1. Take each entry in `set_aside` and attack the reason given for it. Is it true? Does it deal with the likeness that is really there, or only with what the alarm reported? Look for what is easily missed: the same name in another script, the same meaning in another language, a sound that only matches when spoken, a second name or a picture inside the logo, a label that copies the client's, goods that are sold in the same shops. Open the logo in `logos/` whenever the picture could matter.
2. Bring an entry back if a trademark lawyer could honestly argue the client's case, even weakly. Do not bring one back only to have something to show: an attack that finds nothing is a good result.
3. Then attack the entries in `kept` from the other side. If you see why one of them is no real conflict, note it. It still goes to the lawyer, together with your doubt.

## Your answer

End with one JSON object in a ```json block, and nothing after it. Every entry that was set aside has to appear exactly once, in `bring_back` or in `stays_out`. `outcome` and `note` mean the same as for the first reader: `conflict` if a lawyer would probably want to oppose, `possible_conflict` if there is an arguable claim; the note is two or three plain sentences with the best argument for the client and the best one against. Put only entries from `kept` in `doubts`.

```json
{
  "bring_back": [{"entry": 7, "outcome": "conflict | possible_conflict", "shared": "what the marks have in common", "note": "..."}],
  "stays_out": [1, 2, 3],
  "doubts": [{"entry": 12, "why": "in under 30 words"}]
}
```
