import { useQuery } from '@tanstack/react-query';

import { suggestionsApi, type SuggestionCounts } from '../../lib/suggestionsApi';

/** Kept apart from the pages, like the other counts: every shell imports it for the badges. */
export const suggestionCountsQueryKey = ['suggestion-counts'] as const;

const NONE: SuggestionCounts = { planner: 0, skills: 0, character: 0, wiki: 0, knowledge: 0 };

/** Suggestions of Janus that wait for a yes or no, by kind; none while loading or on error. */
export const useSuggestionCounts = (): SuggestionCounts =>
  // Changes arrive over `/ws/changes`; a routine for a skill only shows up after some chats.
  useQuery({
    queryKey: suggestionCountsQueryKey,
    queryFn: async () => (await suggestionsApi.counts()).data,
    refetchInterval: 300000,
  }).data ?? NONE;

const NOUNS: Record<keyof SuggestionCounts, [one: string, many: string]> = {
  planner: ['suggestion for your day', 'suggestions for your day'],
  skills: ['suggested skill', 'suggested skills'],
  character: ["suggested change to Janus's character", "suggested changes to Janus's character"],
  wiki: ['suggested wiki change', 'suggested wiki changes'],
  knowledge: ['possible duplicate in Knowledge', 'possible duplicates in Knowledge'],
};

export interface NavCount {
  count: number;
  /** Says what `count` counts. */
  label: string;
}

/** The count of one kind with its spoken label. */
export const suggestionCount = (counts: SuggestionCounts, kind: keyof SuggestionCounts): NavCount => ({
  count: counts[kind],
  label: `${counts[kind]} ${NOUNS[kind][counts[kind] === 1 ? 0 : 1]}`,
});

/** One badge for several counts, or none when nothing waits. */
export const badgeOf = (...parts: NavCount[]): { badge?: number; badgeLabel?: string } => {
  const open = parts.filter((part) => part.count > 0);
  if (open.length === 0) return {};
  return { badge: open.reduce((sum, part) => sum + part.count, 0), badgeLabel: open.map((part) => part.label).join(', ') };
};
