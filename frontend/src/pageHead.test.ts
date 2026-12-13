import { describe, expect, it } from 'vitest';
import indexHtml from '../index.html?raw';
import janusSvg from '../public/assets/janus.svg?raw';
import indexCss from './index.css?raw';
import { JANUS_MARK_SRC } from './components/ui/JanusMark';

// Every file Vite copies from public/ to the site root, keyed by its served path.
const publicFiles = new Set(
  Object.keys(import.meta.glob('../public/**/*', { query: '?url', eager: true })).map((path) =>
    path.replace(/^\.\.\/public/, '')
  )
);

const head = new DOMParser().parseFromString(indexHtml, 'text/html').head;

describe('index.html head', () => {
  it('names the tab Janus', () => {
    expect(head.querySelector('title')?.textContent).toBe('Janus');
  });

  it('points every icon link at a file that ships in public/', () => {
    const icons = [...head.querySelectorAll('link[rel~="icon"]')];
    expect(icons.length).toBeGreaterThan(0);
    for (const link of icons) {
      expect(publicFiles).toContain(link.getAttribute('href'));
    }
  });

  it('uses the same file for the favicon and the in-app mark', () => {
    expect(head.querySelector('link[rel~="icon"]')?.getAttribute('href')).toBe(JANUS_MARK_SRC);
  });
});

describe('Janus owl mark', () => {
  it('draws only with UIv2 design tokens', () => {
    const tokens = new Set(
      [...indexCss.matchAll(/--color-v2-[\w-]+:\s*(#[0-9a-f]{6})\b/gi)].map(([, hex]) => hex.toLowerCase())
    );
    const fills = [...janusSvg.matchAll(/(?:fill|stroke)="(#[0-9a-f]{3,8})"/gi)].map(([, hex]) => hex.toLowerCase());
    expect(fills.length).toBeGreaterThan(0);
    expect(fills.filter((hex) => !tokens.has(hex))).toEqual([]);
  });

  it('keeps the hard-edged UIv2 geometry', () => {
    expect(janusSvg).not.toMatch(/\brx=/);
  });
});
