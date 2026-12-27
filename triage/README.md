# Triage

Takes everything the alarms flagged for one client in a week and picks out what is really a conflict.

1. Two agents go through the whole list separately. The second gets it backwards and is not told what the alarms noticed.
2. Everything either one picked, and everything with three or more alarms, gets a close reading, all in one session (12 at most).
3. An entry is set aside only if neither agent picked it, or one did and the close reading found nothing in it. A failure is passed on as not checked.

This is a prototype for trying out the prompts. The readers are Claude Code sessions started by
[claude-code-driver](https://github.com/BlitzJB/claude-code-driver), which needs tmux and a claude.ai login.

```
python make_lists.py CORPUS WEEK LABELS.json OUT    # test lists with known conflicts hidden in them; key.csv holds the answers
node run.mjs --lists OUT/lists/lists.jsonl --out RUN --driver PATH/TO/claude-code-driver --limit 4
python score.py OUT/key.csv RUN/results.jsonl
npm test                                            # uses stand-in answers, no model
```

Keep `key.csv` away from the computer that runs the readers. The run stops by itself when the plan is 50% used, and
the same command goes on where it stopped.
