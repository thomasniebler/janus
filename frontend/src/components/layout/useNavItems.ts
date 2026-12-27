import { useMemo } from 'react';
import { Book, Brain, CalendarDays, LayoutDashboard, ListChecks, Mail, MessageSquare, Settings, Target } from 'lucide-react';
import type { LucideIcon } from 'lucide-react';
import { useOpenProposalCount } from '../features/triggers/triggerProposalCount';
import { coachQuestionBadgeLabel, useOpenCoachQuestionCount } from '../features/coaches/coachQuestions';
import { newConversationsBadgeLabel, useNewJanusConversationCount } from '../features/janusConversations';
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

const NAV_ITEMS: NavItem[] = [
  { name: 'Dashboard', shortName: 'Home', path: '/', icon: LayoutDashboard },
  { name: 'Chat', shortName: 'Chat', path: '/chat', icon: MessageSquare },
  { name: 'Memory & Knowledge', shortName: 'Memory', path: '/memory', icon: Brain },
  { name: 'Agent Tasks', shortName: 'Tasks', path: '/tasks', icon: ListChecks },
  { name: 'Planner', shortName: 'Planner', path: '/planner', icon: CalendarDays },
  { name: 'Coaches', shortName: 'Coaches', path: '/coaches', icon: Target },
  { name: 'Email Preview', shortName: 'Email', path: '/emails', icon: Mail },
  { name: 'Settings', shortName: 'Settings', path: '/settings', icon: Settings },
  { name: 'Documentation', shortName: 'Docs', path: '/docs', icon: Book },
];

/** Spoken label for the suggested-automations count (JAN-235). */
export const proposalBadgeLabel = (count: number): string =>
  `${count} suggested automation${count === 1 ? '' : 's'} awaiting review`;

/**
 * Shared primary navigation used by all shells. Settings carries the
 * count of automations Janus suggested that await review (they live on
 * Settings -> Triggers) plus peer questions awaiting approval (Settings ->
 * Tools & Safety); Chat carries the count of conversations Janus started
 * that are still unread (JAN-319); Coaches carries the coaches' open questions.
 */
export const useNavItems = (): NavItem[] => {
  const openProposals = useOpenProposalCount();
  const newConversations = useNewJanusConversationCount();
  const waitingQuestions = useWaitingPeerQuestionCount();
  const coachQuestions = useOpenCoachQuestionCount();
  return useMemo(
    () =>
      NAV_ITEMS.map((item) => {
        if (item.path === '/settings' && openProposals + waitingQuestions > 0) {
          const labels = [
            ...(openProposals > 0 ? [proposalBadgeLabel(openProposals)] : []),
            ...(waitingQuestions > 0 ? [peerQuestionBadgeLabel(waitingQuestions)] : []),
          ];
          return { ...item, badge: openProposals + waitingQuestions, badgeLabel: labels.join(', ') };
        }
        if (item.path === '/chat' && newConversations > 0) {
          return { ...item, badge: newConversations, badgeLabel: newConversationsBadgeLabel(newConversations) };
        }
        if (item.path === '/coaches' && coachQuestions > 0) {
          return { ...item, badge: coachQuestions, badgeLabel: coachQuestionBadgeLabel(coachQuestions) };
        }
        return item;
      }),
    [openProposals, newConversations, waitingQuestions, coachQuestions]
  );
};

/** True when `pathname` is inside the route owned by `item`. */
export const isNavItemActive = (item: NavItem, pathname: string): boolean =>
  pathname === item.path || (item.path !== '/' && pathname.startsWith(item.path));

/**
 * True on the full-width chat page, where shells render no sidebar/inline chat
 * so the tab's chat session is never shown twice (JAN-248).
 */
export const isChatRoute = (pathname: string): boolean => pathname === '/chat' || pathname.startsWith('/chat/');
