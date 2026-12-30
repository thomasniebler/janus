import { describe, expect, it } from 'vitest';
import indexHtml from '../index.html?raw';
import indexCss from './index.css?raw';
import { DEFAULT_UI_VERSION, UI_VERSION_ICONS, UI_VERSIONS, type UIVersion } from './contexts/uiVersion';

// Every file Vite copies from public/ to the site root, keyed by its served path.
const publicFiles = new Set(
  Object.keys(import.meta.glob('../public/**/*', { query: '?url', eager: true })).map((path) =>
    path.replace(/^\.\.\/public/, '')
  )
);

const owlSources = import.meta.glob<string>('../public/assets/janus-*.svg', {
  query: '?raw',
  import: 'default',
  eager: true,
});
const owl = (version: UIVersion) => owlSources[`../public${UI_VERSION_ICONS[version]}`];

const head = new DOMParser().parseFromString(indexHtml, 'text/html').head;

const hexes = (source: string) => [...source.matchAll(/#[0-9a-f]{6}\b/gi)].map(([hex]) => hex.toLowerCase());
const drawnColours = (svg: string) =>
  [...svg.matchAll(/(?:fill|stroke)="(#[0-9a-f]{3,8})"/gi)].map(([, hex]) => hex.toLowerCase());

// Each shell's owl may only use that shell's palette. UIv1 (Classic) has no token block: its
// colours are the literal ones in index.css outside the `--color-v2-*` to `--color-v5-*` tokens.
const tokenLines = (prefix: string) => indexCss.split('\n').filter((line) => line.includes(prefix)).join('\n');
const palettes: Record<UIVersion, Set<string>> = {
  v1: new Set(hexes(indexCss.split('\n').filter((line) => !/--color-v[2345]-/.test(line)).join('\n'))),
  v2: new Set(hexes(tokenLines('--color-v2-'))),
  v3: new Set(hexes(tokenLines('--color-v3-'))),
  v4: new Set(hexes(tokenLines('--color-v4-'))),
  v5: new Set(hexes(tokenLines('--color-v5-'))),
};

describe('index.html head', () => {
  it('names the tab Janus', () => {
    expect(head.querySelector('title')?.textContent).toBe('Janus');
  });

  it('links the default shell’s owl, before the shell bootstrap can swap it', () => {
    const icon = head.querySelector('link[rel~="icon"]');
    expect(icon?.getAttribute('href')).toBe(UI_VERSION_ICONS[DEFAULT_UI_VERSION]);
    const bootstrap = head.querySelector('script[src="/ui-shell-bootstrap.js"]');
    expect(icon!.compareDocumentPosition(bootstrap!) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });
});

describe.each(UI_VERSIONS)('the %s owl', (version) => {
  it('ships in public/', () => {
    expect(publicFiles).toContain(UI_VERSION_ICONS[version]);
    expect(owl(version)).toMatch(/^<svg /);
  });

  it('draws only with its shell’s palette', () => {
    const colours = drawnColours(owl(version));
    expect(colours.length).toBeGreaterThan(0);
    expect(colours.filter((hex) => !palettes[version].has(hex))).toEqual([]);
  });

  it('matches the shell’s corners: rounded glass for Classic, hard edges otherwise', () => {
    expect(/\brx=/.test(owl(version))).toBe(version === 'v1');
  });

  // UIv4 is built around an owl character of its own.
  it.skipIf(version === 'v4')('is the same owl as the others, only recoloured', () => {
    const shape = (svg: string) => svg.replace(/(?:fill|stroke)="#[0-9a-f]+"/gi, '').replace(/ rx="\d+"/, '');
    expect(shape(owl(version))).toBe(shape(owl(DEFAULT_UI_VERSION)));
  });
});
