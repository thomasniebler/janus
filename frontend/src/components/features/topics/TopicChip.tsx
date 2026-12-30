import React, { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Pencil, Tag } from 'lucide-react';
import { Link } from 'react-router-dom';

import { topicApi } from '../../../api';
import type { TopicLink, TopicRef } from '../../../lib/topicLinksApi';
import { topicPath, useSetTopic } from './topicLinks';

interface TopicItem {
  kind: TopicLink['kind'];
  id: number;
}

interface TopicChipProps {
  topic: TopicRef | null | undefined;
  /** What the topic belongs to; without it the topic cannot be changed here. */
  item?: TopicItem;
  className?: string;
}

/** Chooses one of the user's active topics, or none. */
const TopicSelect: React.FC<{ topic: TopicRef | null; item: TopicItem; onClose: () => void }> = ({ topic, item, onClose }) => {
  const setTopic = useSetTopic();
  const { data: topics, isError } = useQuery({
    queryKey: ['topics', 'choices'],
    queryFn: async () => (await topicApi.list({ status: 'active', limit: 100 })).data,
  });
  const choices = (topics ?? []).filter((choice) => !choice.is_group && choice.id !== topic?.id);
  const failed = isError || setTopic.isError;
  return (
    <span className="inline-flex items-center gap-2 text-xs">
      <select
        autoFocus
        aria-label="Topic"
        disabled={!topics || setTopic.isPending}
        value={topic?.id ?? ''}
        onKeyDown={(event) => event.key === 'Escape' && onClose()}
        onChange={(event) =>
          setTopic.mutate(
            { kind: item.kind, item_id: item.id, topic_id: event.target.value ? Number(event.target.value) : null },
            { onSuccess: onClose }
          )
        }
        className="max-w-56 rounded-lg border border-gray-200 bg-white px-2 py-1 text-xs dark:border-gray-700 dark:bg-gray-900"
      >
        <option value="">No topic</option>
        {topic && <option value={topic.id}>{topic.title}</option>}
        {choices.map((choice) => (
          <option key={choice.id} value={choice.id}>
            {choice.title}
          </option>
        ))}
      </select>
      <button type="button" onClick={onClose} className="font-medium text-gray-500 hover:underline dark:text-gray-400">
        Cancel
      </button>
      {failed && (
        <span role="alert" className="text-red-500">
          That did not work. Try again.
        </span>
      )}
    </span>
  );
};

/** The topic something belongs to, as a link to its page, and the way to change it. */
export const TopicChip: React.FC<TopicChipProps> = ({ topic, item, className = '' }) => {
  const [isChoosing, setIsChoosing] = useState(false);
  if (item && isChoosing) {
    return (
      <div className={className}>
        <TopicSelect topic={topic ?? null} item={item} onClose={() => setIsChoosing(false)} />
      </div>
    );
  }
  if (!topic) {
    return item ? (
      <div className={className}>
        <button
          type="button"
          onClick={() => setIsChoosing(true)}
          className="inline-flex items-center gap-1 text-[11px] text-gray-500 hover:underline dark:text-gray-400"
        >
          <Tag size={11} aria-hidden="true" /> Add to a topic
        </button>
      </div>
    ) : null;
  }
  return (
    <div className={`inline-flex min-w-0 max-w-full items-center gap-1 ${className}`}>
      <Link
        to={topicPath(topic.id)}
        title={`Open the topic “${topic.title}”`}
        className="inline-flex min-w-0 items-center gap-1 rounded-full border border-primary/20 bg-primary/10 px-2 py-0.5 text-[11px] font-semibold text-primary hover:underline"
      >
        <Tag size={11} className="shrink-0" aria-hidden="true" />
        <span className="truncate">{topic.title}</span>
      </Link>
      {item && (
        <button
          type="button"
          aria-label={`Change the topic ${topic.title}`}
          title="Change the topic"
          onClick={() => setIsChoosing(true)}
          className="rounded p-1 text-gray-400 hover:text-gray-600 dark:hover:text-gray-200"
        >
          <Pencil size={11} />
        </button>
      )}
    </div>
  );
};
