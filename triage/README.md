# Triage

Takes everything the alarms flagged for one client in a week and picks out what is really a conflict.

One agent is started for each client. It reads the whole list, gives every entry a decision, and shuts down. Code checks
that no entry is missing and that every picture was opened. If the agent fails, its whole list is passed on as not checked.

This is a prototype for trying out the prompts. The agents are Claude Code sessions started by
[claude-code-driver](https://github.com/BlitzJB/claude-code-driver), which needs tmux and a claude.ai login.

```
python make_lists.py CORPUS WEEK LABELS.json OUT    # test lists with known conflicts hidden in them; key.csv holds the answers
node run.mjs --lists OUT/lists/lists.jsonl --out RUN --driver PATH/TO/claude-code-driver --limit 4
python score.py OUT/key.csv RUN/results.jsonl
npm test                                            # uses stand-in answers, no model
```

Keep `key.csv` away from the computer that runs the agents. The run stops by itself when the plan is 50% used, and
the same command goes on where it stopped.
