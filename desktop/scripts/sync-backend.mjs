import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const desktopDir = path.resolve(__dirname, '..');
const repoRoot = path.resolve(desktopDir, '..');
const backendDir = path.join(desktopDir, 'backend');
const backendSrcDir = path.join(backendDir, 'src');

fs.mkdirSync(backendSrcDir, { recursive: true });

// Copy clean backend source files from repo root ../src (excluding __pycache__ and *.pyc)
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
  execFileSync('npm', ['ci', '--ignore-scripts', '--no-audit', '--no-fund'], {
    cwd: backendDir,
    stdio: 'inherit',
  });
}

console.log(`Synced backend source into ${backendDir}`);
