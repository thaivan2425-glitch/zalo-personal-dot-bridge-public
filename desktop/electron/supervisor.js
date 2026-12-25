const { spawn, execFileSync } = require('node:child_process');
const http = require('node:http');
const net = require('node:net');
const path = require('node:path');
const EventEmitter = require('node:events');
const {
  getBackendDir,
  getPythonBin,
  getCloudflaredBin,
  getOpenAiTunnelBin,
  getTailscaleBin,
} = require('./runtime');
const { ensureConfig } = require('./config-store');

function isPortFree(port) {
  return new Promise((resolve) => {
    const srv = net.createServer();
    srv.once('error', () => resolve(false));
    srv.once('listening', () => {
      srv.close(() => resolve(true));
    });
    srv.listen(port, '127.0.0.1');
  });
}

async function allocatePorts() {
  const desired = {
    bridge: 18764,
    api: 18765,
    portal: 18766,
    portalBackend: 18767,
    mcpReadonly: 18770,
    mcpSend: 18774,
    mcpGateway: 18778,
  };
  const used = new Set();
  const allocated = {};
  for (const [key, startPort] of Object.entries(desired)) {
    let p = startPort;
    while (used.has(p) || !(await isPortFree(p))) {
      p += 1;
    }
    used.add(p);
    allocated[key] = p;
  }
  return allocated;
}

function httpGetJson(url, headers = {}, timeoutMs = 4000) {
  return new Promise((resolve, reject) => {
    const req = http.get(url, { headers, timeout: timeoutMs }, (res) => {
      let data = '';
      res.on('data', (c) => { data += c; });
      res.on('end', () => {
        try {
          resolve({ status: res.statusCode, json: JSON.parse(data) });
        } catch {
          resolve({ status: res.statusCode, text: data });
        }
      });
    });
    req.on('error', reject);
    req.on('timeout', () => { req.destroy(new Error('timeout')); });
  });
}

function httpPostJson(url, payload, headers = {}, timeoutMs = 8000) {
  return new Promise((resolve, reject) => {
    const u = new URL(url);
    const body = Buffer.from(JSON.stringify(payload), 'utf8');
    const mod = u.protocol === 'https:' ? require('node:https') : http;
    const req = mod.request({
      hostname: u.hostname,
      port: u.port || (u.protocol === 'https:' ? 443 : 80),
      path: u.pathname + u.search,
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Content-Length': body.length,
        ...headers,
      },
      timeout: timeoutMs,
    }, (res) => {
      let data = '';
      res.on('data', (c) => { data += c; });
      res.on('end', () => {
        try {
          resolve({ status: res.statusCode, json: JSON.parse(data) });
        } catch {
          resolve({ status: res.statusCode, text: data });
        }
      });
    });
    req.on('error', reject);
    req.on('timeout', () => req.destroy(new Error('timeout')));
    req.write(body);
    req.end();
  });
}

class ServiceSupervisor extends EventEmitter {
  constructor() {
    super();
    this.config = null;
    this.ports = null;
    this.procs = new Map();
    this.states = new Map();
    this.restartAttempts = new Map();
    this.gatewayServer = null;
    this.logs = [];
    this.maxLogs = 400;
    this.stopping = false;
    this.tunnels = {
      readonly: { status: 'idle', publicUrl: '', mcpUrl: '', mode: '' },
      send: { status: 'idle', publicUrl: '', mcpUrl: '', mode: '' },
      tailscaleEnableUrl: '',
      tailscaleError: '',
    };
  }

  pushLog(service, level, line) {
    const text = String(line || '').trim();
    if (!text) return;
    // Redact any 64-hex secret tokens from logs
    let safeText = text;
    if (this.config && this.config.secrets) {
      for (const v of Object.values(this.config.secrets)) {
        if (v && v.length >= 24 && safeText.includes(v)) {
          safeText = safeText.split(v).join('[REDACTED]');
        }
      }
    }
    const entry = {
      ts: new Date().toISOString(),
      service,
      level,
      message: safeText,
    };
    this.logs.push(entry);
    if (this.logs.length > this.maxLogs) {
      this.logs.splice(0, this.logs.length - this.maxLogs);
    }
    this.emit('log', entry);
  }

  setState(name, status, extra = {}) {
    const prev = this.states.get(name) || {};
    const next = { ...prev, name, status, updatedAt: Date.now(), ...extra };
    this.states.set(name, next);
    this.emit('state', this.getStatusSnapshot());
  }

  async startAll() {
    this.stopping = false;
    this.config = ensureConfig();
    this.ports = await allocatePorts();
    this.pushLog('supervisor', 'info', `Allocated ports: ${JSON.stringify(this.ports)}`);

    const pythonBin = getPythonBin();
    const backendDir = getBackendDir();
    const srcDir = path.join(backendDir, 'src');
    const { secrets, settings } = this.config;

    const baseEnv = {
      ...process.env,
      PYTHONUNBUFFERED: '1',
      PYTHONIOENCODING: 'utf-8',
      INBOX_PORT: String(this.ports.api),
      BRIDGE_PORT: String(this.ports.bridge),
      PORTAL_BACKEND_PORT: String(this.ports.portalBackend),
      INBOX_INGRESS_TOKEN: secrets.INBOX_INGRESS_TOKEN,
      INBOX_REVIEW_TOKEN: secrets.INBOX_REVIEW_TOKEN,
      BRIDGE_CONTROL_TOKEN: secrets.BRIDGE_CONTROL_TOKEN,
      PORTAL_LOCAL_KEY: secrets.PORTAL_LOCAL_KEY,
      INBOX_POLICY_PATH: this.config.policyPath,
      INBOX_MEDIA_DIR: this.config.mediaDir,
      INBOX_RETENTION_DAYS: '0',
      ACCOUNT_CONFIG_PATH: this.config.accountConfigPath,
      SESSION_PATH: this.config.sessionPath,
      ZALO_ALLOW_ALL_THREADS: '1',
      ZALO_ENABLE_ZALO_ACCESS: '1',
      ZALO_ENABLE_OUTBOUND: '1',
      ZALO_MCP_ALLOW_PERSONAL_DATA: '1',
      OWNER_ALIASES_JSON: JSON.stringify(settings.ownerAliases || []),
    };

    // 1. Inbox API (Python SQLite WAL)
    this.spawnService('inbox-api', pythonBin, [
      path.join(srcDir, 'api.py'),
      '--db', this.config.dbPath,
      '--allow', this.config.allowPath,
      '--policy', this.config.policyPath,
      '--media-dir', this.config.mediaDir,
      '--port', String(this.ports.api),
      '--retention-days', '0',
    ], { cwd: srcDir, env: baseEnv, port: this.ports.api });

    await this.waitForHttp(`http://127.0.0.1:${this.ports.api}/status`, {
      Authorization: `Bearer ${secrets.INBOX_REVIEW_TOKEN}`,
    }, 15000);

    // 2. Zalo Bridge (Node 22+ via Electron's built-in Node runtime!)
    this.spawnService('zalo-bridge', process.execPath, [
      path.join(srcDir, 'zalo-bridge.mjs'),
    ], {
      cwd: backendDir,
      env: { ...baseEnv, ELECTRON_RUN_AS_NODE: '1' },
      port: this.ports.bridge,
    });

    // 3. Portal Server (Desktop loopback mode)
    this.spawnService('portal', pythonBin, [
      path.join(srcDir, 'portal_server.py'),
      '--local-port', String(this.ports.portal),
    ], { cwd: srcDir, env: baseEnv, port: this.ports.portal });

    // 4. MCP Server: zalo-personal-readonly (18 read-only tools)
    this.spawnService('mcp-readonly', pythonBin, [
      path.join(srcDir, 'mcp_server.py'),
      '--mode', 'zalo-readonly',
      '--port', String(this.ports.mcpReadonly),
    ], {
      cwd: srcDir,
      env: { ...baseEnv, ZALO_MCP_ACCESS_TOKEN: secrets.ZALO_RO_MCP_TOKEN },
      port: this.ports.mcpReadonly,
    });

    // 5. MCP Server: zalo-personal-send (8 manage/send tools + Kill Switch)
    this.spawnService('mcp-send', pythonBin, [
      path.join(srcDir, 'mcp_server.py'),
      '--mode', 'zalo-send',
      '--port', String(this.ports.mcpSend),
    ], {
      cwd: srcDir,
      env: { ...baseEnv, ZALO_MCP_ACCESS_TOKEN: secrets.ZALO_SEND_MCP_TOKEN },
      port: this.ports.mcpSend,
    });

    await Promise.all([
      this.waitForHttp(`http://127.0.0.1:${this.ports.portal}/health`, {}, 15000),
      this.waitForHttp(`http://127.0.0.1:${this.ports.mcpReadonly}/health`, {}, 15000),
      this.waitForHttp(`http://127.0.0.1:${this.ports.mcpSend}/health`, {}, 15000),
    ]);

    // 5b. Local unified MCP Gateway (/ro/... -> mcpReadonly, /send/... -> mcpSend) for 1-port tunnels (Tailscale Funnel)
    await this.startMcpGateway();

    // 6 & 7. Start Tunnels based on settings.tunnelMode
    await this.startTunnels();
  }

  async startMcpGateway() {
    if (this.gatewayServer) {
      try { this.gatewayServer.close(); } catch {}
      this.gatewayServer = null;
    }
    const roPort = this.ports.mcpReadonly;
    const sendPort = this.ports.mcpSend;
    const gwPort = this.ports.mcpGateway;

    this.gatewayServer = http.createServer((req, res) => {
      const urlPath = req.url || '/';
      let targetPort = null;
      let rewrittenPath = '';
      if (urlPath.startsWith('/ro/t/')) {
        targetPort = roPort;
        rewrittenPath = urlPath.slice('/ro'.length);
      } else if (urlPath.startsWith('/send/t/')) {
        targetPort = sendPort;
        rewrittenPath = urlPath.slice('/send'.length);
      } else {
        res.writeHead(404, { 'Content-Type': 'application/json' });
        res.end('{"error":"Not found"}');
        return;
      }

      const fwdHeaders = { ...req.headers, 'X-Forwarded-For': req.socket.remoteAddress || '127.0.0.1' };
      const proxyReq = http.request({
        hostname: '127.0.0.1',
        port: targetPort,
        path: rewrittenPath,
        method: req.method,
        headers: fwdHeaders,
        timeout: 35000,
      }, (proxyRes) => {
        res.writeHead(proxyRes.statusCode || 502, proxyRes.headers);
        proxyRes.pipe(res);
      });
      proxyReq.on('error', () => {
        if (!res.headersSent) {
          res.writeHead(502, { 'Content-Type': 'application/json' });
          res.end('{"error":"Upstream MCP unavailable"}');
        }
      });
      req.pipe(proxyReq);
    });

    await new Promise((resolve, reject) => {
      this.gatewayServer.once('error', reject);
      this.gatewayServer.listen(gwPort, '127.0.0.1', () => {
        this.setState('mcp-gateway', 'running', { port: gwPort, pid: process.pid });
        this.pushLog('mcp-gateway', 'info', `Unified MCP gateway listening on 127.0.0.1:${gwPort}`);
        resolve();
      });
    });
  }

  getTailscaleInfo() {
    const bin = getTailscaleBin();
    if (!bin) {
      return { installed: false, loggedIn: false, dnsName: '', backendState: 'NotInstalled' };
    }
    try {
      const raw = execFileSync(bin, ['status', '--json'], { encoding: 'utf8', timeout: 5000, windowsHide: true });
      const st = JSON.parse(raw);
      const dnsName = String(st?.Self?.DNSName || '').replace(/\.$/, '');
      const backendState = String(st?.BackendState || '');
      const loggedIn = backendState === 'Running' && Boolean(dnsName);
      return { installed: true, loggedIn, dnsName, backendState, bin };
    } catch (err) {
      return { installed: true, loggedIn: false, dnsName: '', backendState: 'Error', error: err.message, bin };
    }
  }

  async startTunnels() {
    this.stopService('tunnel-readonly');
    this.stopService('tunnel-send');

    const { settings, secrets } = this.config;
    const mode = settings.tunnelMode || 'cloudflare-quick';

    this.tunnels = {
      readonly: { status: 'starting', publicUrl: '', mcpUrl: '', mode },
      send: { status: 'starting', publicUrl: '', mcpUrl: '', mode },
      tailscaleEnableUrl: '',
      tailscaleError: '',
    };
    this.emit('state', this.getStatusSnapshot());

    if (mode === 'tailscale-funnel') {
      const ts = this.getTailscaleInfo();
      if (!ts.installed) {
        this.tunnels.readonly.status = 'missing-binary';
        this.tunnels.send.status = 'missing-binary';
        this.tunnels.tailscaleError = 'Chưa cài Tailscale trên máy tính này.';
        this.emit('state', this.getStatusSnapshot());
        return;
      }
      if (!ts.loggedIn || !ts.dnsName) {
        this.tunnels.readonly.status = 'error';
        this.tunnels.send.status = 'error';
        this.tunnels.tailscaleError = 'Tailscale đã cài nhưng chưa đăng nhập. Hãy mở Tailscale và đăng nhập bằng Google/Apple.';
        this.emit('state', this.getStatusSnapshot());
        return;
      }
      const funnelPort = Number(settings.tailscaleFunnelPort || 10000);
      try {
        const out = execFileSync(ts.bin, [
          'funnel', '--bg', `--https=${funnelPort}`, `http://127.0.0.1:${this.ports.mcpGateway}`,
        ], { encoding: 'utf8', timeout: 15000, windowsHide: true, stdio: ['ignore', 'pipe', 'pipe'] });
        this.pushLog('tailscale-funnel', 'info', out || `Tailscale Funnel active on :${funnelPort}`);
        const base = funnelPort === 443 ? `https://${ts.dnsName}` : `https://${ts.dnsName}:${funnelPort}`;
        this.tunnels.readonly = {
          status: 'ready',
          mode,
          publicUrl: base,
          mcpUrl: `${base}/ro/t/${secrets.ZALO_RO_MCP_TOKEN}/mcp`,
        };
        this.tunnels.send = {
          status: 'ready',
          mode,
          publicUrl: base,
          mcpUrl: `${base}/send/t/${secrets.ZALO_SEND_MCP_TOKEN}/mcp`,
        };
        this.setState('tunnel-tailscale', 'running', { port: funnelPort, pid: null });
      } catch (err) {
        const combined = `${err.stdout || ''}\n${err.stderr || ''}\n${err.message || ''}`;
        const urlMatch = combined.match(/https:\/\/login\.tailscale\.com\/[^\s]+/i);
        this.tunnels.readonly.status = 'error';
        this.tunnels.send.status = 'error';
        this.tunnels.tailscaleEnableUrl = urlMatch ? urlMatch[0] : '';
        this.tunnels.tailscaleError = urlMatch
          ? 'Cần bấm kích hoạt Funnel 1 lần trên trang Tailscale (nhấn nút bên dưới rồi thử lại).'
          : `Không thể bật Tailscale Funnel: ${combined.slice(0, 220)}`;
        this.pushLog('tailscale-funnel', 'error', this.tunnels.tailscaleError);
      }
      this.emit('state', this.getStatusSnapshot());
      return;
    }

    if (mode === 'local-only') {
      const roBase = `http://127.0.0.1:${this.ports.mcpReadonly}`;
      const sendBase = `http://127.0.0.1:${this.ports.mcpSend}`;
      this.tunnels.readonly = {
        status: 'ready',
        mode,
        publicUrl: roBase,
        mcpUrl: `${roBase}/t/${secrets.ZALO_RO_MCP_TOKEN}/mcp`,
      };
      this.tunnels.send = {
        status: 'ready',
        mode,
        publicUrl: sendBase,
        mcpUrl: `${sendBase}/t/${secrets.ZALO_SEND_MCP_TOKEN}/mcp`,
      };
      this.emit('state', this.getStatusSnapshot());
      return;
    }

    if (mode === 'cloudflare-quick' || mode === 'cloudflare-named') {
      const cfBin = getCloudflaredBin();
      if (!cfBin) {
        this.pushLog('tunnel', 'error', 'cloudflared binary not found; falling back to local-only URLs');
        this.tunnels.readonly.status = 'missing-binary';
        this.tunnels.send.status = 'missing-binary';
        this.emit('state', this.getStatusSnapshot());
        return;
      }

      if (mode === 'cloudflare-named' && settings.cloudflareReadonlyToken && settings.cloudflareReadonlyUrl) {
        const roBase = settings.cloudflareReadonlyUrl.replace(/\/+$/, '');
        this.spawnService('tunnel-readonly', cfBin, [
          'tunnel', '--no-autoupdate', 'run', '--token', settings.cloudflareReadonlyToken,
        ], { cwd: this.config.dataDir, env: process.env });
        this.tunnels.readonly = {
          status: 'ready',
          mode,
          publicUrl: roBase,
          mcpUrl: `${roBase}/t/${secrets.ZALO_RO_MCP_TOKEN}/mcp`,
        };
      } else {
        this.spawnQuickTunnel('tunnel-readonly', cfBin, this.ports.mcpReadonly, 'readonly', secrets.ZALO_RO_MCP_TOKEN);
      }

      if (mode === 'cloudflare-named' && settings.cloudflareSendToken && settings.cloudflareSendUrl) {
        const sendBase = settings.cloudflareSendUrl.replace(/\/+$/, '');
        this.spawnService('tunnel-send', cfBin, [
          'tunnel', '--no-autoupdate', 'run', '--token', settings.cloudflareSendToken,
        ], { cwd: this.config.dataDir, env: process.env });
        this.tunnels.send = {
          status: 'ready',
          mode,
          publicUrl: sendBase,
          mcpUrl: `${sendBase}/t/${secrets.ZALO_SEND_MCP_TOKEN}/mcp`,
        };
      } else {
        this.spawnQuickTunnel('tunnel-send', cfBin, this.ports.mcpSend, 'send', secrets.ZALO_SEND_MCP_TOKEN);
      }
      this.emit('state', this.getStatusSnapshot());
      return;
    }

    if (mode === 'openai-tunnel') {
      const oaBin = getOpenAiTunnelBin();
      if (!oaBin) {
        this.pushLog('tunnel', 'error', 'OpenAI tunnel-client binary not found');
        this.tunnels.readonly.status = 'missing-binary';
        this.tunnels.send.status = 'missing-binary';
        this.emit('state', this.getStatusSnapshot());
        return;
      }
      if (settings.openaiReadonlyTunnelId && settings.openaiReadonlyApiKey) {
        this.spawnService('tunnel-readonly', oaBin, [
          '--tunnel-id', settings.openaiReadonlyTunnelId,
          '--target', `http://127.0.0.1:${this.ports.mcpReadonly}`,
        ], {
          cwd: this.config.dataDir,
          env: { ...process.env, OPENAI_API_KEY: settings.openaiReadonlyApiKey },
        });
        this.tunnels.readonly = {
          status: 'ready',
          mode,
          publicUrl: settings.openaiReadonlyTunnelId,
          mcpUrl: settings.openaiReadonlyTunnelId,
        };
      }
      if (settings.openaiSendTunnelId && settings.openaiSendApiKey) {
        this.spawnService('tunnel-send', oaBin, [
          '--tunnel-id', settings.openaiSendTunnelId,
          '--target', `http://127.0.0.1:${this.ports.mcpSend}`,
        ], {
          cwd: this.config.dataDir,
          env: { ...process.env, OPENAI_API_KEY: settings.openaiSendApiKey },
        });
        this.tunnels.send = {
          status: 'ready',
          mode,
          publicUrl: settings.openaiSendTunnelId,
          mcpUrl: settings.openaiSendTunnelId,
        };
      }
      this.emit('state', this.getStatusSnapshot());
    }
  }

  spawnQuickTunnel(serviceName, cfBin, localPort, slot, mcpToken) {
    const onLine = (line) => {
      const m = line.match(/https:\/\/[a-z0-9-]+\.trycloudflare\.com/i);
      if (m && m[0]) {
        const base = m[0];
        if (this.tunnels[slot].publicUrl !== base) {
          this.tunnels[slot] = {
            status: 'ready',
            mode: 'cloudflare-quick',
            publicUrl: base,
            mcpUrl: `${base}/t/${mcpToken}/mcp`,
          };
          this.pushLog(serviceName, 'info', `Tunnel ready: ${base}`);
          this.emit('state', this.getStatusSnapshot());
        }
      }
    };
    this.spawnService(serviceName, cfBin, [
      'tunnel', '--no-autoupdate', '--protocol', 'http2', '--url', `http://127.0.0.1:${localPort}`,
    ], {
      cwd: this.config.dataDir,
      env: process.env,
      onLine,
    });
  }

  spawnService(name, bin, args, opts = {}) {
    this.stopService(name);
    this.setState(name, 'starting', { port: opts.port || null, pid: null });

    const child = spawn(bin, args, {
      cwd: opts.cwd,
      env: opts.env || process.env,
      windowsHide: true,
      stdio: ['ignore', 'pipe', 'pipe'],
    });

    const startedAt = Date.now();
    this.procs.set(name, { child, bin, args, opts, startedAt });
    this.setState(name, 'running', { pid: child.pid, port: opts.port || null });

    const handleStream = (stream, level) => {
      let buf = '';
      stream.on('data', (chunk) => {
        buf += chunk.toString('utf8');
        const lines = buf.split(/\r?\n/);
        buf = lines.pop() || '';
        for (const l of lines) {
          if (opts.onLine) opts.onLine(l);
          this.pushLog(name, level, l);
        }
      });
    };

    handleStream(child.stdout, 'info');
    handleStream(child.stderr, 'warn');

    child.on('error', (err) => {
      this.pushLog(name, 'error', `Spawn error: ${err.message}`);
      this.setState(name, 'error', { error: err.message });
    });

    child.on('exit', (code, signal) => {
      const current = this.procs.get(name);
      if (current && current.child === child) {
        this.procs.delete(name);
      }
      if (this.stopping) {
        this.setState(name, 'stopped', { pid: null });
        return;
      }
      const uptimeMs = Date.now() - startedAt;
      const prevAttempts = uptimeMs > 60000 ? 0 : (this.restartAttempts.get(name) || 0);
      const nextAttempts = prevAttempts + 1;
      this.restartAttempts.set(name, nextAttempts);
      const delayMs = Math.min(30000, 3000 * Math.pow(2, Math.min(nextAttempts - 1, 4)));
      this.pushLog(name, 'warn', `Exited (code=${code}, signal=${signal}); restarting in ${Math.round(delayMs / 1000)}s (attempt ${nextAttempts})...`);
      this.setState(name, 'restarting', { pid: null, lastExitCode: code, retryInSec: Math.round(delayMs / 1000) });
      setTimeout(() => {
        if (!this.stopping && !this.procs.has(name)) {
          this.spawnService(name, bin, args, opts);
        }
      }, delayMs);
    });
  }

  stopService(name) {
    const entry = this.procs.get(name);
    if (!entry) return;
    this.procs.delete(name);
    const { child } = entry;
    try {
      if (process.platform === 'win32' && child.pid) {
        try {
          execFileSync('taskkill', ['/PID', String(child.pid), '/T', '/F'], { stdio: 'ignore', windowsHide: true });
        } catch {
          child.kill('SIGTERM');
        }
      } else {
        child.kill('SIGTERM');
      }
    } catch {}
    this.setState(name, 'stopped', { pid: null });
  }

  async restartAll() {
    await this.stopAll();
    await this.startAll();
  }

  async stopAll() {
    this.stopping = true;
    if (this.gatewayServer) {
      try { this.gatewayServer.close(); } catch {}
      this.gatewayServer = null;
    }
    for (const name of Array.from(this.procs.keys())) {
      this.stopService(name);
    }
  }

  async waitForHttp(url, headers = {}, timeoutMs = 15000) {
    const start = Date.now();
    while (Date.now() - start < timeoutMs) {
      if (this.stopping) return false;
      try {
        const res = await httpGetJson(url, headers, 1500);
        if (res.status >= 200 && res.status < 500) return true;
      } catch {}
      await new Promise((r) => setTimeout(r, 300));
    }
    this.pushLog('supervisor', 'warn', `Timed out waiting for ${url}`);
    return false;
  }

  async getZaloLiveStatus() {
    if (!this.ports || !this.config) return null;
    try {
      const [bridgeRes, inboxRes, policyRes] = await Promise.all([
        httpGetJson(`http://127.0.0.1:${this.ports.bridge}/status`, {
          Authorization: `Bearer ${this.config.secrets.BRIDGE_CONTROL_TOKEN}`,
        }),
        httpGetJson(`http://127.0.0.1:${this.ports.api}/status`, {
          Authorization: `Bearer ${this.config.secrets.INBOX_REVIEW_TOKEN}`,
        }),
        httpGetJson(`http://127.0.0.1:${this.ports.api}/policy`, {
          Authorization: `Bearer ${this.config.secrets.INBOX_REVIEW_TOKEN}`,
        }).catch(() => ({ json: {} })),
      ]);
      return {
        bridge: bridgeRes.json || {},
        inbox: inboxRes.json || {},
        policy: policyRes.json || {},
      };
    } catch {
      return null;
    }
  }

  async startZaloQr() {
    return httpPostJson(
      `http://127.0.0.1:${this.ports.bridge}/qr/start`,
      {},
      { Authorization: `Bearer ${this.config.secrets.BRIDGE_CONTROL_TOKEN}` },
      15000
    );
  }

  async cancelZaloQr() {
    return httpPostJson(
      `http://127.0.0.1:${this.ports.bridge}/qr/cancel`,
      {},
      { Authorization: `Bearer ${this.config.secrets.BRIDGE_CONTROL_TOKEN}` },
      5000
    );
  }

  async confirmZaloAccount(accountId) {
    return httpPostJson(
      `http://127.0.0.1:${this.ports.bridge}/account/confirm`,
      { account_id: String(accountId || '').trim() },
      { Authorization: `Bearer ${this.config.secrets.BRIDGE_CONTROL_TOKEN}` },
      10000
    );
  }

  async getZaloQrDataUrl() {
    return new Promise((resolve) => {
      const req = http.get(
        `http://127.0.0.1:${this.ports.bridge}/qr/image`,
        {
          headers: { Authorization: `Bearer ${this.config.secrets.BRIDGE_CONTROL_TOKEN}` },
          timeout: 4000,
        },
        (res) => {
          if (res.statusCode !== 200) {
            res.resume();
            resolve(null);
            return;
          }
          const chunks = [];
          res.on('data', (c) => chunks.push(c));
          res.on('end', () => {
            const buf = Buffer.concat(chunks);
            if (!buf.length) return resolve(null);
            resolve(`data:image/png;base64,${buf.toString('base64')}`);
          });
        }
      );
      req.on('error', () => resolve(null));
      req.on('timeout', () => { req.destroy(); resolve(null); });
    });
  }

  async setSendEnabled(enabled) {
    const cur = await httpGetJson(`http://127.0.0.1:${this.ports.api}/policy`, {
      Authorization: `Bearer ${this.config.secrets.INBOX_REVIEW_TOKEN}`,
    });
    const nextPolicy = { ...(cur.json || {}), send_enabled: Boolean(enabled) };
    const res = await httpPostJson(
      `http://127.0.0.1:${this.ports.api}/policy`,
      nextPolicy,
      { Authorization: `Bearer ${this.config.secrets.INBOX_REVIEW_TOKEN}` },
      5000
    );
    return res.json || nextPolicy;
  }

  async startZaloSync(days = 0) {
    return httpPostJson(
      `http://127.0.0.1:${this.ports.bridge}/sync/start`,
      { days: Number(days) || 0 },
      { Authorization: `Bearer ${this.config.secrets.BRIDGE_CONTROL_TOKEN}` },
      15000
    );
  }

  async testMcpEndpoints() {
    const results = {};
    for (const slot of ['readonly', 'send']) {
      const t = this.tunnels[slot];
      const localPort = slot === 'readonly' ? this.ports.mcpReadonly : this.ports.mcpSend;
      const token = slot === 'readonly' ? this.config.secrets.ZALO_RO_MCP_TOKEN : this.config.secrets.ZALO_SEND_MCP_TOKEN;
      const targetUrl = (t && t.mcpUrl && t.mcpUrl.startsWith('http'))
        ? t.mcpUrl
        : `http://127.0.0.1:${localPort}/t/${token}/mcp`;

      try {
        const initRes = await httpPostJson(targetUrl, {
          jsonrpc: '2.0', id: 1, method: 'initialize',
          params: { protocolVersion: '2025-03-26', capabilities: {}, clientInfo: { name: 'zalo-dot-desktop-selftest', version: '1.0.0' } },
        });
        const listRes = await httpPostJson(targetUrl, {
          jsonrpc: '2.0', id: 2, method: 'tools/list', params: {},
        });
        const tools = (listRes.json && listRes.json.result && listRes.json.result.tools) || [];
        results[slot] = {
          ok: initRes.status === 200 && listRes.status === 200 && tools.length > 0,
          url: targetUrl,
          serverName: initRes.json?.result?.serverInfo?.name || slot,
          toolCount: tools.length,
        };
      } catch (err) {
        results[slot] = { ok: false, url: targetUrl, error: err.message };
      }
    }
    return results;
  }

  getPortalUrl() {
    if (!this.ports || !this.config) return '';
    return `http://127.0.0.1:${this.ports.portal}/`;
  }

  getStatusSnapshot() {
    return {
      ports: this.ports,
      portalUrl: this.getPortalUrl(),
      services: Array.from(this.states.values()),
      tunnels: this.tunnels,
      settings: this.config ? this.config.settings : {},
      dataDir: this.config ? this.config.dataDir : '',
    };
  }
}

module.exports = { ServiceSupervisor };
