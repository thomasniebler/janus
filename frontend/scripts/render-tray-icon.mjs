// Renders the default shell's owl (public/assets/janus-v1.svg) into the PNG the desktop tray
// shows (src/janus/desktop/janus-tray.png). pystray needs a raster image and Pillow cannot
// read SVG, so the PNG is committed; rerun this after changing the owl:
//   npm run render:tray-icon
import { readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from '@playwright/test';

const here = dirname(fileURLToPath(import.meta.url));
const source = resolve(here, '../public/assets/janus-v1.svg');
const target = resolve(here, '../../src/janus/desktop/janus-tray.png');
const SIZE = 128;

const svg = readFileSync(source, 'utf8');
const browser = await chromium.launch(
  process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : {}
);
try {
  const page = await browser.newPage({ viewport: { width: SIZE, height: SIZE }, deviceScaleFactor: 1 });
  await page.setContent(
    `<body style="margin:0;background:transparent">` +
      `<img width="${SIZE}" height="${SIZE}" src="data:image/svg+xml;base64,${Buffer.from(svg).toString('base64')}">` +
      `</body>`
  );
  await page.locator('img').evaluate((img) => img.decode());
  await page.screenshot({ path: target, omitBackground: true, clip: { x: 0, y: 0, width: SIZE, height: SIZE } });
  console.log(`Wrote ${target}`);
} finally {
  await browser.close();
}
