// Readers that are Claude Code sessions, run through claude-code-driver. Development only: live use goes through an API.
// A reader for another model needs the same shape: open({folder}) gives {ask(message), close()}.

import { mkdir, realpath, writeFile } from 'node:fs/promises';
import { join, relative, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
import { StopRun } from '../flow.mjs';

// Failures that every later session would meet as well. Anything else is about one pair, which then goes to the lawyer.
const STOPS = new Set(['E_CONFIG', 'E_ENVIRONMENT', 'E_VERSION_MISMATCH', 'E_AUTH', 'E_TRUST_REQUIRED', 'E_HOOKS_UNAVAILABLE', 'E_USAGE_LIMIT', 'E_SECURITY']);
const stopOr = (e) => (STOPS.has(e?.code) ? new StopRun(`${e.code}: ${e.message}`, { cause: e }) : e);

// Claude Code runs harmless shell commands such as `cat` without asking the driver, so `allowRead` does not see them.
// A project setting takes these tools away, which also makes sure that every opened file shows up as a Read.
const NO_TOOLS = { permissions: { deny: ['Bash', 'Write', 'Edit', 'NotebookEdit', 'WebFetch', 'WebSearch', 'Agent', 'Task'] } };

export async function driverReaders({ driverDir, model, effort }) {
  const { ClaudeSession } = await import(pathToFileURL(join(driverDir, 'dist/api/index.js')).href);
  const start = async (cwd) => {
    try {
      return await ClaudeSession.start({
        cwd,
        model,
        effort,
        permissions: 'allowRead', // Read, Glob and Grep inside the folder; everything else is refused
        usageLimit: { autoResume: false },
        env: { set: { CLAUDE_CODE_DISABLE_AUTO_MEMORY: '1' } },
      });
    } catch (e) {
      throw stopOr(e);
    }
  };

  return {
    async openReader({ folder }) {
      const root = await realpath(folder);
      await mkdir(join(root, '.claude'), { recursive: true });
      await writeFile(join(root, '.claude/settings.json'), JSON.stringify(NO_TOOLS));
      const session = await start(root);
      return {
        async ask(message) {
          const r = await session.send(message).done;
          if (r.outcome !== 'completed') throw stopOr(r.error ?? new Error(`the turn ended ${r.outcome}`));
          if (r.refused) throw new Error('the model refused');
          const opened = r.tools
            .filter((t) => t.name === 'Read' && t.state === 'succeeded')
            .map((t) => String(t.input?.file_path ?? ''))
            .map((p) => relative(root, resolve(root, p)));
          return { text: r.text, ms: r.durationMs, opened };
        },
        close: () => session.close(),
      };
    },
    /** Percent of the plan used: {session, week}. Makes no model call. */
    async usage(cwd) {
      const session = await start(await realpath(cwd));
      try {
        const u = await session.usage();
        return { session: u.session?.usedPct, week: u.week?.usedPct };
      } catch (e) {
        throw new StopRun(`could not read the plan's usage: ${e.message}`, { cause: e });
      } finally {
        await session.close();
      }
    },
  };
}
