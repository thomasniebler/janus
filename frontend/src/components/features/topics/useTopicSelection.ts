import { useQuery } from '@tanstack/react-query';
import { useSearchParams } from 'react-router-dom';

import { wikiApi } from '../../../api';
import type { TopicsOverview } from '../../../lib/topicsOverview';
import type { WikiPageSummary } from '../../../types';

/** What is open beside the list. */
export type OpenItem = { kind: 'topic'; id: number } | { kind: 'entry'; id: number } | { kind: 'page'; id: number };

/** The two lists, and the groups Janus suggests for the second one. */
export type ListView = 'topics' | 'knowledge' | 'groups';

const isListView = (value: string | null): value is ListView => value === 'topics' || value === 'knowledge' || value === 'groups';

/** The listed page a `[[name]]` link means: exact title (case-insensitive) or slug, never a fuzzy match. */
const findWikiPage = (pages: WikiPageSummary[], name: string) => {
  const wanted = name.toLowerCase();
  return pages.find((page) => page.title.trim().toLowerCase() === wanted || page.slug === wanted) ?? null;
};

/** What a page is about, so that a link to the page opens the topic or the entry. */
const subjectOfPage = (overview: TopicsOverview | undefined, pageId: number): OpenItem => {
  const topic = overview?.topics.find((row) => row.page_id === pageId);
  if (topic) return { kind: 'topic', id: topic.id };
  const entry = overview?.knowledge.find((row) => row.page_id === pageId);
  return entry?.id ? { kind: 'entry', id: entry.id } : { kind: 'page', id: pageId };
};

const idParam = (params: URLSearchParams, name: string): number | null => {
  const id = Number.parseInt(params.get(name) ?? '', 10);
  return Number.isInteger(id) ? id : null;
};

/**
 * What the address says is open: `topic`, `entry` (knowledge), `page` (a page by its id) or `wiki` (a page by its
 * title, as `[[Page Title]]` links set it), and which list `view` shows. Every choice is a step for the Back button.
 */
export const useTopicSelection = (overview: TopicsOverview | undefined) => {
  const [searchParams, setSearchParams] = useSearchParams();
  const name = searchParams.get('wiki')?.trim() || null;
  const { data: matches } = useQuery<WikiPageSummary[]>({
    queryKey: ['wiki-pages', name],
    queryFn: async () => (await wikiApi.listPages({ query: name ?? '' })).data,
    enabled: name !== null,
  });
  const topicId = idParam(searchParams, 'topic');
  const entryId = idParam(searchParams, 'entry');
  const namedPage = name !== null && matches ? findWikiPage(matches, name) : null;
  const pageId = idParam(searchParams, 'page') ?? namedPage?.id ?? null;

  const open = ((): OpenItem | null => {
    if (topicId !== null) return { kind: 'topic', id: topicId };
    if (entryId !== null) return { kind: 'entry', id: entryId };
    // A page waits for the overview, which knows what it is about.
    return pageId !== null && overview ? subjectOfPage(overview, pageId) : null;
  })();

  const requested = searchParams.get('view');
  const view: ListView = isListView(requested) ? requested : open && open.kind !== 'topic' ? 'knowledge' : 'topics';

  const go = (next: { open?: OpenItem | null; view?: ListView }) => {
    const params = new URLSearchParams({ tab: 'topics' });
    const shown = next.open === undefined ? open : next.open;
    if (next.view) params.set('view', next.view);
    if (shown) params.set(shown.kind, String(shown.id));
    setSearchParams(params);
  };

  return {
    open,
    view,
    /** The linked name when the search finished without an exact match. */
    missingName: name !== null && matches && !namedPage ? name : null,
    openItem: (item: OpenItem) => go({ open: item }),
    openPage: (id: number) => go({ open: subjectOfPage(overview, id) }),
    /** Back to the list the open item is in. */
    close: () => go({ open: null, view: view === 'topics' ? undefined : 'knowledge' }),
    showList: (next: ListView) => go({ view: next }),
  };
};
