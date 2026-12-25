const path = require('node:path');
const fs = require('node:fs');
const {
  app,
  BrowserWindow,
  Tray,
  Menu,
  nativeImage,
  ipcMain,
  dialog,
  clipboard,
  shell,
  powerSaveBlocker,
} = require('electron');
const { ServiceSupervisor } = require('./supervisor');
const { ensureConfig, saveSettings, rotateMcpTokens } = require('./config-store');
const { exportChatGptPlugins, exportSingleSimplePluginZip, buildDotActivationPrompt } = require('./plugin-exporter');
const { getAssetsDir } = require('./runtime');

const IS_SELFTEST = process.argv.includes('--selftest-headless');
const SELFTEST_OUT_ARG = process.argv.find((a) => a.startsWith('--selftest-out='));
const SELFTEST_OUT = SELFTEST_OUT_ARG ? SELFTEST_OUT_ARG.slice('--selftest-out='.length) : '';

let mainWindow = null;
let tray = null;
let isQuitting = false;
let powerBlockerId = null;
const supervisor = new ServiceSupervisor();

if (!IS_SELFTEST) {
  const gotLock = app.requestSingleInstanceLock();
  if (!gotLock) {
    app.quit();
  } else {
    app.on('second-instance', () => {
      if (mainWindow) {
        if (mainWindow.isMinimized()) mainWindow.restore();
        mainWindow.show();
        mainWindow.focus();
      }
    });
  }
}

function getIconPath() {
  const png = path.join(getAssetsDir(), 'icon.png');
  return fs.existsSync(png) ? png : undefined;
}

function createTray() {
  const iconPath = getIconPath();
  let img = iconPath ? nativeImage.createFromPath(iconPath) : nativeImage.createEmpty();
  if (!img.isEmpty()) {
    img = img.resize({ width: 18, height: 18 });
  }
  tray = new Tray(img);
  tray.setToolTip('Zalo Dot — Zalo Personal ↔ ChatGPT Dot');
  const updateMenu = () => {
    const snap = supervisor.getStatusSnapshot();
    const roReady = snap.tunnels?.readonly?.status === 'ready';
    const menu = Menu.buildFromTemplate([
      { label: 'Mở Zalo Dot', click: () => { if (mainWindow) { mainWindow.show(); mainWindow.focus(); } } },
      { label: roReady ? '● Tunnel ChatGPT: Đang hoạt động' : '○ Tunnel ChatGPT: Đang kết nối...', enabled: false },
      { type: 'separator' },
      { label: 'Mở ChatGPT Plugins Settings', click: () => shell.openExternal('https://chatgpt.com/settings/plugins-settings') },
      { label: 'Khởi động lại dịch vụ', click: () => supervisor.restartAll() },
      { type: 'separator' },
      { label: 'Thoát hoàn toàn', click: () => { isQuitting = true; app.quit(); } },
    ]);
    tray.setContextMenu(menu);
  };
  updateMenu();
  supervisor.on('state', updateMenu);
  tray.on('click', () => {
    if (mainWindow) {
      if (mainWindow.isVisible()) mainWindow.focus();
      else mainWindow.show();
    }
  });
}

function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1240,
    height: 820,
    minWidth: 960,
    minHeight: 660,
    title: 'Zalo Dot',
    icon: getIconPath(),
    autoHideMenuBar: true,
    titleBarStyle: process.platform === 'darwin' ? 'hiddenInset' : 'default',
    backgroundColor: '#f5f5f7',
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
      webviewTag: false,
    },
  });

  // Inject X-Portal-Key natively for embedded Portal iframe requests (avoids file:// -> http://127.0.0.1 SameSite cookie blocking)
  mainWindow.webContents.session.webRequest.onBeforeSendHeaders(
    { urls: ['http://127.0.0.1:*/*'] },
    (details, callback) => {
      const portalPort = supervisor.ports?.portal;
      const localKey = supervisor.config?.secrets?.PORTAL_LOCAL_KEY;
      if (portalPort && localKey && details.url.startsWith(`http://127.0.0.1:${portalPort}/`)) {
        details.requestHeaders['X-Portal-Key'] = localKey;
      }
      callback({ requestHeaders: details.requestHeaders });
    }
  );

  mainWindow.loadFile(path.join(__dirname, '..', 'renderer', 'index.html'));

  mainWindow.on('close', (e) => {
    const cfg = ensureConfig();
    if (!isQuitting && cfg.settings.minimizeToTray) {
      e.preventDefault();
      mainWindow.hide();
    }
  });

  mainWindow.webContents.setWindowOpenHandler(({ url }) => {
    if (url.startsWith('http://') || url.startsWith('https://')) {
      shell.openExternal(url);
    }
    return { action: 'deny' };
  });
}

function setupIpc() {
  ipcMain.handle('app:get-status', () => supervisor.getStatusSnapshot());
  ipcMain.handle('app:get-zalo-status', () => supervisor.getZaloLiveStatus());
  ipcMain.handle('app:get-tailscale-info', () => supervisor.getTailscaleInfo());
  ipcMain.handle('app:enable-tailscale-funnel', async () => {
    saveSettings({ tunnelMode: 'tailscale-funnel' });
    supervisor.config = ensureConfig();
    await supervisor.startTunnels();
    return {
      tailscale: supervisor.getTailscaleInfo(),
      snapshot: supervisor.getStatusSnapshot(),
    };
  });
  ipcMain.handle('app:zalo-start-qr', () => supervisor.startZaloQr());
  ipcMain.handle('app:zalo-cancel-qr', () => supervisor.cancelZaloQr());
  ipcMain.handle('app:zalo-confirm-account', (_ev, accountId) => supervisor.confirmZaloAccount(accountId));
  ipcMain.handle('app:zalo-get-qr', () => supervisor.getZaloQrDataUrl());
  ipcMain.handle('app:zalo-set-send', (_ev, enabled) => supervisor.setSendEnabled(enabled));
  ipcMain.handle('app:zalo-start-sync', (_ev, days = 0) => supervisor.startZaloSync(days));
  ipcMain.handle('app:export-simple-plugin', () => {
    const snap = supervisor.getStatusSnapshot();
    const outFile = path.join(app.getPath('downloads'), 'Zalo-Dot-ChatGPT-Plugin.zip');
    exportSingleSimplePluginZip(outFile, {
      readonlyMcpUrl: snap.tunnels.readonly.mcpUrl,
      sendMcpUrl: snap.tunnels.send.mcpUrl,
    });
    shell.showItemInFolder(outFile);
    return { ok: true, filePath: outFile };
  });
  ipcMain.handle('app:get-logs', () => supervisor.logs.slice(-200));
  ipcMain.handle('app:test-mcp', () => supervisor.testMcpEndpoints());
  ipcMain.handle('app:copy-text', (_ev, text) => {
    clipboard.writeText(String(text || ''));
    return true;
  });
  ipcMain.handle('app:open-external', (_ev, url) => {
    if (typeof url === 'string' && (url.startsWith('https://') || url.startsWith('http://'))) {
      shell.openExternal(url);
    }
    return true;
  });
  ipcMain.handle('app:open-data-dir', () => {
    const cfg = ensureConfig();
    shell.openPath(cfg.dataDir);
    return true;
  });
  ipcMain.handle('app:get-dot-prompt', () => {
    const snap = supervisor.getStatusSnapshot();
    return buildDotActivationPrompt(snap.tunnels.readonly.mcpUrl, snap.tunnels.send.mcpUrl);
  });
  ipcMain.handle('app:export-plugins', async (_ev, opts = {}) => {
    const snap = supervisor.getStatusSnapshot();
    let targetDir = opts.targetDir;
    if (!targetDir) {
      const defaultDir = path.join(app.getPath('downloads'), 'Zalo-Dot-ChatGPT-Plugins');
      const res = await dialog.showOpenDialog(mainWindow, {
        title: 'Chọn thư mục lưu file cài đặt Plugin ChatGPT (.zip)',
        defaultPath: app.getPath('downloads'),
        properties: ['openDirectory', 'createDirectory'],
      });
      if (res.canceled || !res.filePaths[0]) {
        return { canceled: true };
      }
      targetDir = path.join(res.filePaths[0], 'Zalo-Dot-ChatGPT-Plugins');
      if (res.filePaths[0].endsWith('Zalo-Dot-ChatGPT-Plugins')) {
        targetDir = res.filePaths[0];
      }
      if (!targetDir) targetDir = defaultDir;
    }
    const result = exportChatGptPlugins(targetDir, {
      readonlyMcpUrl: snap.tunnels.readonly.mcpUrl,
      sendMcpUrl: snap.tunnels.send.mcpUrl,
    });
    if (!opts.silent) {
      shell.openPath(result.targetDir);
    }
    return { canceled: false, ...result };
  });
  ipcMain.handle('app:save-settings', async (_ev, partial) => {
    const next = saveSettings(partial || {});
    if (typeof next.autoStart === 'boolean') {
      try {
        app.setLoginItemSettings({ openAtLogin: next.autoStart });
      } catch {}
    }
    supervisor.config = ensureConfig();
    await supervisor.startTunnels();
    return supervisor.getStatusSnapshot();
  });
  ipcMain.handle('app:rotate-tokens', async () => {
    rotateMcpTokens();
    await supervisor.restartAll();
    return supervisor.getStatusSnapshot();
  });
  ipcMain.handle('app:restart-all', async () => {
    await supervisor.restartAll();
    return supervisor.getStatusSnapshot();
  });

  supervisor.on('state', (snap) => {
    if (mainWindow && !mainWindow.isDestroyed()) {
      mainWindow.webContents.send('supervisor:state', snap);
    }
  });
  supervisor.on('log', (entry) => {
    if (mainWindow && !mainWindow.isDestroyed()) {
      mainWindow.webContents.send('supervisor:log', entry);
    }
  });
}

async function runHeadlessSelfTest() {
  const report = { startedAt: new Date().toISOString(), ok: false };
  try {
    await supervisor.startAll();
    // Wait up to 25s for both Cloudflare Quick Tunnels to report public URLs
    const start = Date.now();
    while (Date.now() - start < 25000) {
      const snap = supervisor.getStatusSnapshot();
      if (snap.tunnels.readonly.status === 'ready' && snap.tunnels.send.status === 'ready') {
        break;
      }
      await new Promise((r) => setTimeout(r, 500));
    }
    const snap = supervisor.getStatusSnapshot();
    const zaloStatus = await supervisor.getZaloLiveStatus();
    // Wait up to 8s for DNS propagation of trycloudflare.com with retry
    let mcpTests = null;
    for (let attempt = 0; attempt < 3; attempt += 1) {
      await new Promise((r) => setTimeout(r, attempt === 0 ? 3500 : 2500));
      mcpTests = await supervisor.testMcpEndpoints();
      if (mcpTests.readonly.ok && mcpTests.send.ok) break;
    }
    const exportDir = path.join(snap.dataDir, 'exports', 'selftest-plugins');
    const exported = exportChatGptPlugins(exportDir, {
      readonlyMcpUrl: snap.tunnels.readonly.mcpUrl,
      sendMcpUrl: snap.tunnels.send.mcpUrl,
    });
    report.ports = snap.ports;
    report.services = snap.services.map((s) => ({ name: s.name, status: s.status, port: s.port }));
    report.tunnels = {
      readonly: { status: snap.tunnels.readonly.status, publicUrl: snap.tunnels.readonly.publicUrl },
      send: { status: snap.tunnels.send.status, publicUrl: snap.tunnels.send.publicUrl },
    };
    // Verify live QR generation and cancellation
    const qrStart = await supervisor.startZaloQr();
    let qrDataUrl = null;
    for (let i = 0; i < 15 && !qrDataUrl; i += 1) {
      await new Promise((r) => setTimeout(r, 400));
      qrDataUrl = await supervisor.getZaloQrDataUrl();
    }
    await supervisor.cancelZaloQr();
    report.qrGenerated = Boolean(qrStart && qrStart.status === 200 && qrDataUrl && qrDataUrl.startsWith('data:image/png;base64,'));
    report.zaloBridgeReachable = Boolean(zaloStatus && zaloStatus.bridge);
    report.mcpTests = {
      readonly: { ok: mcpTests.readonly.ok, serverName: mcpTests.readonly.serverName, toolCount: mcpTests.readonly.toolCount, error: mcpTests.readonly.error },
      send: { ok: mcpTests.send.ok, serverName: mcpTests.send.serverName, toolCount: mcpTests.send.toolCount, error: mcpTests.send.error },
    };
    report.exportedFiles = exported.files;
    report.ok = Boolean(
      report.zaloBridgeReachable &&
      report.qrGenerated &&
      mcpTests.readonly.ok &&
      mcpTests.send.ok &&
      mcpTests.readonly.toolCount >= 18 &&
      mcpTests.send.toolCount >= 8 &&
      exported.files.length === 4
    );
  } catch (err) {
    report.error = err.stack || err.message;
  } finally {
    await supervisor.stopAll();
    if (SELFTEST_OUT) {
      fs.writeFileSync(SELFTEST_OUT, JSON.stringify(report, null, 2), 'utf8');
    } else {
      console.log(JSON.stringify(report, null, 2));
    }
    app.exit(report.ok ? 0 : 1);
  }
}

app.whenReady().then(async () => {
  if (IS_SELFTEST) {
    await runHeadlessSelfTest();
    return;
  }
  try {
    powerBlockerId = powerSaveBlocker.start('prevent-app-suspension');
  } catch {}
  try {
    const initCfg = ensureConfig();
    if (app.isPackaged) {
      app.setLoginItemSettings({ openAtLogin: initCfg.settings.autoStart !== false });
    }
  } catch {}
  setupIpc();
  createTray();
  createWindow();
  await supervisor.startAll();
  if (mainWindow && !mainWindow.isDestroyed()) {
    mainWindow.webContents.send('supervisor:state', supervisor.getStatusSnapshot());
  }
});

app.on('before-quit', async () => {
  isQuitting = true;
  if (powerBlockerId !== null && powerSaveBlocker.isStarted(powerBlockerId)) {
    try { powerSaveBlocker.stop(powerBlockerId); } catch {}
  }
  await supervisor.stopAll();
});

app.on('window-all-closed', () => {
  const cfg = ensureConfig();
  if (process.platform !== 'darwin' && !cfg.settings.minimizeToTray) {
    app.quit();
  }
});

app.on('activate', () => {
  if (mainWindow) {
    mainWindow.show();
    mainWindow.focus();
  } else if (!IS_SELFTEST) {
    createWindow();
  }
});
