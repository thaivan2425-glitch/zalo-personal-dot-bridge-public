const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const { getDataDir } = require('./runtime');

function safeWriteJson(filePath, data, mode = 0o600) {
  fs.mkdirSync(path.dirname(filePath), { recursive: true });
  fs.writeFileSync(filePath, JSON.stringify(data, null, 2) + '\n', { encoding: 'utf8' });
  if (process.platform !== 'win32') {
    try { fs.chmodSync(filePath, mode); } catch {}
  }
}

function loadJson(filePath, fallback) {
  try {
    if (fs.existsSync(filePath)) {
      return JSON.parse(fs.readFileSync(filePath, 'utf8'));
    }
  } catch {}
  return fallback;
}

function randomToken(bytes = 32) {
  return crypto.randomBytes(bytes).toString('hex');
}

function ensureConfig() {
  const dataDir = getDataDir();
  const configDir = path.join(dataDir, 'config');
  const stateDir = path.join(dataDir, 'state');

  const secretsPath = path.join(configDir, 'secrets.json');
  let secrets = loadJson(secretsPath, {});
  let dirty = false;
  const requiredKeys = [
    'INBOX_INGRESS_TOKEN',
    'INBOX_REVIEW_TOKEN',
    'BRIDGE_CONTROL_TOKEN',
    'PORTAL_LOCAL_KEY',
    'ZALO_RO_MCP_TOKEN',
    'ZALO_SEND_MCP_TOKEN',
  ];
  for (const k of requiredKeys) {
    if (!secrets[k] || String(secrets[k]).length < 32) {
      secrets[k] = randomToken(32);
      dirty = true;
    }
  }
  if (dirty || !fs.existsSync(secretsPath)) {
    safeWriteJson(secretsPath, secrets, 0o600);
  }

  const allowPath = path.join(configDir, 'allow.json');
  if (!fs.existsSync(allowPath)) {
    safeWriteJson(allowPath, [], 0o600);
  }

  const policyPath = path.join(configDir, 'policy.json');
  if (!fs.existsSync(policyPath)) {
    safeWriteJson(policyPath, {
      allow_all_threads: true,
      send_enabled: false,
      react_enabled: false,
      ai_signature: '',
    }, 0o600);
  }

  const settingsPath = path.join(configDir, 'settings.json');
  const defaults = {
    tunnelMode: 'cloudflare-quick', // 'cloudflare-quick' | 'cloudflare-named' | 'openai-tunnel' | 'local-only'
    cloudflareReadonlyToken: '',
    cloudflareReadonlyUrl: '',
    cloudflareSendToken: '',
    cloudflareSendUrl: '',
    openaiReadonlyTunnelId: '',
    openaiReadonlyApiKey: '',
    openaiSendTunnelId: '',
    openaiSendApiKey: '',
    autoStart: true,
    minimizeToTray: true,
    simpleMode: true,
    ownerAliases: [],
  };
  const saved = loadJson(settingsPath, {});
  const settings = { ...defaults, ...saved };
  if (!fs.existsSync(settingsPath)) {
    safeWriteJson(settingsPath, settings, 0o600);
  }

  return {
    dataDir,
    configDir,
    stateDir,
    mediaDir: path.join(stateDir, 'media'),
    dbPath: path.join(stateDir, 'inbox.sqlite'),
    sessionPath: path.join(stateDir, 'session.json'),
    accountConfigPath: path.join(configDir, 'account.json'),
    allowPath,
    policyPath,
    secretsPath,
    settingsPath,
    secrets,
    settings,
  };
}

function saveSettings(partial) {
  const cfg = ensureConfig();
  const next = { ...cfg.settings, ...partial };
  safeWriteJson(cfg.settingsPath, next, 0o600);
  return next;
}

function rotateMcpTokens() {
  const cfg = ensureConfig();
  const next = {
    ...cfg.secrets,
    ZALO_RO_MCP_TOKEN: randomToken(32),
    ZALO_SEND_MCP_TOKEN: randomToken(32),
  };
  safeWriteJson(cfg.secretsPath, next, 0o600);
  return next;
}

module.exports = {
  ensureConfig,
  saveSettings,
  rotateMcpTokens,
};
