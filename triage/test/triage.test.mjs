import assert from 'node:assert/strict';
import { mkdtemp, readFile, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { checkAnswer } from '../src/answers.mjs';
import { StopRun, triageList } from '../src/flow.mjs';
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
const ALL = ['list.json', 'client-1.png', 'sheet-1.png'];
const ENTRIES = [
  { entry: 1, name: 'ONE', goods: 'tea', classes: [30], alarms: [{ alarm: 'a' }] },
  { entry: 2, name: null, picture: 'a.png', goods: 'tea', alarms: [{ alarm: 'a' }] },
];

/** Runs one list with an agent that gives the scripted replies in turn. */
async function run(...replies) {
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
  const result = await triageList(list, { workDir: join(dir, 'work'), openReader });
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

test('answers: bad ones are named', () => {
  assert.ok(checkAnswer(JSON.stringify(decide({ 1: P, 2: S })), ENTRIES).answer, 'a bare object is fine');
  const twice = decide({ 1: C, 2: S });
  twice.set_aside.push({ entry: 1, why: 'y' });
  const noNote = decide({ 1: C, 2: S });
  noNote.kept[0].note = '';
  const noReason = decide({ 1: C, 2: S });
  delete noReason.set_aside[0].why;
  for (const bad of [twice, noNote, noReason, decide({ 1: C }), decide({ 1: C, 2: S, 9: S }), decide({ 1: 'fine', 2: S }), { kept: [] }]) {
    assert.ok(checkAnswer(say(bad), ENTRIES).problems.length);
  }
  assert.ok(checkAnswer(say(decide({ 1: S })), [{ entry: 1, name: null }]).problems.length, 'nothing to look at');
});
