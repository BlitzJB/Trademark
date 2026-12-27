import assert from 'node:assert/strict';
import { access, mkdtemp, readFile, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { checkPicks, checkReading } from '../src/answers.mjs';
import { StopRun, settle, triageList } from '../src/flow.mjs';
import { loadLists } from '../src/lists.mjs';

const [C, P, S] = ['conflict', 'possible_conflict', 'set_aside'];
const say = (a) => 'Thinking.\n```json\n' + JSON.stringify(a) + '\n```';
const picks = (picked, left) => ({ picks: picked.map((entry) => ({ entry, why: 'x' })), left_out: left.map((entry) => ({ entry, why: 'y' })) });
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

/** Readers that give scripted replies: one list per folder name (first, second, close-2, ...). */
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
        const all = ['list.json', 'case.json', 'client-1.png', 'sheet-1.png', 'application.png'];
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
    first: [picks([2], [1, 3])], second: [picks([], [1, 2, 3])], 'close-2': [reading(C)],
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
  const { outcomes } = await run({ first: [none], second: [none], 'close-1': [reading(S)], 'close-2': [reading(P)] }, entries);
  assert.deepEqual(outcomes, [S, P]);
});

test('a picker that fails clears nothing', async () => {
  const { outcomes, result } = await run({
    first: [new Error('lost')], second: [picks([], [1, 2, 3])],
    'close-1': [reading(S)], 'close-2': [reading(S)], 'close-3': [new Error('lost')],
  });
  assert.deepEqual(outcomes, [S, S, P]);
  assert.equal(result.entries[2].checked, false);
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
  const known = { goodsKnown: true };
  assert.ok(checkReading(JSON.stringify(reading(C)), known).answer, 'a bare object is fine');
  for (const bad of [reading('fine'), reading(S, { set_aside_reason: 'looks ok' }), reading(C, { note: '' })]) {
    assert.ok(checkReading(say(bad), known).problems.length);
  }
  const distant = say(reading(S, { set_aside_reason: 'distant_goods' }));
  assert.ok(checkReading(distant, known).answer);
  assert.ok(checkReading(distant, { goodsKnown: false }).problems.length);
});
