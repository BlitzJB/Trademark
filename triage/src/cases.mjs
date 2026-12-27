// Turns a line of a cases file into the folder one reader works in.
// Each reader gets a folder of its own, so nobody can see another reader's answer unless we put it there.

import { copyFile, mkdir, readFile, rm, writeFile } from 'node:fs/promises';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const PROMPTS = join(dirname(fileURLToPath(import.meta.url)), '..', 'prompts');
const GUIDES = ['names.md', 'logos.md', 'goods.md'];
const known = (mark) => Boolean(mark.goods || mark.classes?.length);
const nothingFiled = (mark) => !mark.name && !mark.picture;

/** Reads a cases file (one JSON object per line). Picture paths are relative to the file. */
export async function loadCases(file) {
  const base = dirname(resolve(file));
  const lines = (await readFile(file, 'utf8')).split('\n').filter((l) => l.trim());
  return lines.map((line) => {
    const { id, client, application, alarms } = JSON.parse(line);
    if (!/^[\w-]+$/.test(id)) throw new Error(`Bad case id: ${id}`);
    const pictures = { 'client.png': client.picture, 'application.png': application.picture };
    for (const [k, v] of Object.entries(pictures)) if (v) pictures[k] = resolve(base, v);
    return {
      id,
      client,
      application,
      alarms,
      pictures,
      files: Object.keys(pictures).filter((k) => pictures[k]),
      goodsKnown: known(client) && known(application),
      unreadable: nothingFiled(client) || nothingFiled(application) ? 'a mark has no name and no picture' : undefined,
    };
  });
}

export async function makeFolder(workDir, c, role, readers) {
  const folder = join(workDir, c.id, role);
  await rm(folder, { recursive: true, force: true });
  await mkdir(join(folder, 'guide'), { recursive: true });
  const side = (mark, file) => ({
    name: mark.name ?? null,
    name_read_from_picture: mark.read ?? [],
    picture: mark.picture ? file : null,
    classes: mark.classes?.length ? mark.classes : 'unknown',
    goods: mark.goods ?? 'unknown',
  });
  const facts = { client: side(c.client, 'client.png'), application: side(c.application, 'application.png') };
  if (role !== 'second') facts.alarms = c.alarms; // the second reader has to find the likeness alone
  await writeFile(join(folder, 'case.json'), JSON.stringify(facts, null, 2));
  if (readers) await writeFile(join(folder, 'readers.json'), JSON.stringify(readers, null, 2));
  await Promise.all([
    ...c.files.map((f) => copyFile(c.pictures[f], join(folder, f))),
    ...GUIDES.map((g) => copyFile(join(PROMPTS, 'guide', g), join(folder, 'guide', g))),
  ]);
  return folder;
}

export async function promptFor(role) {
  const parts = await Promise.all(['common', role, 'answer'].map((p) => readFile(join(PROMPTS, `${p}.md`), 'utf8')));
  return parts.join('\n');
}
