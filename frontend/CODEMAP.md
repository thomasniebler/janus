# Frontend Code Map

The React/Vite dashboard project.

| Path | Notes |
| --- | --- |
| `src/` | [`src/CODEMAP.md`](src/CODEMAP.md) |
| `e2e/` | [`e2e/CODEMAP.md`](e2e/CODEMAP.md) |
| `index.html`, `public/` | Vite entry; static assets incl. `public/assets/janus-v*.svg` (owl favicon per shell), `public/ui-shell-bootstrap.js` (mirrors `src/contexts/uiVersion.ts`), the web app manifest, `public/icons/` (app icons, the Classic owl) and the push service worker `public/sw.js` |
| `scripts/` | `render-tray-icon.mjs` (`npm run render:tray-icon`: Classic owl → `src/janus/desktop/janus-tray.png`) |
| `.storybook/` | Storybook config |
| `*.config.*`, `tsconfig*.json`, `package.json`, `knip.json`, `eslint.baseline.json` | Tooling config |
