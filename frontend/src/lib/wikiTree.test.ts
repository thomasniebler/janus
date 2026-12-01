import { describe, expect, it } from 'vitest';
import type { WikiPageSummary } from '../types';
import { ancestorIds, buildWikiTree, subtreeIds } from './wikiTree';

const page = (id: number, title: string, parent_id: number | null = null): WikiPageSummary => ({
  id,
  slug: title.toLowerCase().replace(/\s+/g, '-'),
  title,
  subject_type: 'entity',
  parent_id,
  user_edited: false,
  updated_at: '2026-12-01T00:00:00Z',
  pending_proposals: 0,
});

const titles = (nodes: ReturnType<typeof buildWikiTree>): unknown[] =>
  nodes.map((node) => (node.children.length ? [node.page.title, titles(node.children)] : node.page.title));

describe('buildWikiTree', () => {
  it('nests pages under their parents and sorts every level by title', () => {
    const pages = [page(1, 'ETO Explorer'), page(2, 'ETO UI', 1), page(3, 'ETO API', 1), page(4, 'Acme'), page(5, 'Auth', 3)];
    expect(titles(buildWikiTree(pages))).toEqual(['Acme', ['ETO Explorer', [['ETO API', ['Auth']], 'ETO UI']]]);
  });

  it('keeps pages whose parent is missing or part of a cycle at the top level', () => {
    const pages = [page(1, 'Orphan', 99), page(2, 'A', 3), page(3, 'B', 2)];
    const tree = buildWikiTree(pages);
    const all = (nodes: typeof tree): string[] => nodes.flatMap((node) => [node.page.title, ...all(node.children)]);
    expect(all(tree).sort()).toEqual(['A', 'B', 'Orphan']);
    expect(tree.map((node) => node.page.title)).toContain('Orphan');
  });
});

describe('subtreeIds and ancestorIds', () => {
  const pages = [page(1, 'Root'), page(2, 'Middle', 1), page(3, 'Leaf', 2), page(4, 'Other')];

  it('collects a page and everything under it', () => {
    expect([...subtreeIds(pages, 1)].sort()).toEqual([1, 2, 3]);
    expect([...subtreeIds(pages, 4)]).toEqual([4]);
  });

  it('lists the pages above a page, nearest first', () => {
    expect(ancestorIds(pages, 3)).toEqual([2, 1]);
    expect(ancestorIds(pages, 1)).toEqual([]);
    expect(ancestorIds(pages, null)).toEqual([]);
  });
});
