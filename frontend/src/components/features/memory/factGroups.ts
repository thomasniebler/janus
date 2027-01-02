import { Heart, MapPin, Repeat, Shapes, Users } from 'lucide-react';
import type { LucideIcon } from 'lucide-react';

import { parseServerDate } from '../../../lib/serverTime';
import type { AgentMemoryCategory, AgentMemoryFact } from '../../../types';

export const FACT_TEXTAREA_CLASS =
  'w-full rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-900 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/50 resize-y';

export const FACT_GROUPS: ReadonlyArray<{ category: AgentMemoryCategory; label: string; icon: LucideIcon }> = [
  { category: 'people', label: 'People', icon: Users },
  { category: 'habits', label: 'Habits', icon: Repeat },
  { category: 'likes', label: 'Likes', icon: Heart },
  { category: 'ongoing', label: 'Going on', icon: MapPin },
  { category: 'other', label: 'Other', icon: Shapes },
];

/** Facts of one group; a fact the nightly review has not sorted yet counts as "Other". */
export const factsIn = (facts: readonly AgentMemoryFact[], category: AgentMemoryCategory): AgentMemoryFact[] =>
  facts.filter((fact) => (fact.category ?? 'other') === category);

/** How long Janus asks about something it learned. After that the fact simply stays. */
const ASK_FOR_MS = 7 * 24 * 60 * 60 * 1000;

/** The user wrote, edited or confirmed it: confirmed, with no quote from a chat as evidence. */
const isSettled = (fact: AgentMemoryFact): boolean => fact.verification === 'confirmed' && !fact.evidence_quote;

/** Old facts Janus keeps using and asks about (the memory review marks them), the longest asked first. */
export const factsToCheckAgain = (facts: readonly AgentMemoryFact[]): AgentMemoryFact[] =>
  facts
    .filter((fact) => fact.status === 'active' && Boolean(fact.confirm_asked_at))
    .sort((a, b) => (a.confirm_asked_at ?? '').localeCompare(b.confirm_asked_at ?? ''));

/** Facts Janus wrote in the last week that the user has not looked at, newest first. */
export const factsToConfirm = (facts: readonly AgentMemoryFact[], now: Date): AgentMemoryFact[] =>
  facts
    .filter((fact) => {
      const created = parseServerDate(fact.created_at)?.getTime() ?? 0;
      return fact.source === 'agent' && fact.status === 'active' && !isSettled(fact) && now.getTime() - created < ASK_FOR_MS;
    })
    .sort((a, b) => b.id - a.id);
