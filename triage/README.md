# Triage

Takes everything the alarms flagged for one client in a week and picks out what is really a conflict.

At most two agents are started for each client, one after the other. Each shuts down when it is done.

1. The first reads the whole list and gives every entry a decision. If it fails, its whole list is passed on as not checked.
2. The second gets those decisions and tries to prove them wrong. It can bring back an entry that was dropped. Its doubts about
   a kept entry are only noted, so it can never cost a real conflict.

Code checks that no entry is missing and that every picture was opened.

This is a prototype for trying out the prompts. The agents are Claude Code sessions started by
[claude-code-driver](https://github.com/BlitzJB/claude-code-driver), which needs tmux and a claude.ai login.

```
python make_lists.py CORPUS WEEK LABELS.json OUT    # test lists with known conflicts hidden in them; key.csv holds the answers
node run.mjs --lists OUT/lists/lists.jsonl --out RUN --driver PATH/TO/claude-code-driver --limit 4
node run.mjs --lists OUT/lists/lists.jsonl --out RUN2 --first RUN/results.jsonl --driver PATH/TO/claude-code-driver
python score.py OUT/key.csv RUN2/results.jsonl
npm test                                            # uses stand-in answers, no model
```

Keep `key.csv` away from the computer that runs the agents. The run stops by itself when the plan is 50% used, and
the same command goes on where it stopped.
