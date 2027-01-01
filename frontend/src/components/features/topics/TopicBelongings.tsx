import React from 'react';
import { useQuery } from '@tanstack/react-query';
import { Plus } from 'lucide-react';

import { topicLinksApi } from '../../../lib/topicLinksApi';
import { kindLabel, type OverviewKnowledge, type OverviewTopic, type TopicsOverview } from '../../../lib/topicsOverview';
import { LinkChips, type Linkable } from './LinkChips';
import { topicContentsQueryKey } from './topicLinks';
import { statusLabels } from './topicWords';
import { changeError, useLinkChange } from './useTopicsOverview';

const topicKind = (topic: OverviewTopic) => (topic.status === 'active' ? 'Topic' : `Topic, ${statusLabels[topic.status]}`);
const topicItem = (topic: OverviewTopic, note?: string): Linkable => ({ key: `topic:${topic.id}`, title: topic.title, kind: topicKind(topic), note });
const entryItem = (entry: OverviewKnowledge, note?: string): Linkable => ({ key: `entry:${entry.id}`, title: entry.title, kind: kindLabel(entry.type), note });

/** Splits a chip's key into what it is and its id. */
const parts = (key: string) => {
  const [kind, id] = key.split(':');
  return { isTopic: kind === 'topic', id: Number(id) };
};

const alsoIn = (titles: string[]) =>
  titles.length === 0 ? undefined : `also in ${titles[0]}${titles.length > 1 ? ` and ${titles.length - 1} more` : ''}`;

type OpenProps = { overview: TopicsOverview; onOpenTopic: (id: number) => void; onOpenEntry: (id: number) => void };

/** The concepts, people and subtopics of a topic. Knowledge can belong to several topics, a topic lies under one other. */
export const TopicBelongings: React.FC<OpenProps & { topicId: number }> = ({ overview, topicId, onOpenTopic, onOpenEntry }) => {
  const { topics, knowledge } = overview;
  const change = useLinkChange();
  const { data: contents } = useQuery({
    queryKey: topicContentsQueryKey(topicId),
    queryFn: async () => (await topicLinksApi.contents(topicId)).data,
  });
  const titles = new Map(topics.map((topic) => [topic.id, topic.title]));
  const linkedIds = new Set(topics.find((topic) => topic.id === topicId)?.knowledge_ids);
  // What this topic lies under cannot be filed below it as well.
  const above = new Set<number>();
  for (let id: number | null = topicId; id !== null && !above.has(id); ) {
    above.add(id);
    const current: number = id;
    id = topics.find((topic) => topic.id === current)?.parent_id ?? null;
  }
  const linked = [
    ...topics.filter((topic) => topic.parent_id === topicId && topic.status !== 'ignored').map((topic) => topicItem(topic)),
    ...knowledge.filter((entry) => entry.id !== null && linkedIds.has(entry.id)).map((entry) => entryItem(entry)),
  ];
  const options = [
    ...knowledge
      .filter((entry) => entry.id !== null && !linkedIds.has(entry.id))
      .map((entry) => entryItem(entry, alsoIn(entry.topic_ids.flatMap((id) => titles.get(id) ?? [])))),
    ...topics
      .filter((topic) => !above.has(topic.id) && topic.parent_id !== topicId && topic.status !== 'ignored')
      .map((topic) => topicItem(topic, topic.parent_id === null ? undefined : `moves here from ${titles.get(topic.parent_id)}`)),
  ];
  const suggested = contents?.suggested_knowledge ?? [];
  return (
    <LinkChips
      title="Belongs to this topic"
      empty="Link the concepts and people this is about."
      addLabel="Link something"
      linked={linked}
      options={options}
      disabled={change.isPending}
      error={change.isError ? changeError(change.error) : null}
      onOpen={(key) => (parts(key).isTopic ? onOpenTopic : onOpenEntry)(parts(key).id)}
      onPick={(key) => {
        const { isTopic, id } = parts(key);
        change.mutate(isTopic ? { do: 'file', topicId: id, parentId: topicId } : { do: 'link', topicId, entryId: id });
      }}
      onRemove={(key) => {
        const { isTopic, id } = parts(key);
        change.mutate(isTopic ? { do: 'file', topicId: id, parentId: null } : { do: 'unlink', topicId, entryId: id });
      }}
      onCreate={(name) => change.mutate({ do: 'create', name, topicId })}
    >
      {suggested.length > 0 && (
        <div className="flex flex-wrap items-center gap-2 text-sm text-gray-500 dark:text-gray-400">
          <span>Often in its mail:</span>
          {suggested.map((entry) => (
            <button
              key={entry.id}
              type="button"
              aria-label={`Link ${entry.title}`}
              disabled={change.isPending}
              className="inline-flex items-center gap-1 rounded-lg border border-dashed border-gray-300 px-2 py-1 hover:border-primary hover:text-primary dark:border-gray-700"
              onClick={() => change.mutate({ do: 'link', topicId, entryId: entry.id })}
            >
              <Plus size={12} aria-hidden /> {entry.title} <span className="text-xs">{kindLabel(entry.type)}</span>
            </button>
          ))}
        </div>
      )}
    </LinkChips>
  );
};

/** The topics a knowledge entry came up in, finished ones too. */
export const EntryTopics: React.FC<Omit<OpenProps, 'onOpenEntry'> & { entry: OverviewKnowledge & { id: number } }> = ({ overview, entry, onOpenTopic }) => {
  const change = useLinkChange();
  const isLinked = (topic: OverviewTopic) => entry.topic_ids.includes(topic.id);
  return (
    <LinkChips
      title="Came up in"
      empty="No topic yet. It stays here either way."
      addLabel="Link a topic"
      linked={overview.topics.filter(isLinked).map((topic) => topicItem(topic))}
      options={overview.topics.filter((topic) => !isLinked(topic) && topic.status !== 'ignored').map((topic) => topicItem(topic))}
      disabled={change.isPending}
      error={change.isError ? changeError(change.error) : null}
      onOpen={(key) => onOpenTopic(parts(key).id)}
      onPick={(key) => change.mutate({ do: 'link', topicId: parts(key).id, entryId: entry.id })}
      onRemove={(key) => change.mutate({ do: 'unlink', topicId: parts(key).id, entryId: entry.id })}
    />
  );
};
