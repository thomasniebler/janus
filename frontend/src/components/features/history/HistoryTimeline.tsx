import React, { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';

import { toChatMessages } from '../../../contexts/chatFrames';
import { historyApi, type TimelineDecision, type TimelineTopic } from '../../../lib/historyApi';
import { formatServerDate } from '../../../lib/serverTime';
import { Card } from '../../ui/Card';
import { ChatMessageRow } from '../ChatMessageRow';
import { byMonth, layoutTimeline, ticks, type Bar, type TopicFilter } from './timelineLayout';

const MUTED = 'text-gray-500 dark:text-gray-400 uiv2:text-v2-text-muted uiv3:text-v3-text-muted uiv4:text-v4-ink-muted';
const RULE = 'border-gray-500/25';
const BAR: Record<TimelineTopic['state'], string> = {
  open: 'bg-amber-400',
  finished: 'bg-emerald-600',
  faded: 'bg-gray-500/35',
};
const DECISION = 'text-sky-600 dark:text-sky-300 uiv4:text-sky-700';
/** Width of the column with the topics' names, left of the bars. */
const NAMES = 'w-40 lg:w-56';

const day = (value: string | null) => formatServerDate(value, { day: 'numeric', month: 'short' }) ?? '';
const span = (topic: TimelineTopic) => `${day(topic.started_at)} – ${topic.ended_at ? day(topic.ended_at) : 'now'}`;

/** What the bars and marks mean. */
const Legend: React.FC = () => (
  <ul aria-label="Legend" className={`flex flex-wrap gap-x-4 gap-y-1 text-xs ${MUTED}`}>
    {(
      [
        ['open', 'open topic'],
        ['finished', 'finished'],
        ['faded', "faded from Janus's memory"],
      ] as const
    ).map(([state, name]) => (
      <li key={state} className="flex items-center gap-1.5">
        <span aria-hidden="true" className={`h-2 w-5 rounded-full ${BAR[state]}`} />
        {name}
      </li>
    ))}
    <li className="flex items-center gap-1.5">
      <span aria-hidden="true" className="h-2 w-2 rotate-45 bg-sky-400" />
      decision
    </li>
    <li>✓ topic end</li>
  </ul>
);

const BarRow: React.FC<{ bar: Bar; isSelected: boolean; onSelect: () => void }> = ({ bar, isSelected, onSelect }) => {
  const { topic } = bar;
  const isFaded = topic.state === 'faded';
  return (
    <button
      type="button"
      data-testid="timeline-row"
      aria-pressed={isSelected}
      aria-label={`${topic.title}, ${span(topic)}, ${topic.decisions.length} decision${topic.decisions.length === 1 ? '' : 's'}`}
      onClick={onSelect}
      className={`flex h-9 w-full items-center text-left hover:bg-gray-500/10 ${isSelected ? 'bg-gray-500/15' : ''}`}
    >
      <span className={`${NAMES} shrink-0 truncate px-3 text-sm ${isFaded ? MUTED : ''}`}>{topic.title}</span>
      <span className="relative mr-4 h-full min-w-0 flex-1">
        <span
          aria-hidden="true"
          data-state={topic.state}
          className={`absolute top-1/2 h-3 -translate-y-1/2 ${topic.state === 'open' ? 'rounded-l-full' : 'rounded-full'} ${BAR[topic.state]}`}
          style={{ left: `${bar.left}%`, width: `${bar.width}%` }}
        />
        {bar.marks.map((mark) => (
          <span
            key={mark.id}
            aria-hidden="true"
            title={mark.text}
            className={`absolute top-1/2 h-2.5 w-2.5 -translate-x-1/2 -translate-y-1/2 rotate-45 bg-sky-400 ring-2 ring-black/40 ${isFaded ? 'opacity-50' : ''}`}
            style={{ left: `${mark.at}%` }}
          />
        ))}
        {topic.ended_at && (
          <span aria-hidden="true" className={`absolute top-1/2 -translate-y-1/2 pl-1 text-xs ${isFaded ? MUTED : 'text-emerald-600'}`} style={{ left: `${bar.left + bar.width}%` }}>
            ✓
          </span>
        )}
      </span>
    </button>
  );
};

/** The messages around a decision, loaded when asked for. */
const DecisionMessages: React.FC<{ decision: TimelineDecision }> = ({ decision }) => {
  const { data, isLoading, isError } = useQuery({
    queryKey: ['history', 'decision', decision.id],
    queryFn: async () => (await historyApi.context(decision.id)).data,
  });
  if (isLoading) return <p className={`text-xs ${MUTED}`}>Loading…</p>;
  if (isError || !data) return <p role="alert" className="text-xs text-red-600 dark:text-red-400">The messages could not be loaded.</p>;
  return (
    <div role="group" aria-label={`Messages around: ${decision.text}`} className={`my-1 space-y-3 border-l-2 py-2 pl-3 ${RULE}`}>
      {toChatMessages(data.messages).map((message) => (
        <ChatMessageRow key={message.id} message={message} isActive={false} />
      ))}
    </div>
  );
};

const DecisionLine: React.FC<{ decision: TimelineDecision }> = ({ decision }) => {
  const [isOpen, setIsOpen] = useState(false);
  return (
    <li>
      <button
        type="button"
        aria-expanded={isOpen}
        onClick={() => setIsOpen(!isOpen)}
        className="flex w-full items-baseline gap-3 rounded py-1 text-left text-sm hover:bg-gray-500/10"
      >
        <time className={`w-14 shrink-0 text-xs ${MUTED}`}>{day(decision.decided_at)}</time>
        <span className={`shrink-0 ${DECISION}`}>◆</span>
        <span className="min-w-0 flex-1">{decision.text}</span>
      </button>
      {isOpen && <DecisionMessages decision={decision} />}
    </li>
  );
};

/** One topic in full: when it ran, what came of it, its decisions, and the way to the original. */
export const TopicDetail: React.FC<{ topic: TimelineTopic; showsDecisions?: boolean }> = ({ topic, showsDecisions = true }) => (
  <div data-testid="timeline-topic" className="space-y-1">
    <div className="flex flex-wrap items-baseline justify-between gap-x-3">
      <h2 className={`text-sm font-semibold ${topic.state === 'faded' ? MUTED : ''}`}>
        {topic.ended_at && '✓ '}
        {topic.title}
      </h2>
      <span className={`text-xs ${MUTED}`}>{span(topic)}</span>
    </div>
    {topic.result && <p className={`text-sm ${MUTED}`}>{topic.result}</p>}
    {showsDecisions && topic.decisions.length > 0 && (
      <ul aria-label={`Decisions in ${topic.title}`}>
        {topic.decisions.map((decision) => (
          <DecisionLine key={decision.id} decision={decision} />
        ))}
      </ul>
    )}
    {topic.thread_id != null && (
      <Link to={`/chat?conversation=${topic.thread_id}`} className="inline-block pt-1 text-xs underline underline-offset-4">
        Open the thread
      </Link>
    )}
    {topic.kind !== 'thread' && (
      <Link to="/chat" className="inline-block pt-1 text-xs underline underline-offset-4">
        Open the main chat
      </Link>
    )}
  </div>
);

interface HistoryTimelineProps {
  topics: TimelineTopic[];
  days: number;
  filter: TopicFilter;
  /** The moment the bars end at; the tests and stories fix it. */
  now?: number;
}

/**
 * Topics over time. From `md` on, bars on a time axis with the selected topic below; on a phone,
 * a list by month. Read-only: it shows what the chats hold and changes nothing.
 */
export const HistoryTimeline: React.FC<HistoryTimelineProps> = ({ topics, days, filter, now }) => {
  const [selectedKey, setSelectedKey] = useState<string | null>(null);
  const [openedAt] = useState(() => Date.now());
  const end = now ?? openedAt;
  const groups = layoutTimeline(topics, days, end, filter);
  const shown = groups.flatMap((group) => group.bars.map((bar) => bar.topic));
  const selected = shown.find((topic) => topic.key === selectedKey) ?? shown[0];
  if (shown.length === 0) {
    return <p className={`text-sm ${MUTED}`}>Nothing in this time. Topics appear here once a thread exists or a subject of the main chat is finished.</p>;
  }
  return (
    <>
      <div className="hidden space-y-3 md:block">
        <Card className="relative pb-2 pt-8">
          <div aria-hidden="true" className="pointer-events-none absolute inset-y-0 right-4 left-40 lg:left-56">
            {ticks(days, end).map((tick) => (
              <span key={`${tick.at}`} className={`absolute inset-y-0 border-l pl-1.5 pt-2 text-[11px] ${RULE} ${MUTED}`} style={{ left: `${tick.at}%` }}>
                {tick.name}
              </span>
            ))}
            <span className="absolute inset-y-0 right-0 border-r border-dashed border-amber-400/70" />
          </div>
          {groups.map((group) => (
            <section key={group.state} aria-label={group.name} className="relative">
              <h2 className={`px-3 pb-0.5 pt-3 text-[11px] uppercase tracking-wider ${MUTED}`}>{group.name}</h2>
              {group.bars.map((bar) => (
                <BarRow key={bar.topic.key} bar={bar} isSelected={bar.topic.key === selected.key} onSelect={() => setSelectedKey(bar.topic.key)} />
              ))}
            </section>
          ))}
        </Card>
        <Legend />
        <Card className="p-4">
          <TopicDetail key={selected.key} topic={selected} showsDecisions={filter.decisions} />
        </Card>
      </div>
      <div className="md:hidden">
        {byMonth(topics, filter).map((group) => (
          <section key={group.name} aria-label={group.name}>
            <h2 className={`pb-1.5 pt-3 text-[11px] uppercase tracking-wider ${MUTED}`}>{group.name}</h2>
            <ul className={`space-y-2 border-l pl-3 ${RULE}`}>
              {group.topics.map((topic) => (
                <li key={topic.key} className="relative">
                  <span aria-hidden="true" className={`absolute -left-[15px] bottom-1.5 top-1.5 w-1 rounded-full ${BAR[topic.state]}`} />
                  <Card className="px-3 py-2">
                    <TopicDetail topic={topic} showsDecisions={filter.decisions} />
                  </Card>
                </li>
              ))}
            </ul>
          </section>
        ))}
      </div>
    </>
  );
};
