const path = require('node:path');
const fs = require('node:fs');
const { execFileSync } = require('node:child_process');
const { app } = require('electron');

function getRootDir() {
  return app.isPackaged ? process.resourcesPath : path.resolve(__dirname, '..');
}

function getBackendDir() {
  return path.join(getRootDir(), 'backend');
}

function getAssetsDir() {
  return path.join(getRootDir(), 'assets');
}

function getPluginTemplateDir() {
  return path.join(getRootDir(), 'chatgpt-plugin');
}

function getBundledBinDir() {
  if (app.isPackaged) {
    return path.join(process.resourcesPath, 'bin');
  }
  const key = `${process.platform}-${process.arch}`;
  return path.join(getRootDir(), 'resources', 'bin', key);
}

function getPythonBin() {
  const binDir = getBundledBinDir();
  const candidates = process.platform === 'win32'
    ? [
        path.join(binDir, 'python', 'python.exe'),
        path.join(binDir, 'python.exe'),
      ]
    : [
        path.join(binDir, 'python', 'bin', 'python3'),
        path.join(binDir, 'python', 'bin', 'python'),
      ];

  for (const c of candidates) {
    if (fs.existsSync(c)) return c;
  }

  // Dev fallback: system Python
  const sysNames = process.platform === 'win32' ? ['python.exe', 'py.exe'] : ['python3', 'python'];
  for (const name of sysNames) {
    try {
      execFileSync(name, ['--version'], { stdio: 'ignore', timeout: 3000 });
      return name;
    } catch {}
  }
  return process.platform === 'win32' ? 'python.exe' : 'python3';
}

function getCloudflaredBin() {
  const binDir = getBundledBinDir();
  const name = process.platform === 'win32' ? 'cloudflared.exe' : 'cloudflared';
  const bundled = path.join(binDir, name);
  if (fs.existsSync(bundled)) return bundled;

  try {
    execFileSync(name, ['--version'], { stdio: 'ignore', timeout: 3000 });
    return name;
  } catch {}
  return null;
}

function getOpenAiTunnelBin() {
  const binDir = getBundledBinDir();
  const name = process.platform === 'win32' ? 'tunnel-client.exe' : 'tunnel-client';
  const bundled = path.join(binDir, name);
  if (fs.existsSync(bundled)) return bundled;
  try {
    execFileSync(name, ['--version'], { stdio: 'ignore', timeout: 3000 });
    return name;
  } catch {}
  return null;
}

function getTailscaleBin() {
  const candidates = process.platform === 'win32'
    ? [
        'C:\\Program Files\\Tailscale\\tailscale.exe',
        'C:\\Program Files (x86)\\Tailscale\\tailscale.exe',
        'tailscale.exe',
      ]
    : [
        '/Applications/Tailscale.app/Contents/MacOS/Tailscale',
        '/opt/homebrew/bin/tailscale',
        '/usr/local/bin/tailscale',
        '/usr/bin/tailscale',
        'tailscale',
      ];
  for (const c of candidates) {
    if ((c.includes('/') || c.includes('\\')) && !fs.existsSync(c)) continue;
    try {
      execFileSync(c, ['version'], { stdio: 'ignore', timeout: 3000, windowsHide: true });
      return c;
    } catch {}
  }
  return null;
}

function getDataDir() {
  const base = path.join(app.getPath('userData'), 'data');
  for (const sub of ['config', 'state', path.join('state', 'media'), 'logs', 'exports']) {
    fs.mkdirSync(path.join(base, sub), { recursive: true });
  }
  return base;
}

module.exports = {
  getRootDir,
  getBackendDir,
  getAssetsDir,
  getPluginTemplateDir,
  getBundledBinDir,
  getPythonBin,
  getCloudflaredBin,
  getOpenAiTunnelBin,
  getTailscaleBin,
  getDataDir,
};
