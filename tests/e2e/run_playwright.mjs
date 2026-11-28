import { spawn } from 'node:child_process';
import { createConnection, createServer } from 'node:net';
import { resolve } from 'node:path';
import process from 'node:process';

const taskkill = resolve(process.env.SystemRoot ?? 'C:\\Windows', 'System32/taskkill.exe');

const root = resolve(import.meta.dirname, '../..');
const windows = process.platform === 'win32';
// Alternate fixtures (for example the UI smoke corpus) reuse this runner by
// naming their server script and the project it registers.
const fixtureScript = process.env.CRYPTALOOM_E2E_FIXTURE ?? 'tests/e2e/serve_demo_fixture.py';
const fixtureProjectName = process.env.CRYPTALOOM_E2E_PROJECT ?? '[FIXTURE] v05-playwright';
const python =
  process.env.CRYPTALOOM_PYTHON ?? (windows ? resolve(root, '.venv/Scripts/python.exe') : 'python');
const children = [];

function freePort() {
  return new Promise((resolvePort, reject) => {
    const server = createServer();
    server.once('error', reject);
    server.listen(0, '127.0.0.1', () => {
      const address = server.address();
      const port = typeof address === 'object' && address ? address.port : 0;
      server.close(() => resolvePort(port));
    });
  });
}

function start(command, args, env = {}) {
  const child = spawn(command, args, {
    cwd: root,
    env: { ...process.env, ...env },
    stdio: 'inherit',
    detached: !windows,
  });
  children.push(child);
  return child;
}

async function waitFor(url, child) {
  const { hostname, port } = new URL(url);
  const deadline = Date.now() + 90_000;
  while (Date.now() < deadline) {
    if (child.exitCode !== null)
      throw new Error(`service for ${url} exited with ${child.exitCode}`);
    const listening = await new Promise((resolveListen) => {
      const socket = createConnection({ host: hostname, port: Number(port) });
      socket.setTimeout(1_000);
      socket.once('connect', () => {
        socket.destroy();
        resolveListen(true);
      });
      socket.once('timeout', () => {
        socket.destroy();
        resolveListen(false);
      });
      socket.once('error', () => resolveListen(false));
    });
    if (listening) return;
    await new Promise((resolveWait) => setTimeout(resolveWait, 250));
  }
  throw new Error(`timed out waiting for ${url}`);
}

async function waitForFixture(url, child) {
  const { hostname, port } = new URL(url);
  const deadline = Date.now() + 30_000;
  while (Date.now() < deadline) {
    if (child.exitCode !== null) throw new Error(`fixture exited with ${child.exitCode}`);
    try {
      const response = await fetch(`http://${hostname}:${port}/api/projects`, {
        signal: AbortSignal.timeout(1_000),
      });
      if (response.ok) {
        const projects = await response.json();
        if (
          Array.isArray(projects) &&
          projects.some((project) => project?.name === fixtureProjectName)
        ) {
          return;
        }
      }
    } catch {
      // The fixture may still be starting; retry until the deadline.
    }
    await new Promise((resolveWait) => setTimeout(resolveWait, 250));
  }
  throw new Error(`timed out waiting for the isolated fixture at ${url}`);
}

async function stop(child) {
  if (!child || child.exitCode !== null || child.signalCode !== null) return;
  if (windows) {
    await new Promise((resolveStop) => {
      const killer = spawn(taskkill, ['/pid', String(child.pid), '/T', '/F'], { stdio: 'ignore' });
      killer.once('exit', resolveStop);
      killer.once('error', resolveStop);
    });
  } else {
    try {
      process.kill(-child.pid, 'SIGTERM');
    } catch {
      // The process already exited.
    }
  }
}

let exitCode = 1;
try {
  const fixturePort = Number(process.env.CRYPTALOOM_E2E_PORT || (await freePort()));
  process.env.CRYPTALOOM_E2E_PORT = String(fixturePort);
  const backend = start(python, [fixtureScript], {
    PYTHONPATH: 'src',
    CRYPTALOOM_E2E_PORT: String(fixturePort),
  });
  await waitForFixture(`http://127.0.0.1:${fixturePort}/api/health`, backend);
  const frontend = start(process.execPath, [
    'node_modules/vite/bin/vite.js',
    'apps/web',
    '--config',
    'apps/web/vite.config.ts',
    '--host=127.0.0.1',
    '--port=5173',
    '--strictPort',
  ]);
  await waitFor('http://127.0.0.1:5173', frontend);

  exitCode = await new Promise((resolveRun, rejectRun) => {
    const runner = spawn(
      process.execPath,
      ['node_modules/@playwright/test/cli.js', 'test', ...process.argv.slice(2)],
      { cwd: root, env: process.env, stdio: 'inherit' },
    );
    runner.once('exit', (code, signal) => resolveRun(code ?? (signal ? 1 : 0)));
    runner.once('error', rejectRun);
  });
} catch (error) {
  console.error(error);
} finally {
  await Promise.all(children.map(stop));
}

process.exitCode = exitCode;
