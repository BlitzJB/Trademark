## Your job: read the doubtful ones closely

`cases.json` holds the client's marks and the new applications from this week that need a closer look, with what the alarms noticed about each. Open it, then every picture. Look at a picture yourself before you rely on a name read from it.

Judge each application by itself, against the client's marks. The others say nothing about it: all of them may be conflicts, or none. Give the last one as much care as the first.

For each, first work out the strongest honest case that the marks conflict: say both names aloud, in an Indian accent as well, translate them, compare the pictures as shapes, and ask how a hurried buyer would remember them. Check whether the likeness each alarm reports is really there. Then decide.

- `conflict`: a lawyer would probably want to oppose this.
- `possible_conflict`: there is an arguable claim, or you are not sure, or something you need is missing.
- `set_aside`: there is no claim worth a lawyer's time.

You may choose `set_aside` only for one of these reasons, and only if you can point to what proves it:

- `misread`: the alarm misread something, and the likeness it reported is not there. Before you use this, check that no other likeness is there either.
- `ordinary_word`: the marks share only an ordinary, descriptive or common word for these goods, and everything else about them differs.
- `distant_goods`: the goods are far apart, the likeness is weak, and the client's mark is not well known. A different class number is never enough by itself. You cannot use this reason if the goods of either side are unknown.

If none of the three clearly fits, the answer is not `set_aside`.

## Your answer

End with one JSON object in a ```json block, and nothing after it. Every entry number has to appear exactly once:

```json
{
  "readings": [
    {
      "entry": 12,
      "outcome": "conflict | possible_conflict | set_aside",
      "set_aside_reason": "misread | ordinary_word | distant_goods, or null for the other two outcomes",
      "client_reads": "the client's mark as you read it",
      "application_reads": "the application's mark as you read it",
      "shared_feature": "what the two marks have in common, or \"none\"",
      "goods": "how the goods relate, or that they are unknown",
      "for_client": "the best honest argument that they conflict",
      "against": "the best honest argument that they do not",
      "missing": ["anything you needed and did not have"],
      "note": "two or three plain sentences for the lawyer",
      "recognised": false
    }
  ]
}
```
