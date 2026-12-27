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

/** Collects decisions by entry number, and a problem for every number that is unknown, repeated or missing. */
function collector(numbers) {
  const problems = [];
  const answer = new Map();
  return {
    problems,
    take(item, decide) {
      const n = Number(item?.entry);
      if (!numbers.includes(n)) problems.push(`Entry ${item?.entry} does not belong there.`);
      else if (answer.has(n)) problems.push(`Entry ${n} appears twice.`);
      else answer.set(n, decide(n));
    },
    finish() {
      const missing = numbers.filter((n) => !answer.has(n));
      if (missing.length) problems.push(`These entries are missing: ${missing.join(', ')}.`);
      return problems.length ? { problems } : { answer, problems };
    },
  };
}

function kept(x, n, problems) {
  if (!KEPT.includes(x.outcome)) problems.push(`Entry ${n}: "outcome" must be one of ${KEPT.join(', ')}.`);
  for (const k of ['shared', 'note']) if (!filled(x[k])) problems.push(`Entry ${n}: "${k}" is missing or empty.`);
  return { outcome: x.outcome, shared: x.shared, note: x.note };
}

/** First agent: a Map of entry number to its decision. Every entry of the list has to be in it exactly once. */
export function checkFirst(text, entries) {
  const a = lastJson(text);
  if (!a) return { problems: [NO_JSON] };
  if (![a.kept, a.set_aside].every(Array.isArray)) return { problems: ['"kept" and "set_aside" must both be lists.'] };
  const { problems, take, finish } = collector(entries.map((e) => e.entry));
  for (const x of a.kept) take(x, (n) => kept(x, n, problems));
  for (const x of a.set_aside) {
    take(x, (n) => {
      const entry = entries.find((e) => e.entry === n);
      if (!filled(x.why)) problems.push(`Entry ${n}: "why" is missing or empty.`);
      if (!entry.name && !entry.picture) problems.push(`Entry ${n} has no name and no picture, so it can't be set aside.`);
      return { outcome: 'set_aside', why: x.why };
    });
  }
  return finish();
}

/**
 * Second agent: a Map of entry number to what it changes. `first` holds the first agent's decisions.
 * It can bring an entry back and it can doubt a kept one, but it can't drop anything.
 */
export function checkChallenge(text, first) {
  const a = lastJson(text);
  if (!a) return { problems: [NO_JSON] };
  if (![a.bring_back, a.stays_out, a.doubts].every(Array.isArray))
    return { problems: ['"bring_back", "stays_out" and "doubts" must all be lists.'] };
  const numbers = (isOut) => first.filter((e) => (e.outcome === 'set_aside') === isOut).map((e) => e.entry);
  const out = collector(numbers(true));
  for (const x of a.bring_back) out.take(x, (n) => ({ ...kept(x, n, out.problems), brought_back: true }));
  for (const n of a.stays_out) out.take({ entry: n }, () => ({}));
  const doubts = collector(numbers(false));
  for (const x of a.doubts) {
    doubts.take(x, (n) => {
      if (!filled(x.why)) doubts.problems.push(`Entry ${n}: "why" is missing or empty.`);
      return { doubt: x.why };
    });
  }
  const problems = [...doubts.problems];
  const { answer, problems: more } = out.finish();
  problems.push(...more);
  if (problems.length) return { problems };
  for (const x of a.doubts) answer.set(Number(x.entry), { doubt: x.why });
  return { answer, problems };
}
