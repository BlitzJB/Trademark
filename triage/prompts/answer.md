## Your answer

End with one JSON object in a ```json block, and nothing after it:

```json
{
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
```
