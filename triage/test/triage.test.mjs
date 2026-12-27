import assert from 'node:assert/strict';
import { access, mkdtemp, readFile, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { checkPicks, checkReadings } from '../src/answers.mjs';
import { StopRun, settle, triageList } from '../src/flow.mjs';
import { loadLists } from '../src/lists.mjs';

const [C, P, S] = ['conflict', 'possible_conflict', 'set_aside'];
const say = (a) => 'Thinking.\n```json\n' + JSON.stringify(a) + '\n```';
const picks = (picked, left) => ({ picks: picked.map((entry) => ({ entry, why: 'x' })), left_out: left.map((entry) => ({ entry, why: 'y' })) });
const readings = (byEntry) => ({ readings: Object.entries(byEntry).map(([entry, r]) => ({ entry: Number(entry), ...(typeof r === 'string' ? reading(r) : r) })) });
const reading = (outcome, extra = {}) => ({
  outcome,
  set_aside_reason: outcome === S ? 'misread' : null,
  client_reads: 'A', application_reads: 'B', shared_feature: 'none', goods: 'same', for_client: 'x', against: 'y',
  missing: [], note: 'n', recognised: false, ...extra,
});

const ENTRIES = [
  { entry: 1, name: 'ONE', goods: 'tea', classes: [30], alarms: [{ alarm: 'a' }] },
  { entry: 2, name: null, picture: 'a.png', goods: 'tea', alarms: [{ alarm: 'a' }] },
  { entry: 3, name: 'THREE', goods: 'tea', alarms: [{ alarm: 'a' }, { alarm: 'b' }] },
];
async function setup(entries = ENTRIES) {
  const dir = await mkdtemp(join(tmpdir(), 'triage-'));
  await writeFile(join(dir, 'a.png'), 'picture');
  await writeFile(join(dir, 'sheet-1.png'), 'picture');
  const line = { id: 'l1', client: { classes: [5], marks: [{ name: 'A', picture: 'a.png' }] }, entries, sheets: ['sheet-1.png'] };
  await writeFile(join(dir, 'lists.jsonl'), JSON.stringify(line) + '\n');
  return { list: (await loadLists(join(dir, 'lists.jsonl')))[0], workDir: join(dir, 'work') };
}

/** Readers that give scripted replies: one list per folder name (first, second, close-1). */
function scripted(replies) {
  const asked = {};
  const openReader = async ({ folder }) => {
    const who = folder.split('/').at(-1);
    return {
      async ask(message) {
        (asked[who] ??= []).push(message);
        const r = replies[who]?.shift();
        if (!r) assert.fail(`${who} was not expected`);
        if (r instanceof Error) throw r;
        const all = ['list.json', 'cases.json', 'client-1.png', 'sheet-1.png', 'logos/2.png'];
        return { text: r.text ?? say(r), ms: 1, opened: r.opened ?? all };
      },
      async close() {},
    };
  };
  return { asked, openReader };
}
const run = async (replies, entries) => {
  const { list, workDir } = await setup(entries);
  const { asked, openReader } = scripted(replies);
  const result = await triageList(list, { workDir, openReader, width: 2 });
  return { asked, workDir, result, outcomes: result.entries.map((e) => e.outcome) };
};

test('only what somebody picked is read closely, and the rest is set aside', async () => {
  const { outcomes, result } = await run({
    first: [picks([2], [1, 3])], second: [picks([], [1, 2, 3])], 'close-1': [readings({ 2: C })],
  });
  assert.deepEqual(outcomes, [S, C, S]);
  assert.deepEqual(result.entries[1].pickedBy, ['first']);
});

test('settle: two picks outweigh a close reading, one does not', () => {
  const r = { answer: reading(S) };
  assert.equal(settle({ votes: 1, reading: r }).outcome, S);
  assert.equal(settle({ votes: 2, reading: r }).outcome, P);
  assert.equal(settle({ votes: 2, reading: { answer: reading(C) } }).outcome, C);
  const failed = settle({ votes: 1, reading: { failure: 'lost' } });
  assert.deepEqual([failed.outcome, failed.checked], [P, false]);
});

test('three alarms, or nothing to look at, force a close reading', async () => {
  const entries = [
    { ...ENTRIES[0], alarms: [{ alarm: 'a' }, { alarm: 'b' }, { alarm: 'c' }] },
    { entry: 2, name: null, goods: 'tea', alarms: [{ alarm: 'a' }] },
  ];
  const none = picks([], [1, 2]);
  const { outcomes } = await run({ first: [none], second: [none], 'close-1': [readings({ 1: S, 2: P })] }, entries);
  assert.deepEqual(outcomes, [S, P]);
});

test('a picker that fails clears nothing', async () => {
  const { outcomes, result } = await run({
    first: [new Error('lost')], second: [picks([], [1, 2, 3])],
    'close-1': [readings({ 1: S, 2: S, 3: P })],
  });
  assert.deepEqual(outcomes, [S, S, P]);
  assert.equal(result.closeReads.length, 1);
});

test('a close reading that fails sends all its entries up as not checked', async () => {
  const { outcomes, result } = await run({ first: [picks([1, 2], [3])], second: [picks([], [1, 2, 3])], 'close-1': [new Error('lost')] });
  assert.deepEqual(outcomes, [P, P, S]);
  assert.deepEqual(result.entries.map((e) => e.checked), [false, false, true]);
});

test('many doubtful entries are split over sessions', async () => {
  const many = Array.from({ length: 13 }, (_, i) => ({ ...ENTRIES[0], entry: i + 1 }));
  const all = many.map((e) => e.entry);
  const { outcomes } = await run({
    first: [picks(all, [])], second: [picks([], all)],
    'close-1': [readings(Object.fromEntries(all.slice(0, 12).map((n) => [n, S])))], 'close-2': [readings({ 13: C })],
  }, many);
  assert.deepEqual(outcomes, [...Array(12).fill(S), C]);
});

test('a picker that forgets an entry or a picture is asked again', async () => {
  const { asked, outcomes } = await run({
    first: [{ text: say(picks([], [1, 2])), opened: ['list.json', 'client-1.png'] }, picks([], [1, 2, 3])],
    second: [picks([], [1, 2, 3])],
  });
  assert.match(asked.first[1], /missing: 3/);
  assert.match(asked.first[1], /did not open sheet-1\.png/);
  assert.deepEqual(outcomes, [S, S, S]);
});

test('the second picker gets the list backwards and without the alarms', async () => {
  const none = () => [picks([], [1, 2, 3])];
  const { workDir } = await run({ first: none(), second: none() });
  const data = async (who) => JSON.parse(await readFile(join(workDir, 'l1', who, 'list.json'), 'utf8'));
  const [first, second] = [await data('first'), await data('second')];
  assert.deepEqual(first.entries.map((e) => e.entry), [1, 2, 3]);
  assert.deepEqual(second.entries.map((e) => e.entry), [3, 2, 1]);
  assert.ok(first.entries[0].alarms);
  assert.equal(second.entries[0].alarms, undefined);
  await access(join(workDir, 'l1', 'second', 'logos', '2.png'));
});

test('a plan limit stops the run', async () => {
  const stop = { first: [new StopRun('limit')], second: [picks([], [1, 2, 3])] };
  await assert.rejects(run(stop), StopRun);
});

test('answers: bad ones are named', () => {
  assert.ok(checkPicks(say(picks([1], [2])), [1, 2]).answer);
  for (const bad of [picks([1], [1, 2]), picks([1], [2, 9]), picks([], [1]), { picks: [] }]) {
    assert.ok(checkPicks(say(bad), [1, 2]).problems.length);
  }
  const known = new Map([[1, true]]);
  const check = (r, goods = known) => checkReadings(say(readings({ 1: r })), goods);
  assert.ok(checkReadings(JSON.stringify(readings({ 1: C })), known).answer, 'a bare object is fine');
  for (const bad of ['fine', reading(S, { set_aside_reason: 'looks ok' }), reading(C, { note: '' })]) assert.ok(check(bad).problems.length);
  assert.ok(check(C, new Map([[1, true], [2, true]])).problems.length, 'an entry is missing');
  assert.ok(check(C, new Map([[2, true]])).problems.length, 'the wrong entry');
  const distant = reading(S, { set_aside_reason: 'distant_goods' });
  assert.ok(check(distant).answer);
  assert.ok(check(distant, new Map([[1, false]])).problems.length);
});
