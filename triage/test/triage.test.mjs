import assert from 'node:assert/strict';
import { mkdtemp, readFile, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { checkChallenge, checkFirst } from '../src/answers.mjs';
import { StopRun, challengeList, triageList } from '../src/flow.mjs';
import { loadLists } from '../src/lists.mjs';

const [C, P, S] = ['conflict', 'possible_conflict', 'set_aside'];
const say = (a) => 'Thinking.\n```json\n' + JSON.stringify(a) + '\n```';
const decide = (byEntry) => {
  const rows = Object.entries(byEntry).map(([n, outcome]) => ({ entry: Number(n), outcome }));
  return {
    kept: rows.filter((r) => r.outcome !== S).map((r) => ({ ...r, shared: 'x', note: 'n' })),
    set_aside: rows.filter((r) => r.outcome === S).map((r) => ({ entry: r.entry, why: 'y' })),
  };
};
const ALL = ['list.json', 'first.json', 'client-1.png', 'sheet-1.png'];
const ENTRIES = [
  { entry: 1, name: 'ONE', goods: 'tea', classes: [30], alarms: [{ alarm: 'a' }] },
  { entry: 2, name: null, picture: 'a.png', goods: 'tea', alarms: [{ alarm: 'a' }] },
];

/** Runs one list with agents that give the scripted replies in turn. With `second`, the second agent runs as well. */
const run = (...replies) => runBoth(false, ...replies);
async function runBoth(second, ...replies) {
  const dir = await mkdtemp(join(tmpdir(), 'triage-'));
  await writeFile(join(dir, 'a.png'), 'picture');
  await writeFile(join(dir, 'sheet-1.png'), 'picture');
  const line = { id: 'c1', client: { classes: [5], marks: [{ name: 'A', picture: 'a.png' }] }, entries: ENTRIES, sheets: ['sheet-1.png'] };
  await writeFile(join(dir, 'lists.jsonl'), JSON.stringify(line) + '\n');
  const [list] = await loadLists(join(dir, 'lists.jsonl'));
  const log = { opened: 0, closed: 0, asked: [] };
  const openReader = async () => {
    log.opened++;
    return {
      async ask(message) {
        log.asked.push(message);
        const r = replies.shift();
        if (r instanceof Error) throw r;
        return { text: r.text ?? say(r), ms: 1, opened: r.opened ?? ALL };
      },
      async close() {
        log.closed++;
      },
    };
  };
  const ctx = { workDir: join(dir, 'work'), openReader };
  let result = await triageList(list, ctx);
  if (second) result = await challengeList(list, result, ctx);
  return { log, result, folder: join(dir, 'work/c1'), outcomes: result.entries.map((e) => e.outcome) };
}

test('one agent decides the whole list and is shut down', async () => {
  const { log, outcomes, folder } = await run(decide({ 1: C, 2: S }));
  assert.deepEqual(outcomes, [C, S]);
  assert.deepEqual([log.opened, log.closed, log.asked.length], [1, 1, 1]);
  const data = JSON.parse(await readFile(join(folder, 'list.json'), 'utf8'));
  assert.equal(data.client.goods, 'unknown');
  assert.equal(data.entries[1].picture, 'logos/2.png');
});

test('an agent that forgets an entry or a picture is asked again', async () => {
  const { log, outcomes } = await run({ text: say(decide({ 1: S })), opened: ['list.json', 'client-1.png'] }, decide({ 1: S, 2: P }));
  assert.match(log.asked[1], /missing: 2/);
  assert.match(log.asked[1], /did not open sheet-1\.png/);
  assert.deepEqual(outcomes, [S, P]);
});

test('an agent that fails passes the whole list on as not checked', async () => {
  for (const replies of [[new Error('lost')], [{ text: 'no' }, { text: 'no' }]]) {
    const { log, result, outcomes } = await run(...replies);
    assert.deepEqual(outcomes, [P, P]);
    assert.ok(result.entries.every((e) => !e.checked));
    assert.ok(result.session.failure);
    assert.equal(log.closed, 1);
  }
});

test('a plan limit stops the run', async () => {
  await assert.rejects(run(new StopRun('limit')), StopRun);
});

const attack = (back, stays, doubts = []) => ({
  bring_back: back.map((entry) => ({ entry, outcome: P, shared: 'x', note: 'n' })),
  stays_out: stays,
  doubts: doubts.map((entry) => ({ entry, why: 'z' })),
});

test('the second agent sees the decisions, brings entries back and only doubts kept ones', async () => {
  const { log, result, outcomes, folder } = await runBoth(true, decide({ 1: C, 2: S }), attack([2], [], [1]));
  assert.deepEqual(outcomes, [C, P]);
  assert.equal(result.entries[0].doubt, 'z');
  assert.equal(result.entries[1].brought_back, true);
  assert.equal(log.opened, 2);
  const first = JSON.parse(await readFile(join(`${folder}-challenge`, 'first.json'), 'utf8'));
  assert.deepEqual([first.kept[0].entry, first.set_aside[0].why], [1, 'y']);
});

test('if the second agent fails, the first decisions stand and the failure is recorded', async () => {
  const { result, outcomes } = await runBoth(true, decide({ 1: C, 2: S }), new Error('lost'));
  assert.deepEqual(outcomes, [C, S]);
  assert.equal(result.challenge.failure, 'lost');
});

test('nothing is attacked when the first agent failed', async () => {
  const { log, outcomes } = await runBoth(true, new Error('lost'));
  assert.deepEqual([log.opened, ...outcomes], [1, P, P]);
});

test('second answers: bad ones are named', () => {
  const first = [{ entry: 1, outcome: C }, { entry: 2, outcome: S }];
  assert.ok(checkChallenge(say(attack([], [2])), first).answer);
  for (const bad of [attack([], []), attack([2], [2]), attack([1], [2]), attack([], [2], [2]), { stays_out: [2] }]) {
    assert.ok(checkChallenge(say(bad), first).problems.length);
  }
});

test('answers: bad ones are named', () => {
  assert.ok(checkFirst(JSON.stringify(decide({ 1: P, 2: S })), ENTRIES).answer, 'a bare object is fine');
  const twice = decide({ 1: C, 2: S });
  twice.set_aside.push({ entry: 1, why: 'y' });
  const noNote = decide({ 1: C, 2: S });
  noNote.kept[0].note = '';
  const noReason = decide({ 1: C, 2: S });
  delete noReason.set_aside[0].why;
  for (const bad of [twice, noNote, noReason, decide({ 1: C }), decide({ 1: C, 2: S, 9: S }), decide({ 1: 'fine', 2: S }), { kept: [] }]) {
    assert.ok(checkFirst(say(bad), ENTRIES).problems.length);
  }
  assert.ok(checkFirst(say(decide({ 1: S })), [{ entry: 1, name: null }]).problems.length, 'nothing to look at');
});
