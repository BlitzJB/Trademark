// One flagged pair: two separate readers, then a judge if they did not settle it.
// This file knows nothing about which model answers. `openReader` supplies that (see readers/).

import { checkAnswer } from './answers.mjs';
import { makeFolder, promptFor } from './cases.mjs';

/** From this many alarms on, a pair is never set aside. */
export const PROTECTED_ALARMS = 3;

/** The run has to stop (plan limit, sign-in, setup). The pair is left undone, not judged. */
export class StopRun extends Error {}

/** Asks one reader about one pair. Returns {answer} or {failure}; throws only StopRun. */
async function read(role, c, ctx, readers) {
  const folder = await makeFolder(ctx.workDir, c, role, readers);
  const record = { role, folder, ms: 0, asks: 0 };
  let session;
  try {
    session = await ctx.openReader({ folder, role });
    let message = await promptFor(role);
    for (;;) {
      const turn = await session.ask(message);
      record.asks++;
      record.ms += turn.ms;
      record.raw = turn.text;
      record.opened = [...new Set([...(record.opened ?? []), ...turn.opened])];
      const { answer, problems } = checkAnswer(turn.text, c);
      const unopened = c.files.filter((f) => !record.opened.includes(f));
      if (unopened.length) problems.push(`You did not open ${unopened.join(' and ')}. Open and look, then decide again.`);
      if (!problems.length) return { ...record, answer };
      if (record.asks === 2) return { ...record, failure: problems.join(' ') };
      message = `Your answer can't be used yet:\n\n- ${problems.join('\n- ')}\n\nPlease fix this and give the whole JSON object again.`;
    }
  } catch (e) {
    if (e instanceof StopRun) throw e;
    return { ...record, failure: e instanceof Error ? e.message : String(e) };
  } finally {
    await session?.close();
  }
}

/** Pure: turns the readers' votes into the outcome. `rule` says which rule decided, so tests can tell model from code. */
export function settle({ alarmCount, first, second, judge }) {
  if ([first, second].some((r) => !r?.answer) || (judge && !judge.answer)) return { outcome: 'possible_conflict', checked: false, rule: 'not checked' };
  const votes = [first, second].map((r) => r.answer.outcome);
  const agreed = votes[0] === votes[1] && votes[0] !== 'possible_conflict';
  if (!agreed && !judge) return { needsJudge: true };
  const wanted = agreed ? votes[0] : judge.answer.outcome;
  if (wanted !== 'set_aside') return { outcome: wanted, checked: true, rule: agreed ? 'readers agree' : 'judge' };
  if (alarmCount >= PROTECTED_ALARMS) return { outcome: 'possible_conflict', checked: true, rule: 'three or more alarms' };
  if (votes.includes('conflict')) return { outcome: 'possible_conflict', checked: true, rule: 'a reader saw a conflict' };
  if (!votes.includes('set_aside')) return { outcome: 'possible_conflict', checked: true, rule: 'only one vote to set aside' };
  return { outcome: 'set_aside', checked: true, rule: agreed ? 'readers agree' : 'judge' };
}

export async function triage(c, ctx) {
  if (c.unreadable) return { id: c.id, alarmCount: c.alarms.length, outcome: 'possible_conflict', checked: false, rule: c.unreadable };
  const [first, second] = await Promise.all([read('first', c, ctx), read('second', c, ctx)]);
  const votes = { alarmCount: c.alarms.length, first, second };
  let result = settle(votes);
  if (result.needsJudge) {
    votes.judge = await read('judge', c, ctx, { reader_1: first.answer, reader_2: second.answer });
    result = settle(votes);
  }
  return { id: c.id, ...votes, ...result };
}
