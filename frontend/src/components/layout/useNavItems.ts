import { useMemo } from 'react';
import { Book, Brain, CalendarDays, History, LayoutDashboard, MessageSquare, Settings, Target, Zap } from 'lucide-react';
import type { LucideIcon } from 'lucide-react';
import { useOpenProposalCount } from '../features/triggers/triggerProposalCount';
import { useHistoryEnabled } from '../features/history/timelineLayout';
import { coachQuestionBadgeLabel, useOpenCoachQuestionCount } from '../features/coaches/coachQuestions';
import { newConversationsBadgeLabel, useNewJanusConversationCount } from '../features/janusConversations';
import { badgeOf, suggestionCount, useSuggestionCounts, type NavCount } from '../features/suggestionCounts';
import { peerQuestionBadgeLabel, useWaitingPeerQuestionCount } from '../features/peerQuestionCount';

export interface NavItem {
  name: string;
  /** Name for the classic shell's phone row, where all entries share one line. */
  shortName?: string;
  path: string;
  icon: LucideIcon;
  /** Count shown as a badge next to the entry (0 or absent: none). */
  badge?: number;
  /** Spoken label for `badge`. */
  badgeLabel?: string;
}

/** An optional page: listed only while the user has it switched on. */
const HISTORY_PATH = '/history';

const NAV_ITEMS: NavItem[] = [
  { name: 'Chat', shortName: 'Chat', path: '/chat', icon: MessageSquare },
  { name: 'Dashboard', shortName: 'Home', path: '/now', icon: LayoutDashboard },
  { name: 'Memory', shortName: 'Memory', path: '/memory', icon: Brain },
  { name: 'Day', shortName: 'Day', path: '/day', icon: CalendarDays },
  { name: 'Automations', shortName: 'Automate', path: '/automations', icon: Zap },
  { name: 'Coaches', shortName: 'Coaches', path: '/coaches', icon: Target },
  { name: 'History', shortName: 'History', path: HISTORY_PATH, icon: History },
  { name: 'Settings', shortName: 'Settings', path: '/settings', icon: Settings },
  { name: 'Documentation', shortName: 'Docs', path: '/docs', icon: Book },
];

/** Spoken label for the suggested-automations count (JAN-235). */
export const proposalBadgeLabel = (count: number): string =>
  `${count} suggested automation${count === 1 ? '' : 's'} awaiting review`;

/**
 * Shared primary navigation used by all shells. Each entry carries the number of things that wait
 * for the user on its page: threads with something new from Janus (Chat), suggested tasks and events
 * (Day), wiki changes and duplicates (Memory), coaches' questions (Coaches), suggested
 * automations (Automations), and on Settings suggested skills and character changes plus questions from peers.
 * History is listed only while it is switched on.
 */
export const useNavItems = (): NavItem[] => {
  const openProposals = useOpenProposalCount();
  const newConversations = useNewJanusConversationCount();
  const waitingQuestions = useWaitingPeerQuestionCount();
  const coachQuestions = useOpenCoachQuestionCount();
  const suggestions = useSuggestionCounts();
  const hasHistory = useHistoryEnabled();
  return useMemo(() => {
    const waiting: Record<string, NavCount[]> = {
      '/chat': [{ count: newConversations, label: newConversationsBadgeLabel(newConversations) }],
      '/memory': [suggestionCount(suggestions, 'wiki'), suggestionCount(suggestions, 'knowledge')],
      '/day': [suggestionCount(suggestions, 'planner')],
      '/coaches': [{ count: coachQuestions, label: coachQuestionBadgeLabel(coachQuestions) }],
      '/automations': [{ count: openProposals, label: proposalBadgeLabel(openProposals) }],
      '/settings': [
        { count: waitingQuestions, label: peerQuestionBadgeLabel(waitingQuestions) },
        suggestionCount(suggestions, 'skills'),
        suggestionCount(suggestions, 'character'),
      ],
    };
    return NAV_ITEMS.filter((item) => item.path !== HISTORY_PATH || hasHistory).map((item) => ({
      ...item,
      ...badgeOf(...(waiting[item.path] ?? [])),
    }));
  }, [openProposals, newConversations, waitingQuestions, coachQuestions, suggestions, hasHistory]);
};

/** True when `pathname` is inside the route owned by `item`. */
export const isNavItemActive = (item: NavItem, pathname: string): boolean =>
  pathname === item.path || pathname.startsWith(`${item.path}/`);

/**
 * True on the full-width chat page, where shells render no sidebar/inline chat
 * so the tab's chat session is never shown twice (JAN-248).
 */
export const isChatRoute = (pathname: string): boolean => pathname === '/chat' || pathname.startsWith('/chat/');
