import assert from 'node:assert/strict';
import { access, mkdtemp, readFile, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { checkAnswer } from '../src/answers.mjs';
import { loadCases } from '../src/cases.mjs';
import { StopRun, settle, triage } from '../src/flow.mjs';

const answer = (outcome, extra = {}) => ({
  outcome,
  set_aside_reason: outcome === 'set_aside' ? 'misread' : null,
  client_reads: 'A', application_reads: 'B', shared_feature: 'none', goods: 'same', for_client: 'x', against: 'y',
  missing: [], note: 'n', recognised: false, ...extra,
});
const say = (a) => 'Thinking.\n```json\n' + JSON.stringify(a) + '\n```';
const vote = (outcome) => ({ answer: answer(outcome) });
const [C, P, S] = ['conflict', 'possible_conflict', 'set_aside'];

async function setup({ alarms = ['one'], ...row } = {}) {
  const dir = await mkdtemp(join(tmpdir(), 'triage-'));
  await writeFile(join(dir, 'a.png'), 'picture');
  const line = { id: 'p1', client: { name: 'A', classes: [5] }, application: { name: null, picture: 'a.png', goods: 'tea' }, alarms, ...row };
  await writeFile(join(dir, 'cases.jsonl'), JSON.stringify(line) + '\n');
  return { c: (await loadCases(join(dir, 'cases.jsonl')))[0], workDir: join(dir, 'work') };
}

/** Readers that give scripted replies, one list per role. */
function scripted(replies) {
  const asked = { first: [], second: [], judge: [] };
  const openReader = async ({ role }) => ({
    async ask(message) {
      asked[role].push(message);
      const r = replies[role].shift();
      if (r instanceof Error) throw r;
      return { text: r.text ?? say(r), ms: 1, opened: r.opened ?? ['case.json', 'application.png'] };
    },
    async close() {},
  });
  return { openReader, asked };
}

test('settle: every pair of votes, with and without the judge', () => {
  const run = (a, b, j, alarmCount = 1) => settle({ alarmCount, first: vote(a), second: vote(b), judge: j && vote(j) });
  assert.equal(run(C, C).outcome, C);
  assert.equal(run(S, S).outcome, S);
  for (const [a, b] of [[C, S], [S, C], [C, P], [P, C], [S, P], [P, S], [P, P]]) assert.equal(run(a, b).needsJudge, true);
  assert.equal(run(S, P, S).outcome, S);
  assert.equal(run(C, S, S).outcome, P, 'a conflict vote is never overruled');
  assert.equal(run(P, P, S).outcome, P, 'one vote is not enough to set aside');
  assert.equal(run(S, S, undefined, 3).outcome, P, 'three alarms protect a pair');
  assert.equal(run(S, P, C).outcome, C);
});

test('settle: a failed reader or judge sends the pair up as not checked', () => {
  for (const v of [{ first: {}, second: vote(S) }, { first: vote(S), second: {} }, { first: vote(S), second: vote(P), judge: {} }]) {
    const r = settle({ alarmCount: 1, ...v });
    assert.equal(r.outcome, P);
    assert.equal(r.checked, false);
  }
});

test('answers: bad ones are named', () => {
  const known = { goodsKnown: true };
  assert.ok(checkAnswer(say(answer(S)), known).answer);
  assert.ok(checkAnswer(JSON.stringify(answer(C)), known).answer, 'a bare object is fine');
  assert.ok(checkAnswer('no idea', known).problems.length);
  assert.ok(checkAnswer(say(answer('fine')), known).problems.length);
  assert.ok(checkAnswer(say(answer(S, { set_aside_reason: 'looks ok' })), known).problems.length);
  assert.ok(checkAnswer(say(answer(C, { note: '' })), known).problems.length);
  const distant = say(answer(S, { set_aside_reason: 'distant_goods' }));
  assert.ok(checkAnswer(distant, known).answer);
  assert.ok(checkAnswer(distant, { goodsKnown: false }).problems.length);
});

test('the second reader is not told the alarms, and no reader sees the case id', async () => {
  const { c, workDir } = await setup();
  const { openReader } = scripted({ first: [answer(S)], second: [answer(S)] });
  assert.equal((await triage(c, { workDir, openReader })).outcome, S);
  const facts = async (role) => JSON.parse(await readFile(join(workDir, 'p1', role, 'case.json'), 'utf8'));
  assert.deepEqual((await facts('first')).alarms, ['one']);
  assert.equal((await facts('second')).alarms, undefined);
  assert.equal((await facts('first')).client.goods, 'unknown');
  assert.equal((await facts('first')).id, undefined);
  await assert.rejects(access(join(workDir, 'p1', 'second', 'readers.json')));
});

test('a reader that skips the picture is asked again, then fails', async () => {
  const { c, workDir } = await setup();
  const blind = { text: say(answer(S)), opened: ['case.json'] };
  const ok = scripted({ first: [blind, answer(S)], second: [answer(S)] });
  assert.equal((await triage(c, { workDir, openReader: ok.openReader })).outcome, S);
  assert.match(ok.asked.first[1], /did not open application\.png/);
  const bad = scripted({ first: [blind, blind], second: [answer(S)] });
  const r = await triage(c, { workDir, openReader: bad.openReader });
  assert.deepEqual([r.outcome, r.checked], [P, false]);
});

test('the judge gets both answers', async () => {
  const { c, workDir } = await setup();
  const { openReader } = scripted({ first: [answer(S)], second: [answer(P)], judge: [answer(C)] });
  assert.equal((await triage(c, { workDir, openReader })).outcome, C);
  const readers = JSON.parse(await readFile(join(workDir, 'p1', 'judge', 'readers.json'), 'utf8'));
  assert.deepEqual([readers.reader_1.outcome, readers.reader_2.outcome], [S, P]);
});

test('an error on one pair sends it up; a plan limit stops the run', async () => {
  const { c, workDir } = await setup();
  const one = scripted({ first: [new Error('lost')], second: [answer(S)] });
  assert.equal((await triage(c, { workDir, openReader: one.openReader })).checked, false);
  const all = scripted({ first: [new StopRun('limit')], second: [answer(S)] });
  await assert.rejects(triage(c, { workDir, openReader: all.openReader }), StopRun);
});

test('a mark with no name and no picture goes up without asking anyone', async () => {
  const { c, workDir } = await setup({ application: { name: null, goods: 'tea' } });
  const r = await triage(c, { workDir, openReader: () => assert.fail('asked') });
  assert.deepEqual([r.outcome, r.checked], [P, false]);
});
