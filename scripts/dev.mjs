import { spawn } from 'node:child_process';
import fs from 'node:fs';
import net from 'node:net';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const rootDir = path.resolve(__dirname, '..');
const isWin = process.platform === 'win32';

const backendDir = path.join(rootDir, 'backend');
const frontendDir = path.join(rootDir, 'frontend');

const venvPython = isWin
  ? path.join(backendDir, '.venv', 'Scripts', 'python.exe')
  : path.join(backendDir, '.venv', 'bin', 'python');

const pythonBin = fs.existsSync(venvPython) ? venvPython : isWin ? 'python' : 'python3';

function checkTcpPort(host, port, timeoutMs = 800) {
  return new Promise((resolve) => {
    const socket = new net.Socket();
    socket.setTimeout(timeoutMs);
    socket.once('connect', () => {
      socket.destroy();
      resolve(true);
    });
    socket.once('timeout', () => {
      socket.destroy();
      resolve(false);
    });
    socket.once('error', () => {
      socket.destroy();
      resolve(false);
    });
    socket.connect(port, host);
  });
}

function spawnService(name, command, args, cwd, colorCode, extraEnv = {}, useShell = false) {
  const proc = spawn(command, args, {
    cwd,
    shell: useShell,
    stdio: ['inherit', 'pipe', 'pipe'],
    env: { ...process.env, ...extraEnv },
  });

  const prefix = `\x1b[${colorCode}m[${name}]\x1b[0m `;
  proc.stdout.on('data', (chunk) => {
    const lines = chunk.toString().split(/\r?\n/);
    for (const line of lines) {
      if (line.length > 0) process.stdout.write(`${prefix}${line}\n`);
    }
  });
  proc.stderr.on('data', (chunk) => {
    const lines = chunk.toString().split(/\r?\n/);
    for (const line of lines) {
      if (line.length > 0) process.stderr.write(`${prefix}${line}\n`);
    }
  });

  return proc;
}

const dockerPostgresUp = await checkTcpPort('127.0.0.1', 5433);
const dbUrl =
  process.env.DATABASE_URL ||
  (dockerPostgresUp
    ? 'postgresql+psycopg://pulseops:pulseops_dev_password@127.0.0.1:5433/pulseops'
    : 'sqlite:///./pulseops_local.db');

console.log(
  `Starting PulseOps Backend (port 8000, DB: ${
    dockerPostgresUp ? 'Docker PostgreSQL :5433' : 'Local SQLite'
  }) and Frontend (port 5173)...`
);

const backend = spawnService(
  'backend',
  pythonBin,
  ['-m', 'uvicorn', 'app.main:app', '--reload', '--port', '8000'],
  backendDir,
  '36',
  { DATABASE_URL: dbUrl },
  false
);

const frontend = isWin
  ? spawnService('frontend', 'cmd.exe', ['/c', 'npm', 'run', 'dev'], frontendDir, '35', {}, false)
  : spawnService('frontend', 'npm', ['run', 'dev'], frontendDir, '35', {}, false);

function shutdown() {
  backend.kill();
  frontend.kill();
  process.exit(0);
}

process.on('SIGINT', shutdown);
process.on('SIGTERM', shutdown);

backend.on('exit', (code) => {
  if (code !== null && code !== 0) {
    console.error(`[backend] exited with code ${code}`);
  }
});

frontend.on('exit', (code) => {
  if (code !== null && code !== 0) {
    console.error(`[frontend] exited with code ${code}`);
  }
});
