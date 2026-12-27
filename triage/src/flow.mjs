// One client's list: two agents pick separately, then a third reads closely what either one picked.
// This file knows nothing about which model answers. `openReader` supplies that (see readers/).

import { join } from 'node:path';
import { checkPicks, checkReadings } from './answers.mjs';
import { closeFolder, pickFolder, promptFor } from './lists.mjs';

/** From this many alarms on, an entry is read closely even if nobody picked it. */
export const CLOSE_ALARMS = 3;

/** Entries one session reads closely. */
export const CLOSE_BATCH = 12;

/** The run has to stop (plan limit, sign-in, setup). The list is left undone, not judged. */
export class StopRun extends Error {}

/** Asks one reader, and once more if the answer can't be used. Gives {answer} or {failure}; throws only StopRun. */
async function ask(ctx, folder, job, mustOpen, check) {
  const record = { ms: 0, asks: 0, opened: [] };
  let session;
  try {
    session = await ctx.openReader({ folder });
    let message = await promptFor(job);
    for (;;) {
      const turn = await session.ask(message);
      record.asks++;
      record.ms += turn.ms;
      record.raw = turn.text;
      record.opened = [...new Set([...record.opened, ...turn.opened])];
      const { answer, problems } = check(turn.text);
      const unopened = mustOpen.filter((f) => !record.opened.includes(f));
      if (unopened.length) problems.push(`You did not open ${unopened.join(', ')}. Open and look, then decide again.`);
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

/** Runs `work` on every item, `width` at a time. After a failure no new item starts, and the failure is thrown. */
async function pool(items, width, work) {
  const results = [];
  let next = 0;
  let failed;
  const lane = async () => {
    while (next < items.length && !failed) {
      const i = next++;
      try {
        results[i] = await work(items[i]);
      } catch (e) {
        failed ??= { error: e };
      }
    }
  };
  await Promise.all(Array.from({ length: Math.min(width, items.length) }, lane));
  if (failed) throw failed.error;
  return results;
}

/** Pure: what happens to one entry. `votes` is how many pickers picked it; `reading` is the close reading, if there was one. */
export function settle({ votes, reading }) {
  if (!reading) return { outcome: 'set_aside', checked: true, rule: 'nobody picked it' };
  if (!reading.answer) return { outcome: 'possible_conflict', checked: false, rule: 'close reading failed' };
  const { outcome } = reading.answer;
  if (outcome === 'set_aside' && votes === 2) return { outcome: 'possible_conflict', checked: true, rule: 'both agents picked it' };
  return { outcome, checked: true, rule: 'close reading' };
}

export async function triageList(list, ctx) {
  const numbers = list.entries.map((e) => e.entry);
  const pickers = await pool(['first', 'second'], ctx.width, async (who) => {
    const folder = join(ctx.workDir, list.id, who);
    const { mustOpen } = await pickFolder(folder, list, { second: who === 'second' });
    return ask(ctx, folder, 'pick', mustOpen, (text) => checkPicks(text, numbers));
  });
  const picked = (p, n) => !p.answer || p.answer.picks.has(n); // a picker that failed has cleared nothing
  const votes = (n) => pickers.filter((p) => picked(p, n)).length;
  const close = list.entries.filter((e) => votes(e.entry) > 0 || e.alarms.length >= CLOSE_ALARMS || !(e.name || e.picture));
  const batches = Array.from({ length: Math.ceil(close.length / CLOSE_BATCH) }, (_, i) => close.slice(i * CLOSE_BATCH, (i + 1) * CLOSE_BATCH));
  const closeReads = await pool([...batches.entries()], ctx.width, async ([i, entries]) => {
    const folder = join(ctx.workDir, list.id, `close-${i + 1}`);
    const { mustOpen, goodsKnown } = await closeFolder(folder, list, entries);
    return { entries, ...(await ask(ctx, folder, 'close', mustOpen, (text) => checkReadings(text, goodsKnown))) };
  });
  const readings = new Map(
    closeReads.flatMap(({ entries, answer, failure }) => entries.map((e) => [e.entry, answer ? { answer: answer.get(e.entry) } : { failure }])),
  );
  return {
    id: list.id,
    pickers: pickers.map(({ answer, ...rest }) => ({ ...rest, picks: answer && Object.fromEntries(answer.picks) })),
    closeReads: closeReads.map(({ answer, entries, ...rest }) => ({ ...rest, entries: entries.map((e) => e.entry) })),
    entries: list.entries.map((e) => {
      const n = e.entry;
      const reading = readings.get(n);
      return {
        entry: n,
        alarms: e.alarms.length,
        pickedBy: ['first', 'second'].filter((_, i) => pickers[i].answer?.picks.has(n)),
        leftOut: pickers.map((p) => p.answer?.leftOut.get(n) ?? null),
        reading,
        ...settle({ votes: votes(n), reading }),
      };
    }),
  };
}
