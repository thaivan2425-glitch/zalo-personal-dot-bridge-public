import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const rootDir = path.resolve(__dirname, '..');
const binRoot = path.join(rootDir, 'resources', 'bin');
const cacheDir = path.join(rootDir, '.runtime-cache');

fs.mkdirSync(cacheDir, { recursive: true });
fs.mkdirSync(path.join(binRoot, 'darwin-arm64'), { recursive: true });
fs.mkdirSync(path.join(binRoot, 'win32-x64'), { recursive: true });

async function fetchJson(url) {
  const res = await fetch(url, {
    headers: { 'User-Agent': 'zalo-dot-desktop-builder/1.0' },
  });
  if (!res.ok) throw new Error(`HTTP ${res.status} fetching ${url}`);
  return res.json();
}

function downloadFile(url, dest) {
  if (fs.existsSync(dest) && fs.statSync(dest).size > 1024 * 100) {
    console.log(`  [cached] ${path.basename(dest)}`);
    return;
  }
  console.log(`  [downloading] ${path.basename(dest)} ...`);
  execFileSync('curl', ['-fsSL', '-L', '--retry', '3', '-o', dest, url], { stdio: 'inherit' });
}

async function bundleCloudflared() {
  console.log('==> Bundling cloudflared (macOS arm64 & Windows x64)...');
  const rel = await fetchJson('https://api.github.com/repos/cloudflare/cloudflared/releases/latest');
  const assets = rel.assets || [];

  const macAsset = assets.find((a) => a.name === 'cloudflared-darwin-arm64.tgz');
  const winAsset = assets.find((a) => a.name === 'cloudflared-windows-amd64.exe');
  if (!macAsset || !winAsset) {
    throw new Error('Could not find cloudflared release assets');
  }

  // macOS arm64
  const macTarget = path.join(binRoot, 'darwin-arm64', 'cloudflared');
  if (!fs.existsSync(macTarget)) {
    const macTgz = path.join(cacheDir, macAsset.name);
    downloadFile(macAsset.browser_download_url, macTgz);
    execFileSync('tar', ['-xzf', macTgz, '-C', path.join(binRoot, 'darwin-arm64')], { stdio: 'inherit' });
    fs.chmodSync(macTarget, 0o755);
  } else {
    console.log('  [ready] darwin-arm64/cloudflared');
  }

  // Windows x64
  const winTarget = path.join(binRoot, 'win32-x64', 'cloudflared.exe');
  if (!fs.existsSync(winTarget)) {
    downloadFile(winAsset.browser_download_url, winTarget);
  } else {
    console.log('  [ready] win32-x64/cloudflared.exe');
  }
}

async function bundlePython() {
  console.log('==> Bundling standalone Python 3.12 (macOS arm64 & Windows x64)...');
  const rel = await fetchJson('https://api.github.com/repos/astral-sh/python-build-standalone/releases/latest');
  const assets = rel.assets || [];

  const macAsset = assets.find((a) =>
    /^cpython-3\.12\.\d+\+.*-aarch64-apple-darwin-install_only_stripped\.tar\.gz$/.test(a.name)
  ) || assets.find((a) =>
    /^cpython-3\.12\.\d+\+.*-aarch64-apple-darwin-install_only\.tar\.gz$/.test(a.name)
  );

  const winAsset = assets.find((a) =>
    /^cpython-3\.12\.\d+\+.*-x86_64-pc-windows-msvc-install_only_stripped\.tar\.gz$/.test(a.name)
  ) || assets.find((a) =>
    /^cpython-3\.12\.\d+\+.*-x86_64-pc-windows-msvc-install_only\.tar\.gz$/.test(a.name)
  );

  if (!macAsset || !winAsset) {
    throw new Error('Could not find python-build-standalone 3.12 assets for darwin-arm64 / win32-x64');
  }

  // macOS arm64
  const macPyDir = path.join(binRoot, 'darwin-arm64', 'python');
  if (!fs.existsSync(path.join(macPyDir, 'bin', 'python3'))) {
    const macTar = path.join(cacheDir, macAsset.name);
    downloadFile(macAsset.browser_download_url, macTar);
    fs.rmSync(macPyDir, { recursive: true, force: true });
    execFileSync('tar', ['-xzf', macTar, '-C', path.join(binRoot, 'darwin-arm64')], { stdio: 'inherit' });
    // Trim unneeded test/idle/ensurepip/tkinter files to keep installer lean
    for (const relTrim of ['lib/python3.12/test', 'lib/python3.12/idlelib', 'lib/python3.12/ensurepip', 'lib/python3.12/tkinter', 'lib/python3.12/turtledemo']) {
      fs.rmSync(path.join(macPyDir, relTrim), { recursive: true, force: true });
    }
  } else {
    console.log('  [ready] darwin-arm64/python');
  }

  // Windows x64
  const winPyDir = path.join(binRoot, 'win32-x64', 'python');
  if (!fs.existsSync(path.join(winPyDir, 'python.exe'))) {
    const winTar = path.join(cacheDir, winAsset.name);
    downloadFile(winAsset.browser_download_url, winTar);
    fs.rmSync(winPyDir, { recursive: true, force: true });
    execFileSync('tar', ['-xzf', winTar, '-C', path.join(binRoot, 'win32-x64')], { stdio: 'inherit' });
    for (const relTrim of ['Lib/test', 'Lib/idlelib', 'Lib/ensurepip', 'Lib/tkinter', 'Lib/turtledemo']) {
      fs.rmSync(path.join(winPyDir, relTrim), { recursive: true, force: true });
    }
  } else {
    console.log('  [ready] win32-x64/python');
  }
}

async function main() {
  await bundleCloudflared();
  await bundlePython();

  // Verify macOS bundled binaries work natively right now
  const pyVer = execFileSync(path.join(binRoot, 'darwin-arm64', 'python', 'bin', 'python3'), ['--version'], { encoding: 'utf8' }).trim();
  const cfVer = execFileSync(path.join(binRoot, 'darwin-arm64', 'cloudflared'), ['--version'], { encoding: 'utf8' }).trim();
  console.log(`Verified darwin-arm64: ${pyVer} | ${cfVer}`);
  console.log(`Verified win32-x64 files present: python.exe=${fs.existsSync(path.join(binRoot, 'win32-x64', 'python', 'python.exe'))}, cloudflared.exe=${fs.existsSync(path.join(binRoot, 'win32-x64', 'cloudflared.exe'))}`);
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
