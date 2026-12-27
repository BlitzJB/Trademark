// One agent for one client: it reads everything the alarms flagged for that client in a week, decides, and shuts down.
// This file knows nothing about which model answers. `openReader` supplies that (see readers/).

import { join } from 'node:path';
import { checkAnswer } from './answers.mjs';
import { makeFolder, prompt } from './lists.mjs';

/** The run has to stop (plan limit, sign-in, setup). The list is left undone, not judged. */
export class StopRun extends Error {}

/** Asks the agent, and once more if the answer can't be used. Gives {answer} or {failure}; throws only StopRun. */
async function ask(openReader, folder, mustOpen, entries) {
  const record = { ms: 0, asks: 0, opened: [], raw: [] };
  let session;
  try {
    session = await openReader({ folder });
    let message = await prompt();
    for (;;) {
      const turn = await session.ask(message);
      record.asks++;
      record.ms += turn.ms;
      record.raw.push(turn.text);
      record.opened = [...new Set([...record.opened, ...turn.opened])];
      const { answer, problems } = checkAnswer(turn.text, entries);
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

/** If the agent fails, every entry goes up to the lawyer as not checked. */
export async function triageList(list, { workDir, openReader }) {
  const folder = join(workDir, list.id);
  const mustOpen = await makeFolder(folder, list);
  const { answer, ...session } = await ask(openReader, folder, mustOpen, list.entries);
  return {
    id: list.id,
    session,
    entries: list.entries.map((e) => ({
      entry: e.entry,
      alarms: e.alarms.length,
      checked: Boolean(answer),
      ...(answer?.get(e.entry) ?? { outcome: 'possible_conflict' }),
    })),
  };
}
