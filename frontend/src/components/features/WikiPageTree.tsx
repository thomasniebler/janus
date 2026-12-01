import React, { useMemo, useState } from 'react';
import { ChevronDown, ChevronRight } from 'lucide-react';
import type { WikiPageSummary } from '../../types';
import { ancestorIds, buildWikiTree, type WikiTreeNode } from '../../lib/wikiTree';
import { Badge } from '../ui/Badge';

type WikiPageTreeProps = {
  pages: WikiPageSummary[];
  current: number | null;
  onPick: (id: number) => void;
};

const PageBadges: React.FC<{ page: WikiPageSummary }> = ({ page }) => (
  <span className="flex flex-wrap gap-1 mt-1">
    <Badge variant="gray">{page.subject_type === 'topic' ? 'Topic' : 'Entity'}</Badge>
    {page.pending_proposals > 0 && (
      <Badge variant="warning">
        {page.pending_proposals} proposal{page.pending_proposals === 1 ? '' : 's'}
      </Badge>
    )}
    {!page.synthesized_at && !page.user_edited && <Badge variant="gray">not written</Badge>}
  </span>
);

type NodeProps = {
  node: WikiTreeNode;
  depth: number;
  current: number | null;
  expanded: Set<number>;
  onToggle: (id: number) => void;
  onPick: (id: number) => void;
};

const TreeNode: React.FC<NodeProps> = ({ node, depth, current, expanded, onToggle, onPick }) => {
  const { page, children } = node;
  const open = expanded.has(page.id);
  return (
    <li>
      <div className="flex items-start gap-1" style={{ paddingLeft: `${depth * 0.75}rem` }}>
        {children.length > 0 ? (
          <button
            type="button"
            className="mt-2 rounded p-0.5 text-gray-400 hover:text-gray-700 dark:hover:text-gray-200"
            aria-label={`Subpages of ${page.title}`}
            aria-expanded={open}
            onClick={() => onToggle(page.id)}
          >
            {open ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
          </button>
        ) : (
          <span className="w-[1.125rem] shrink-0" aria-hidden />
        )}
        <button
          type="button"
          onClick={() => onPick(page.id)}
          aria-current={current === page.id ? 'page' : undefined}
          className={`min-w-0 flex-1 text-left rounded-xl px-2 py-2 text-sm hover:bg-gray-50 dark:hover:bg-gray-800 ${
            current === page.id ? 'bg-gray-100 dark:bg-gray-800 font-semibold' : ''
          }`}
        >
          <span className="block truncate">
            {page.title}
            {children.length > 0 && (
              <span className="ml-1 text-xs font-normal text-gray-400">({children.length})</span>
            )}
          </span>
          <PageBadges page={page} />
        </button>
      </div>
      {open && children.length > 0 && (
        <ul aria-label={`Under ${page.title}`}>
          {children.map((child) => (
            <TreeNode
              key={child.page.id}
              node={child}
              depth={depth + 1}
              current={current}
              expanded={expanded}
              onToggle={onToggle}
              onPick={onPick}
            />
          ))}
        </ul>
      )}
    </li>
  );
};

/**
 * The wiki pages as a collapsible tree: group pages (such as "ETO Explorer") hold the pages filed under them.
 * The branch holding the open page starts expanded.
 */
export const WikiPageTree: React.FC<WikiPageTreeProps> = ({ pages, current, onPick }) => {
  const tree = useMemo(() => buildWikiTree(pages), [pages]);
  const [toggled, setToggled] = useState<Map<number, boolean>>(new Map());
  const expanded = useMemo(() => {
    const ids = new Set(ancestorIds(pages, current));
    for (const [id, open] of toggled) {
      if (open) ids.add(id);
      else ids.delete(id);
    }
    return ids;
  }, [pages, current, toggled]);
  const onToggle = (id: number) => setToggled((previous) => new Map(previous).set(id, !expanded.has(id)));
  return (
    <ul aria-label="Wiki pages" className="space-y-1">
      {tree.map((node) => (
        <TreeNode
          key={node.page.id}
          node={node}
          depth={0}
          current={current}
          expanded={expanded}
          onToggle={onToggle}
          onPick={onPick}
        />
      ))}
    </ul>
  );
};

/** Search results: a flat list, since matches can sit anywhere in the tree. */
export const WikiPageResults: React.FC<WikiPageTreeProps> = ({ pages, current, onPick }) => (
  <ul className="space-y-1" aria-label="Wiki pages">
    {pages.map((page) => (
      <li key={page.id}>
        <button
          type="button"
          onClick={() => onPick(page.id)}
          aria-current={current === page.id ? 'page' : undefined}
          className={`w-full text-left rounded-xl px-3 py-2 text-sm hover:bg-gray-50 dark:hover:bg-gray-800 ${
            current === page.id ? 'bg-gray-100 dark:bg-gray-800 font-semibold' : ''
          }`}
        >
          <span className="block truncate">{page.title}</span>
          <PageBadges page={page} />
        </button>
      </li>
    ))}
  </ul>
);
