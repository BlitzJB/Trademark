// At most two agents for one client. The first reads everything the alarms flagged for that client in a week and decides.
// The second gets those decisions and attacks them, above all what was dropped. Each one shuts down when it is done.
// This file knows nothing about which model answers. `openReader` supplies that (see readers/).

import { writeFile } from 'node:fs/promises';
import { join } from 'node:path';
import { checkChallenge, checkFirst } from './answers.mjs';
import { makeFolder, prompt } from './lists.mjs';

/** The run has to stop (plan limit, sign-in, setup). The list is left undone, not judged. */
export class StopRun extends Error {}

/** Asks the agent, and once more if the answer can't be used. Gives {answer} or {failure}; throws only StopRun. */
async function ask(openReader, folder, job, mustOpen, check) {
  const record = { ms: 0, asks: 0, opened: [], raw: [] };
  let session;
  try {
    session = await openReader({ folder });
    let message = await prompt(job);
    for (;;) {
      const turn = await session.ask(message);
      record.asks++;
      record.ms += turn.ms;
      record.raw.push(turn.text);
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

/** The first agent. If it fails, every entry goes up to the lawyer as not checked. */
export async function triageList(list, { workDir, openReader }) {
  const folder = join(workDir, list.id);
  const mustOpen = await makeFolder(folder, list);
  const { answer, ...session } = await ask(openReader, folder, 'triage', mustOpen, (text) => checkFirst(text, list.entries));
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

/** The second agent, on the first one's result. If it fails, the first one's decisions stand and `challenge.failure` says so. */
export async function challengeList(list, first, { workDir, openReader }) {
  if (first.session.failure) return first; // everything goes up already
  const folder = join(workDir, `${list.id}-challenge`);
  const mustOpen = await makeFolder(folder, list);
  const kept = first.entries.filter((e) => e.outcome !== 'set_aside').map(({ entry, outcome, shared, note }) => ({ entry, outcome, shared, note }));
  const setAside = first.entries.filter((e) => e.outcome === 'set_aside').map(({ entry, why }) => ({ entry, why }));
  await writeFile(join(folder, 'first.json'), JSON.stringify({ kept, set_aside: setAside }, null, 1));
  const { answer, ...challenge } = await ask(openReader, folder, 'challenge', [...mustOpen, 'first.json'], (text) => checkChallenge(text, first.entries));
  return { ...first, challenge, entries: first.entries.map((e) => ({ ...e, ...answer?.get(e.entry) })) };
}
