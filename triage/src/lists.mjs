// Turns one client's list into the folders the readers work in. Each reader gets a folder of its own,
// so nobody can see another reader's answer.
//
// A lists file has one JSON object per line, for one part of one client's week (see make_lists.py):
//   {id, client: {goods, classes, marks: [{name, read, picture}]}, entries: [{entry, name, read, goods, classes, picture, alarms}], sheets: []}
// Picture paths are relative to the file.

import { copyFile, mkdir, readFile, rm, writeFile } from 'node:fs/promises';
import { basename, dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const PROMPTS = join(dirname(fileURLToPath(import.meta.url)), '..', 'prompts');
const GUIDES = ['names.md', 'logos.md', 'goods.md'];
const known = (x) => Boolean(x.goods || x.classes?.length);

export async function loadLists(file) {
  const base = dirname(resolve(file));
  const lines = (await readFile(file, 'utf8')).split('\n').filter((l) => l.trim());
  return lines.map((line) => {
    const list = JSON.parse(line);
    if (!/^[\w-]+$/.test(list.id)) throw new Error(`Bad list id: ${list.id}`);
    if (new Set(list.entries.map((e) => e.entry)).size !== list.entries.length) throw new Error(`${list.id}: an entry number is used twice`);
    return { ...list, base };
  });
}

export const promptFor = async (job) =>
  (await Promise.all(['rules', job].map((p) => readFile(join(PROMPTS, `${p}.md`), 'utf8')))).join('\n');

const facts = (x, picture) => ({
  name: x.name ?? null,
  name_read_from_picture: x.read ?? [],
  picture: picture ?? null,
});
const goods = (x) => ({ classes: x.classes?.length ? x.classes : 'unknown', goods: x.goods ?? 'unknown' });

async function fill(folder, base, name, data, pictures) {
  await rm(folder, { recursive: true, force: true });
  await mkdir(join(folder, 'guide'), { recursive: true });
  await mkdir(join(folder, 'logos'));
  await writeFile(join(folder, name), JSON.stringify(data, null, 1));
  await Promise.all([
    ...Object.entries(pictures).map(([to, from]) => copyFile(resolve(base, from), join(folder, to))),
    ...GUIDES.map((g) => copyFile(join(PROMPTS, 'guide', g), join(folder, 'guide', g))),
  ]);
}

/** Folder for one picker. The second one gets the list backwards and is not told what the alarms noticed. */
export async function pickFolder(folder, list, { second }) {
  const pictures = {};
  const marks = list.client.marks.map((m, i) => {
    const file = m.picture && `client-${i + 1}.png`;
    if (file) pictures[file] = m.picture;
    return facts(m, file);
  });
  for (const s of list.sheets) pictures[basename(s)] = s;
  const mustOpen = Object.keys(pictures);
  const entries = list.entries.map((e) => {
    const file = e.picture && `logos/${e.entry}.png`;
    if (file) pictures[file] = e.picture;
    return { entry: e.entry, ...facts(e, file), ...goods(e), ...(second ? {} : { alarms: e.alarms }) };
  });
  if (second) entries.reverse();
  await fill(folder, list.base, 'list.json', { client: { ...goods(list.client), marks }, pictures: mustOpen, entries }, pictures);
  return { mustOpen: ['list.json', ...mustOpen] };
}

/** Folder for a close reading of the doubtful entries, all against the client's marks. */
export async function closeFolder(folder, list, entries) {
  const pictures = {};
  const add = (file, picture) => {
    if (!picture) return undefined;
    pictures[file] = picture;
    return file;
  };
  const marks = list.client.marks.map((m, i) => facts(m, add(`client-${i + 1}.png`, m.picture)));
  const applications = entries.map((e) => ({
    entry: e.entry,
    ...facts(e, add(`logos/${e.entry}.png`, e.picture)),
    ...goods(e),
    alarms: e.alarms,
  }));
  await fill(folder, list.base, 'cases.json', { client: { ...goods(list.client), marks }, applications }, pictures);
  const goodsKnown = new Map(entries.map((e) => [e.entry, known(list.client) && known(e)]));
  return { mustOpen: ['cases.json', ...Object.keys(pictures)], goodsKnown };
}
