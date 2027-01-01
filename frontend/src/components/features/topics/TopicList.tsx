import React, { useState } from 'react';
import { ChevronDown, ChevronRight, Pin } from 'lucide-react';

import { formatServerDate } from '../../../lib/serverTime';
import { kindLabel, topicTrees, type OverviewKnowledge, type TopicNode, type TopicsOverview } from '../../../lib/topicsOverview';
import type { TopicStatus } from '../../../types';
import { Button } from '../../ui/Button';
import { ListRow, MoreRows } from './listRows';
import { FIRST_ROWS, MORE_ROWS, proposalNote } from './topicWords';
import type { OpenItem } from './useTopicSelection';

type RowProps = {
  knowledge: Map<number, OverviewKnowledge>;
  open: OpenItem | null;
  onOpen: (item: OpenItem) => void;
  onConfirm: (topicId: number) => void;
};

const shortDate = (value: string) => formatServerDate(value, { day: 'numeric', month: 'short' }) ?? '';

const holdsOpen = ({ topic, subtopics }: TopicNode, open: OpenItem | null): boolean =>
  open?.kind === 'topic' && (topic.id === open.id || subtopics.some((node) => holdsOpen(node, open)));

/** One topic; unfolded it shows its subtopics and its knowledge. */
const TopicRow: React.FC<RowProps & { node: TopicNode }> = ({ node, ...shared }) => {
  const { knowledge, open, onOpen, onConfirm } = shared;
  const { topic, subtopics } = node;
  const [unfolded, setUnfolded] = useState<boolean | null>(null);
  const entries = topic.knowledge_ids.flatMap((id) => knowledge.get(id) ?? []);
  const hasMore = subtopics.length + entries.length > 0;
  const isUnfolded = hasMore && (unfolded ?? holdsOpen(node, open));
  const Chevron = isUnfolded ? ChevronDown : ChevronRight;
  return (
    <li data-ui-item={`topic:${topic.id}`}>
      <div className="flex items-start gap-1">
        {hasMore ? (
          <button type="button" aria-expanded={isUnfolded} aria-label={`What belongs to ${topic.title}`} className="mt-1.5 shrink-0 p-1 text-gray-500" onClick={() => setUnfolded(!isUnfolded)}>
            <Chevron size={14} aria-hidden />
          </button>
        ) : (
          <span className="w-[22px] shrink-0" />
        )}
        <ListRow
          title={topic.title}
          detail={shortDate(topic.last_seen_at)}
          alert={proposalNote(topic.pending_proposals)}
          isOpen={open?.kind === 'topic' && open.id === topic.id}
          onOpen={() => onOpen({ kind: 'topic', id: topic.id })}
        />
        {topic.pinned && <Pin size={12} aria-label="Pinned" className="mt-3 shrink-0 text-primary" />}
        {topic.status === 'candidate' && (
          <Button type="button" size="sm" variant="ghost" aria-label={`Confirm ${topic.title}`} onClick={() => onConfirm(topic.id)}>
            Confirm
          </Button>
        )}
      </div>
      {isUnfolded && (
        <ul aria-label={`In ${topic.title}`} className="mb-1 ml-3 border-l border-gray-200 pl-2 dark:border-gray-700">
          {subtopics.map((child) => (
            <TopicRow key={child.topic.id} node={child} {...shared} />
          ))}
          {entries.map((entry) => (
            <li key={entry.id} className="flex">
              <ListRow
                title={entry.title}
                detail={kindLabel(entry.type)}
                alert={proposalNote(entry.pending_proposals)}
                isOpen={open?.kind === 'entry' && open.id === entry.id}
                onOpen={() => entry.id !== null && onOpen({ kind: 'entry', id: entry.id })}
              />
            </li>
          ))}
        </ul>
      )}
    </li>
  );
};

const Trees: React.FC<RowProps & { label: string; nodes: TopicNode[] }> = ({ label, nodes, ...shared }) => {
  const [shown, setShown] = useState(FIRST_ROWS);
  return (
    <>
      <ul aria-label={label}>
        {nodes.slice(0, shown).map((node) => (
          <TopicRow key={node.topic.id} node={node} {...shared} />
        ))}
      </ul>
      <MoreRows hidden={nodes.length - shown} what="topics" onMore={() => setShown(shown + MORE_ROWS)} />
    </>
  );
};

/** The topics that are not running, each kind folded away. */
const FOLDS: { status: TopicStatus; label: string; hint?: string }[] = [
  {
    status: 'candidate',
    label: 'Watching',
    hint: 'Janus keeps these out of briefings and digests until more mail mentions them, or until you confirm them.',
  },
  { status: 'snoozed', label: 'Snoozed' },
  { status: 'resolved', label: 'Finished' },
  { status: 'ignored', label: 'Ignored' },
];

type TopicListProps = Omit<RowProps, 'knowledge'> & {
  overview: TopicsOverview;
  /** The fold that is open; `active` is none, `all` every one. */
  unfolded: TopicStatus | 'all';
  onUnfold: (status: TopicStatus | 'all') => void;
};

/** What is going on, latest first, with what belongs to each topic; the rest waits folded below. */
export const TopicList: React.FC<TopicListProps> = ({ overview, unfolded, onUnfold, ...rest }) => {
  const knowledge = new Map(overview.knowledge.flatMap((entry) => (entry.id === null ? [] : [[entry.id, entry] as const])));
  const shared = { ...rest, knowledge };
  const running = topicTrees(overview.topics, 'active');
  return (
    <div className="space-y-2">
      {running.length > 0 ? (
        <Trees label="Running topics" nodes={running} {...shared} />
      ) : (
        <p className="px-2 py-3 text-sm text-gray-500 dark:text-gray-400">
          No topic is running. Janus starts one when your mail keeps coming back to something, or you add one with New.
        </p>
      )}
      {FOLDS.map(({ status, label, hint }) => {
        const nodes = topicTrees(overview.topics, status);
        if (nodes.length === 0) return null;
        const isOpen = unfolded === status || unfolded === 'all';
        const Chevron = isOpen ? ChevronDown : ChevronRight;
        return (
          <section key={status} aria-label={label} className="border-t border-gray-200 pt-2 dark:border-gray-700">
            <button
              type="button"
              aria-expanded={isOpen}
              className="flex w-full items-center gap-2 px-2 py-1.5 text-left text-sm"
              onClick={() => onUnfold(isOpen ? 'active' : status)}
            >
              <span className="flex-1">{label}</span>
              <span className="text-gray-500 dark:text-gray-400">{overview.topics.filter((topic) => topic.status === status).length}</span>
              <Chevron size={14} className="text-gray-500" aria-hidden />
            </button>
            {isOpen && (
              <>
                {hint && <p className="px-2 pb-1 text-xs text-gray-500 dark:text-gray-400">{hint}</p>}
                <Trees label={`${label} topics`} nodes={nodes} {...shared} />
              </>
            )}
          </section>
        );
      })}
    </div>
  );
};
