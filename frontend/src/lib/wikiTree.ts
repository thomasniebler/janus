/**
 * The wiki page tree: pages nest under their `parent_id`. A page whose parent is not in the list (filtered out,
 * or a broken link) is shown at the top level, so no page ever disappears from the tree.
 */
import type { WikiPageSummary } from '../types';

export type WikiTreeNode = { page: WikiPageSummary; children: WikiTreeNode[] };

const byTitle = (a: WikiTreeNode, b: WikiTreeNode) =>
  a.page.title.localeCompare(b.page.title, undefined, { sensitivity: 'base' }) || a.page.id - b.page.id;

/** The pages as a forest, every level sorted by title. */
export const buildWikiTree = (pages: WikiPageSummary[]): WikiTreeNode[] => {
  const nodes = new Map(pages.map((page) => [page.id, { page, children: [] as WikiTreeNode[] }]));
  const roots: WikiTreeNode[] = [];
  for (const node of nodes.values()) {
    const parent = node.page.parent_id != null ? nodes.get(node.page.parent_id) : undefined;
    // A cycle can only come from corrupt data; its pages then stay reachable at the top level.
    if (parent && !isAncestorOf(nodes, node.page.id, parent.page.id)) parent.children.push(node);
    else roots.push(node);
  }
  const sort = (level: WikiTreeNode[]) => {
    level.sort(byTitle);
    level.forEach((node) => sort(node.children));
  };
  sort(roots);
  return roots;
};

/** Whether `ancestorId` sits above `pageId` (or is it). */
const isAncestorOf = (nodes: Map<number, WikiTreeNode>, ancestorId: number, pageId: number) => {
  const seen = new Set<number>();
  let current: number | null | undefined = pageId;
  while (current != null && !seen.has(current)) {
    if (current === ancestorId) return true;
    seen.add(current);
    current = nodes.get(current)?.page.parent_id;
  }
  return false;
};

/** The ids of `pageId` and every page under it: none of them can become its parent. */
export const subtreeIds = (pages: WikiPageSummary[], pageId: number): Set<number> => {
  const children = new Map<number, number[]>();
  for (const page of pages) {
    if (page.parent_id == null) continue;
    children.set(page.parent_id, [...(children.get(page.parent_id) ?? []), page.id]);
  }
  const ids = new Set<number>();
  const stack = [pageId];
  while (stack.length > 0) {
    const id = stack.pop()!;
    if (ids.has(id)) continue;
    ids.add(id);
    stack.push(...(children.get(id) ?? []));
  }
  return ids;
};

/** The ids of the pages above `pageId`, so the tree can open the branch that holds it. */
export const ancestorIds = (pages: WikiPageSummary[], pageId: number | null): number[] => {
  const parents = new Map(pages.map((page) => [page.id, page.parent_id ?? null]));
  const ids: number[] = [];
  let current = pageId !== null ? parents.get(pageId) ?? null : null;
  while (current !== null && !ids.includes(current)) {
    ids.push(current);
    current = parents.get(current) ?? null;
  }
  return ids;
};
