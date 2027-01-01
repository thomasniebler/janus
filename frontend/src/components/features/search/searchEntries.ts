import type { SearchHit } from '../../../lib/searchApi';
import { PAGE_IDS, SETTINGS_SUB_TABS } from '../../../pages/settingsTabs';
import type { NavItem } from '../../layout/useNavItems';

/** One line of the search field: where it leads and what it is. */
export interface SearchEntry {
  key: string;
  title: string;
  /** What kind of thing it is, and for a hit when it is from. */
  detail: string;
  snippet?: string;
  path: string;
}

const SOURCE_NAMES: Record<string, string> = { mail: 'Mail', tasks: 'Task', topics: 'Topic' };

/** Where a hit is shown; a source without a page of its own leads nowhere and is left out. */
const pathOfHit = (hit: SearchHit): string | null => {
  if (hit.source === 'mail') return `/emails?email=${hit.id}`;
  if (hit.source === 'tasks') return '/day';
  if (hit.source === 'topics') return '/memory?tab=topics';
  return null;
};

export const hitEntries = (hits: SearchHit[]): SearchEntry[] =>
  hits.flatMap((hit) => {
    const path = pathOfHit(hit);
    if (!path) return [];
    const kind = SOURCE_NAMES[hit.source] ?? hit.source;
    return [{ key: `${hit.source}:${hit.id}`, title: hit.title, detail: hit.when ? `${kind} · ${hit.when}` : kind, snippet: hit.snippet, path }];
  });

const capitalised = (id: string): string => id.charAt(0).toUpperCase() + id.slice(1);

/** The pages of the app and of Settings, which the field finds by name without asking the server. */
export const pageEntries = (navItems: NavItem[]): SearchEntry[] => [
  ...navItems.map((item) => ({ key: `page:${item.path}`, title: item.name, detail: 'Page', path: item.path })),
  { key: 'page:/emails', title: 'Emails', detail: 'Page', path: '/emails' },
  { key: 'page:/waiting', title: 'Waiting for you', detail: 'Page', path: '/waiting' },
  ...PAGE_IDS.flatMap((tab) => [
    { key: `settings:${tab}`, title: capitalised(tab), detail: 'Settings', path: `/settings?tab=${tab}` },
    ...(SETTINGS_SUB_TABS[tab] ?? []).map((sub) => ({
      key: `settings:${tab}:${sub.id}`,
      title: sub.name,
      detail: `Settings · ${capitalised(tab)}`,
      path: `/settings?tab=${tab}&sub=${sub.id}`,
    })),
  ]),
];

/** The pages whose name holds every word typed. */
export const matchingPages = (entries: SearchEntry[], query: string): SearchEntry[] => {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  if (words.length === 0) return [];
  return entries.filter((entry) => words.every((word) => `${entry.title} ${entry.detail}`.toLowerCase().includes(word)));
};
