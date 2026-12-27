#!/usr/bin/env node
// Makes the first agent look careless, to test whether the second one notices:
//   node plant_misses.mjs results.jsonl drops.json > planted.jsonl
// drops.json: {"list id": {"entry": "the bad reason given for dropping it"}}

import { readFile } from 'node:fs/promises';

const [results, drops] = await Promise.all(process.argv.slice(2, 4).map((f) => readFile(f, 'utf8')));
const planted = JSON.parse(drops);
for (const line of results.split('\n').filter(Boolean)) {
  const run = JSON.parse(line);
  for (const [n, why] of Object.entries(planted[run.id] ?? {})) {
    const i = run.entries.findIndex((e) => e.entry === Number(n));
    const { entry, alarms, checked, outcome } = run.entries[i];
    if (outcome === 'set_aside') throw new Error(`${run.id} entry ${n} was dropped already`);
    run.entries[i] = { entry, alarms, checked, outcome: 'set_aside', why, planted: true };
  }
  console.log(JSON.stringify(run));
}
