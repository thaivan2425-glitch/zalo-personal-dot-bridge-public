import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const assetsDir = path.resolve(__dirname, '..', 'assets');
const svgPath = path.join(assetsDir, 'icon.svg');
const pngPath = path.join(assetsDir, 'icon.png');
const icnsPath = path.join(assetsDir, 'icon.icns');
const icoPath = path.join(assetsDir, 'icon.ico');
const iconsetDir = path.join(assetsDir, 'icon.iconset');

// 1. Render SVG -> 1024x1024 PNG using macOS qlmanage or python/rsvg fallback
if (process.platform === 'darwin') {
  const tmpDir = path.join(assetsDir, '.tmp_icon');
  fs.mkdirSync(tmpDir, { recursive: true });
  execFileSync('qlmanage', ['-t', '-s', '1024', '-o', tmpDir, svgPath], { stdio: 'ignore' });
  const rendered = path.join(tmpDir, 'icon.svg.png');
  if (!fs.existsSync(rendered)) {
    throw new Error('qlmanage failed to render icon.svg.png');
  }
  fs.copyFileSync(rendered, pngPath);
  fs.rmSync(tmpDir, { recursive: true, force: true });

  // 2. Build macOS .icns via sips + iconutil
  fs.rmSync(iconsetDir, { recursive: true, force: true });
  fs.mkdirSync(iconsetDir, { recursive: true });
  const sizes = [16, 32, 64, 128, 256, 512];
  for (const s of sizes) {
    execFileSync('sips', ['-z', String(s), String(s), pngPath, '--out', path.join(iconsetDir, `icon_${s}x${s}.png`)], { stdio: 'ignore' });
    execFileSync('sips', ['-z', String(s * 2), String(s * 2), pngPath, '--out', path.join(iconsetDir, `icon_${s}x${s}@2x.png`)], { stdio: 'ignore' });
  }
  execFileSync('iconutil', ['-c', 'icns', iconsetDir, '-o', icnsPath], { stdio: 'ignore' });

  // 3. Build Windows multi-size .ico (PNG-in-ICO format supported by Windows Vista+)
  const icoSizes = [16, 32, 48, 64, 128, 256];
  const pngBuffers = icoSizes.map((s) => {
    const p = path.join(iconsetDir, `ico_${s}.png`);
    execFileSync('sips', ['-z', String(s), String(s), pngPath, '--out', p], { stdio: 'ignore' });
    return { size: s, buf: fs.readFileSync(p) };
  });

  const header = Buffer.alloc(6);
  header.writeUInt16LE(0, 0); // reserved
  header.writeUInt16LE(1, 2); // type 1 = ICO
  header.writeUInt16LE(pngBuffers.length, 4);

  const dirEntries = [];
  let offset = 6 + pngBuffers.length * 16;
  for (const { size, buf } of pngBuffers) {
    const entry = Buffer.alloc(16);
    entry.writeUInt8(size >= 256 ? 0 : size, 0);
    entry.writeUInt8(size >= 256 ? 0 : size, 1);
    entry.writeUInt8(0, 2);
    entry.writeUInt8(0, 3);
    entry.writeUInt16LE(1, 4);
    entry.writeUInt16LE(32, 6);
    entry.writeUInt32LE(buf.length, 8);
    entry.writeUInt32LE(offset, 12);
    dirEntries.push(entry);
    offset += buf.length;
  }

  fs.writeFileSync(icoPath, Buffer.concat([header, ...dirEntries, ...pngBuffers.map((x) => x.buf)]));
  fs.rmSync(iconsetDir, { recursive: true, force: true });
  console.log('Generated assets/icon.png, assets/icon.icns, assets/icon.ico');
}
