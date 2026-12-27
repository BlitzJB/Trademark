// Reads and checks what a reader answered. Code decides whether an answer counts; the model never does.
// Every problem is worded so that it can be sent back to the reader.

export const OUTCOMES = ['conflict', 'possible_conflict', 'set_aside'];
export const REASONS = ['misread', 'ordinary_word', 'distant_goods'];
const TEXTS = ['client_reads', 'application_reads', 'shared_feature', 'goods', 'for_client', 'against', 'note'];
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

/** Answer of a picker: {picks, leftOut} as Maps of entry number to reason. */
export function checkPicks(text, entries) {
  const a = lastJson(text);
  if (!a) return { problems: [NO_JSON] };
  if (![a.picks, a.left_out].every(Array.isArray)) return { problems: ['"picks" and "left_out" must both be lists.'] };
  const problems = [];
  const seen = new Set();
  const read = (list) =>
    new Map(
      list.map((x) => {
        const n = Number(x?.entry);
        if (!entries.includes(n)) problems.push(`Entry ${x?.entry} is not in the list.`);
        else if (seen.has(n)) problems.push(`Entry ${n} appears twice.`);
        else if (typeof x.why !== 'string' || !x.why.trim()) problems.push(`Entry ${n} has no reason.`);
        seen.add(n);
        return [n, x?.why];
      }),
    );
  const answer = { picks: read(a.picks), leftOut: read(a.left_out) };
  const missing = entries.filter((n) => !seen.has(n));
  if (missing.length) problems.push(`These entries are missing: ${missing.join(', ')}.`);
  return problems.length ? { problems } : { answer, problems };
}

/** Answer of a close reading: a Map of entry number to its reading. `goodsKnown` is a Map of every entry asked about. */
export function checkReadings(text, goodsKnown) {
  const a = lastJson(text);
  if (!a) return { problems: [NO_JSON] };
  if (!Array.isArray(a.readings)) return { problems: ['"readings" must be a list.'] };
  const problems = [];
  const answer = new Map();
  for (const r of a.readings) {
    const n = Number(r?.entry);
    if (!goodsKnown.has(n)) problems.push(`Entry ${r?.entry} was not asked about.`);
    else if (answer.has(n)) problems.push(`Entry ${n} appears twice.`);
    else {
      problems.push(...readingProblems(r, goodsKnown.get(n)).map((p) => `Entry ${n}: ${p}`));
      answer.set(n, r);
    }
  }
  const missing = [...goodsKnown.keys()].filter((n) => !answer.has(n));
  if (missing.length) problems.push(`These entries are missing: ${missing.join(', ')}.`);
  return problems.length ? { problems } : { answer, problems };
}

function readingProblems(a, goodsKnown) {
  const problems = [];
  if (!OUTCOMES.includes(a.outcome)) problems.push(`"outcome" must be one of ${OUTCOMES.join(', ')}.`);
  if (a.outcome === 'set_aside') {
    if (!REASONS.includes(a.set_aside_reason)) problems.push(`"set_aside" needs a "set_aside_reason" of ${REASONS.join(', ')}.`);
    if (a.set_aside_reason === 'distant_goods' && !goodsKnown)
      problems.push('"distant_goods" cannot be used, because the goods of one side are unknown. Decide again.');
  } else if (a.set_aside_reason) problems.push('"set_aside_reason" must be null unless the outcome is "set_aside".');
  for (const k of TEXTS) if (typeof a[k] !== 'string' || !a[k].trim()) problems.push(`"${k}" is missing or empty.`);
  if (!Array.isArray(a.missing)) problems.push('"missing" must be a list.');
  if (typeof a.recognised !== 'boolean') problems.push('"recognised" must be true or false.');
  return problems;
}
