import React from 'react';
import { Brain, CalendarPlus, Mail, MessageSquare, Palmtree, ShieldCheck, Target, Users, Zap, type LucideIcon } from 'lucide-react';

import type { WaitingItem } from '../../../lib/waitingApi';
import { TopicChip } from '../topics/TopicChip';
import { ApprovalContent } from './ApprovalContent';
import { WaitingAnswers } from './WaitingAnswers';
import { waitingItemKey } from './waitingQueries';
import { waitingDetail, waitingKind, waitingTitle } from './waitingText';

const ICONS: Record<WaitingItem['kind'], LucideIcon> = {
  approval: ShieldCheck,
  question: MessageSquare,
  mail: Mail,
  planner_suggestion: CalendarPlus,
  coach_question: Target,
  peer_question: Users,
  conversation: MessageSquare,
  trigger_proposal: Zap,
  vacation_proposal: Palmtree,
  memory_check: Brain,
  memory_question: Brain,
};

const MUTED = 'text-gray-600 dark:text-gray-300 uiv2:text-v2-text-muted uiv4:text-v4-ink-muted uiv5:text-v5-muted';

const WaitingRow: React.FC<{ item: WaitingItem }> = ({ item }) => {
  const Icon = ICONS[item.kind];
  // A long answer needs the width of the whole row; short buttons stand beside the question.
  const isWide = item.approval != null || item.kind === 'coach_question';
  const detail = waitingDetail(item);
  return (
    <li
      aria-label={waitingTitle(item)}
      className="flex gap-3.5 rounded-xl border border-(--janus-card-border) p-4 uiv2:rounded-none uiv4:rounded-[24px] uiv4:border-0 uiv4:bg-[#fffdf8] md:uiv4:px-5 uiv5:rounded-none uiv5:border-0 uiv5:border-t uiv5:px-0"
    >
      <span className="mt-0.5 hidden h-10 w-10 shrink-0 items-center justify-center rounded-full uiv4:bg-v4-surface-strong md:flex">
        <Icon size={19} aria-hidden="true" />
      </span>
      <div className="min-w-0 flex-1 md:flex md:flex-wrap md:items-center md:gap-x-6">
        <div className={`min-w-0 flex-1 ${isWide ? 'md:basis-full' : 'md:basis-[20rem]'}`}>
          <p className={`text-[13px] ${MUTED}`}>{waitingKind(item)}</p>
          <h3 className="text-[17px] font-semibold leading-snug [overflow-wrap:anywhere]">{waitingTitle(item)}</h3>
          {detail && <p className={`mt-0.5 line-clamp-3 text-sm [overflow-wrap:anywhere] ${MUTED}`}>{detail}</p>}
          <TopicChip topic={item.topic} className="mt-1.5" />
        </div>
        {item.approval && <div className="mt-2.5 w-full"><ApprovalContent approval={item.approval} /></div>}
        <div className={`mt-3 ${isWide ? 'w-full' : 'md:my-1'}`}>
          <WaitingAnswers item={item} />
        </div>
      </div>
    </li>
  );
};

/** One part of the list, with its number. */
export const WaitingGroup: React.FC<{ title: string; hint: string; items: WaitingItem[] }> = ({ title, hint, items }) => (
  <section
    aria-label={title}
    className="rounded-2xl uiv4:rounded-[28px] uiv4:bg-v4-surface uiv4:p-4 md:uiv4:p-5"
  >
    <h2 className="text-xl font-semibold">
      {title} <span className={`ml-1 text-base ${MUTED}`}>{items.length}</span>
    </h2>
    <p className={`mb-3 text-sm ${MUTED}`}>{hint}</p>
    <ul className="space-y-2.5 uiv5:space-y-0">
      {items.map((item) => (
        <WaitingRow key={waitingItemKey(item)} item={item} />
      ))}
    </ul>
  </section>
);
