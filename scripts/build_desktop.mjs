#!/usr/bin/env node
/**
 * Pick the repository Python environment and run scripts/build_desktop.py.
 *
 * npm runs with a different PATH than the developer shell on Windows, so the
 * project virtualenv is preferred explicitly instead of relying on `python`.
 */
import { existsSync } from 'node:fs';
import { spawnSync } from 'node:child_process';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const args = process.argv.slice(2);

function findPython() {
  if (process.env.CRYPTALOOM_PYTHON) {
    const explicit = resolve(process.env.CRYPTALOOM_PYTHON);
    if (!existsSync(explicit)) throw new Error(`CRYPTALOOM_PYTHON not found: ${explicit}`);
    return explicit;
  }
  const virtualenv =
    process.platform === 'win32'
      ? join(root, '.venv', 'Scripts', 'python.exe')
      : join(root, '.venv', 'bin', 'python');
  if (existsSync(virtualenv)) return virtualenv;
  for (const name of ['python3', 'python']) {
    const probe = spawnSync(name, ['--version'], { stdio: 'ignore' });
    if (probe.status === 0) return name;
  }
  throw new Error('no Python found; create .venv or set CRYPTALOOM_PYTHON');
}

let python;
try {
  python = findPython();
} catch (error) {
  console.error(String(error.message ?? error));
  process.exit(1);
}

const result = spawnSync(python, [join(root, 'scripts', 'build_desktop.py'), ...args], {
  cwd: root,
  stdio: 'inherit',
});
if (result.error) {
  console.error(result.error.message);
  process.exit(1);
}
process.exit(result.status ?? 1);
