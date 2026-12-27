#!/usr/bin/env node
// First agent:   node run.mjs --lists lists.jsonl --out DIR --driver PATH/TO/claude-code-driver [options]
// Second agent:  the same with another --out, and --first DIR/results.jsonl of the first

import { appendFile, mkdir, readFile } from 'node:fs/promises';
import { join, resolve } from 'node:path';
import { parseArgs } from 'node:util';
import { loadLists } from './src/lists.mjs';
import { StopRun, challengeList, triageList } from './src/flow.mjs';
import { driverReaders } from './src/readers/driver.mjs';

const { values: o } = parseArgs({
  options: {
    lists: { type: 'string' },
    out: { type: 'string' },
    driver: { type: 'string' },
    first: { type: 'string' }, // results of the first agent, for the second one to attack
    model: { type: 'string', default: 'claude-opus-5-5' },
    effort: { type: 'string', default: 'high' },
    limit: { type: 'string', default: '1000000' }, // lists to do in this run
    parallel: { type: 'string', default: '3' }, // clients at once
    'max-session-pct': { type: 'string', default: '50' }, // stop when the plan is this full
    'max-week-pct': { type: 'string', default: '50' },
    'max-week-rise': { type: 'string' }, // needed when the plan shows no session limit: stop once this run has used so many points of the week
  },
});
for (const k of ['lists', 'out', 'driver']) if (!o[k]) throw new Error(`--${k} is needed`);
const num = (k) => {
  const n = Number(o[k]);
  if (!Number.isFinite(n) || n <= 0) throw new Error(`--${k} must be a positive number`);
  return n;
};
const [limit, parallel, maxSession, maxWeek] = ['limit', 'parallel', 'max-session-pct', 'max-week-pct'].map(num);

const maxRise = o['max-week-rise'] === undefined ? undefined : num('max-week-rise');

const out = resolve(o.out);
const workDir = join(out, 'work');
await mkdir(workDir, { recursive: true });
const resultsFile = join(out, 'results.jsonl');
const readResults = async (file) => (await readFile(file, 'utf8')).split('\n').filter(Boolean).map((l) => JSON.parse(l));
const done = new Set((await readResults(resultsFile).catch((e) => (e.code === 'ENOENT' ? [] : Promise.reject(e)))).map((r) => r.id));
const first = o.first && new Map((await readResults(o.first)).map((r) => [r.id, r]));
const todo = (await loadLists(o.lists)).filter((c) => !done.has(c.id) && (!first || first.has(c.id))).slice(0, limit);
const readers = await driverReaders({ driverDir: resolve(o.driver), model: o.model, effort: o.effort });

async function triageOne(list) {
  const ctx = { workDir, openReader: readers.openReader };
  const result = first ? await challengeList(list, first.get(list.id), ctx) : await triageList(list, ctx);
  await appendFile(resultsFile, JSON.stringify({ ...result, model: o.model, effort: o.effort }) + '\n');
  done.add(list.id);
  const count = (f) => result.entries.filter(f).length;
  const session = result.challenge ?? result.session;
  const second = first ? `, ${count((e) => e.brought_back)} of them brought back, ${count((e) => e.doubt)} doubted` : '';
  const failed = session.failure ? `, NOT CHECKED: ${session.failure}` : '';
  console.log(`${list.id}: ${count((e) => e.outcome !== 'set_aside')} of ${result.entries.length} passed on${second}, ${Math.round(session.ms / 1000)} s${failed}`);
}

let weekAtStart;
async function checkPlan() {
  const u = await readers.usage(workDir);
  await appendFile(join(out, 'usage.jsonl'), JSON.stringify({ at: new Date().toISOString(), done: done.size, ...u }) + '\n');
  console.log(`plan used: ${u.session ?? '?'}% of this session, ${u.week ?? '?'}% of this week`);
  if (u.week === undefined) throw new StopRun('the plan did not show the weekly limit');
  if (u.session === undefined && maxRise === undefined) throw new StopRun('the plan did not show the session limit; --max-week-rise is needed');
  weekAtStart ??= u.week;
  if (maxRise !== undefined && u.week - weekAtStart >= maxRise) throw new StopRun(`this run has used ${maxRise} points of the week`);
  if (u.session >= maxSession || u.week >= maxWeek) throw new StopRun('the plan is as full as this run is allowed to make it');
}

try {
  while (todo.length) {
    await checkPlan();
    await Promise.all(todo.splice(0, parallel).map(triageOne));
  }
  await checkPlan();
} catch (e) {
  if (!(e instanceof StopRun)) throw e;
  console.error(`Stopped: ${e.message}. Run the same command again to go on.`);
  process.exitCode = 3;
}
