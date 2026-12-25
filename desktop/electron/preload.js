const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('zaloDot', {
  getStatus: () => ipcRenderer.invoke('app:get-status'),
  getZaloStatus: () => ipcRenderer.invoke('app:get-zalo-status'),
  getTailscaleInfo: () => ipcRenderer.invoke('app:get-tailscale-info'),
  enableTailscaleFunnel: () => ipcRenderer.invoke('app:enable-tailscale-funnel'),
  zaloStartQr: () => ipcRenderer.invoke('app:zalo-start-qr'),
  zaloCancelQr: () => ipcRenderer.invoke('app:zalo-cancel-qr'),
  zaloConfirmAccount: (accountId) => ipcRenderer.invoke('app:zalo-confirm-account', accountId),
  zaloGetQr: () => ipcRenderer.invoke('app:zalo-get-qr'),
  zaloSetSend: (enabled) => ipcRenderer.invoke('app:zalo-set-send', enabled),
  zaloStartSync: (days) => ipcRenderer.invoke('app:zalo-start-sync', days),
  exportSimplePlugin: () => ipcRenderer.invoke('app:export-simple-plugin'),
  getLogs: () => ipcRenderer.invoke('app:get-logs'),
  testMcp: () => ipcRenderer.invoke('app:test-mcp'),
  copyText: (text) => ipcRenderer.invoke('app:copy-text', text),
  openExternal: (url) => ipcRenderer.invoke('app:open-external', url),
  openDataDir: () => ipcRenderer.invoke('app:open-data-dir'),
  getDotPrompt: () => ipcRenderer.invoke('app:get-dot-prompt'),
  exportPlugins: (opts) => ipcRenderer.invoke('app:export-plugins', opts),
  saveSettings: (partial) => ipcRenderer.invoke('app:save-settings', partial),
  rotateTokens: () => ipcRenderer.invoke('app:rotate-tokens'),
  restartAll: () => ipcRenderer.invoke('app:restart-all'),
  onState: (cb) => {
    const handler = (_ev, data) => cb(data);
    ipcRenderer.on('supervisor:state', handler);
    return () => ipcRenderer.removeListener('supervisor:state', handler);
  },
  onLog: (cb) => {
    const handler = (_ev, entry) => cb(entry);
    ipcRenderer.on('supervisor:log', handler);
    return () => ipcRenderer.removeListener('supervisor:log', handler);
  },
});
