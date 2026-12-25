const path = require('node:path');
const fs = require('node:fs');
const AdmZip = require('adm-zip');

// Standalone CLI to export template ChatGPT Plugin .zip files (and validate them)
// Usage: node scripts/export-sample-plugins.mjs [readonlyUrl] [sendUrl] [outDir]
const outDir = path.resolve(process.argv[4] || path.join(__dirname, '..', 'dist', 'chatgpt-plugins'));
const readonlyMcpUrl = process.argv[2] || 'https://YOUR-READONLY-TUNNEL.trycloudflare.com/t/YOUR-READONLY-TOKEN/mcp';
const sendMcpUrl = process.argv[3] || 'https://YOUR-SEND-TUNNEL.trycloudflare.com/t/YOUR-SEND-TOKEN/mcp';

// Mock electron runtime module minimally for standalone CLI usage
const assetsDir = path.resolve(__dirname, '..', 'assets');
const runtimeStub = { getAssetsDir: () => assetsDir };
require.cache[require.resolve('../electron/runtime.js')] = { exports: runtimeStub };

const { exportChatGptPlugins } = require('../electron/plugin-exporter.js');
const result = exportChatGptPlugins(outDir, { readonlyMcpUrl, sendMcpUrl });

// Validate every exported .zip file
for (const f of result.files) {
  if (!f.endsWith('.zip')) continue;
  const zip = new AdmZip(f);
  const names = zip.getEntries().map((e) => e.entryName);
  const pj = JSON.parse(zip.readAsText('plugin.json'));
  const mj = JSON.parse(zip.readAsText('mcp.json'));
  if (!pj.name || !pj.extensions?.['com.openai'] || !mj.mcpServers) {
    throw new Error(`Invalid plugin archive: ${f}`);
  }
  console.log(`Validated ${path.basename(f)} (${fs.statSync(f).size} bytes): entries=[${names.join(', ')}]`);
}
console.log(`Exported to: ${result.targetDir}`);
