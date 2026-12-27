import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const desktopDir = path.resolve(__dirname, '..');
const parentRoot = path.resolve(desktopDir, '..');
const repoRoot = fs.existsSync(path.join(parentRoot, 'src'))
  ? parentRoot
  : path.join(parentRoot, 'public-github');
const backendDir = path.join(desktopDir, 'backend');
const backendSrcDir = path.join(backendDir, 'src');

fs.mkdirSync(backendSrcDir, { recursive: true });

for (const oldEntry of fs.readdirSync(backendSrcDir)) {
  if (oldEntry.endsWith('.py') || oldEntry.endsWith('.mjs')) {
    fs.rmSync(path.join(backendSrcDir, oldEntry), { force: true });
  }
}

// Copy clean backend source files from repoRoot/src (excluding __pycache__ and *.pyc)
for (const entry of fs.readdirSync(path.join(repoRoot, 'src'))) {
  if (entry === '__pycache__' || entry.endsWith('.pyc')) continue;
  const srcPath = path.join(repoRoot, 'src', entry);
  if (fs.statSync(srcPath).isFile()) {
    fs.copyFileSync(srcPath, path.join(backendSrcDir, entry));
  }
}

for (const file of ['package.json', 'package-lock.json']) {
  fs.copyFileSync(path.join(repoRoot, file), path.join(backendDir, file));
}

if (!fs.existsSync(path.join(backendDir, 'node_modules'))) {
  console.log('Installing backend Node dependencies (zca-js)...');
  const cleanEnv = { ...process.env };
  delete cleanEnv.npm_config_allow_scripts;
  execFileSync('npm', ['ci', '--no-audit', '--no-fund'], {
    cwd: backendDir,
    stdio: 'inherit',
    env: cleanEnv,
  });
}

console.log(`Synced backend source from ${repoRoot}/src into ${backendDir}`);
