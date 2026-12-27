// Reads and checks what a reader answered. Code decides whether an answer counts; the model never does.
// Every problem is worded so that it can be sent back to the reader.

export const KEPT = ['conflict', 'possible_conflict'];
const NO_JSON = 'There was no JSON object I could read.';

function lastJson(text) {
  const fenced = [...text.matchAll(/```(?:json)?\s*\n([\s\S]*?)```/g)].map((m) => m[1]);
  const start = text.indexOf('{');
  const candidates = [...fenced.reverse(), start < 0 ? '' : text.slice(start, text.lastIndexOf('}') + 1)];
  for (const c of candidates) {
    try {
      const value = JSON.parse(c);
      if (value && typeof value === 'object' && !Array.isArray(value)) return value;
    } catch {
      // try the next candidate
    }
  }
  return undefined;
}

const filled = (x) => typeof x === 'string' && x.trim() !== '';

/** A Map of entry number to its decision. Every entry of the list has to be in it exactly once. */
export function checkAnswer(text, entries) {
  const a = lastJson(text);
  if (!a) return { problems: [NO_JSON] };
  if (![a.kept, a.set_aside].every(Array.isArray)) return { problems: ['"kept" and "set_aside" must both be lists.'] };
  const problems = [];
  const answer = new Map();
  const take = (item, decide) => {
    const n = Number(item?.entry);
    const entry = entries.find((e) => e.entry === n);
    if (!entry) problems.push(`Entry ${item?.entry} is not in the list.`);
    else if (answer.has(n)) problems.push(`Entry ${n} appears twice.`);
    else answer.set(n, decide(n, entry));
  };
  for (const x of a.kept) {
    take(x, (n) => {
      if (!KEPT.includes(x.outcome)) problems.push(`Entry ${n}: "outcome" must be one of ${KEPT.join(', ')}.`);
      for (const k of ['shared', 'note']) if (!filled(x[k])) problems.push(`Entry ${n}: "${k}" is missing or empty.`);
      return { outcome: x.outcome, shared: x.shared, note: x.note };
    });
  }
  for (const x of a.set_aside) {
    take(x, (n, entry) => {
      if (!filled(x.why)) problems.push(`Entry ${n}: "why" is missing or empty.`);
      if (!entry.name && !entry.picture) problems.push(`Entry ${n} has no name and no picture, so it can't be set aside.`);
      return { outcome: 'set_aside', why: x.why };
    });
  }
  const missing = entries.map((e) => e.entry).filter((n) => !answer.has(n));
  if (missing.length) problems.push(`These entries are missing: ${missing.join(', ')}.`);
  return problems.length ? { problems } : { answer, problems };
}
