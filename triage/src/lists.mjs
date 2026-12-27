// Turns one client's list into the folder its agent works in.
//
// A lists file has one JSON object per line, for one client's week (see make_lists.py):
//   {id, client: {goods, classes, marks: [{name, read, picture}]}, entries: [{entry, name, read, goods, classes, picture, alarms}], sheets: []}
// Picture paths are relative to the file.

import { copyFile, mkdir, readFile, rm, writeFile } from 'node:fs/promises';
import { basename, dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const PROMPTS = join(dirname(fileURLToPath(import.meta.url)), '..', 'prompts');
const GUIDES = ['names.md', 'logos.md', 'goods.md'];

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

export const prompt = async () =>
  (await Promise.all(['rules', 'triage'].map((p) => readFile(join(PROMPTS, `${p}.md`), 'utf8')))).join('\n');

const facts = (x, picture) => ({
  name: x.name ?? null,
  name_read_from_picture: x.read ?? [],
  picture: picture ?? null,
});
const goods = (x) => ({ classes: x.classes?.length ? x.classes : 'unknown', goods: x.goods ?? 'unknown' });

/** Fills the folder. Gives the files the agent has to open. */
export async function makeFolder(folder, list) {
  const pictures = {};
  const add = (file, picture) => {
    if (!picture) return undefined;
    pictures[file] = picture;
    return file;
  };
  const marks = list.client.marks.map((m, i) => facts(m, add(`client-${i + 1}.png`, m.picture)));
  for (const s of list.sheets) add(basename(s), s);
  const mustOpen = Object.keys(pictures);
  const entries = list.entries.map((e) => ({
    entry: e.entry,
    ...facts(e, add(`logos/${e.entry}.png`, e.picture)),
    ...goods(e),
    alarms: e.alarms,
  }));

  await rm(folder, { recursive: true, force: true });
  await mkdir(join(folder, 'guide'), { recursive: true });
  await mkdir(join(folder, 'logos'));
  await writeFile(join(folder, 'list.json'), JSON.stringify({ client: { ...goods(list.client), marks }, pictures: mustOpen, entries }, null, 1));
  await Promise.all([
    ...Object.entries(pictures).map(([to, from]) => copyFile(resolve(list.base, from), join(folder, to))),
    ...GUIDES.map((g) => copyFile(join(PROMPTS, 'guide', g), join(folder, 'guide', g))),
  ]);
  return ['list.json', ...mustOpen];
}
