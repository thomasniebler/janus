import { z } from 'zod';

import api from './httpClient';
import type { components } from '../generated/api';
import type { TopicStatus } from '../types';
import { parseResponse, type Parsed } from './apiValidation';

type ApiSchemas = components['schemas'];

/** A topic in the list, with the knowledge linked to it. */
export type OverviewTopic = Required<ApiSchemas['OverviewTopic']>;
/** A concept, a person, a place or another lasting entry, with the topics it belongs to. */
export type OverviewKnowledge = Required<ApiSchemas['OverviewKnowledge']>;
export type KnowledgeRef = Required<ApiSchemas['KnowledgeRef']>;
export type KnowledgeGroup = Required<ApiSchemas['KnowledgeGroupRef']>;
/** Entries Janus would put into one group, or put away. */
export type GroupSuggestion = Required<ApiSchemas['GroupSuggestion']>;
/** The answer to a suggestion, with the name and the entries as the user left them. */
export type GroupDecision = ApiSchemas['GroupDecision'];
export type TopicsOverview = {
  topics: OverviewTopic[];
  knowledge: OverviewKnowledge[];
  groups: KnowledgeGroup[];
  group_suggestions: GroupSuggestion[];
};

const pageState = { page_id: z.number().int().nullable(), written: z.boolean(), pending_proposals: z.number().int() };

const overviewSchema = z.looseObject({
  topics: z.array(
    z.looseObject({
      ...pageState,
      id: z.number().int(),
      title: z.string(),
      status: z.enum(['candidate', 'active', 'snoozed', 'resolved', 'ignored']),
      pinned: z.boolean(),
      is_group: z.boolean(),
      parent_id: z.number().int().nullable(),
      knowledge_ids: z.array(z.number().int()),
      last_seen_at: z.string(),
    })
  ),
  knowledge: z.array(
    z.looseObject({
      ...pageState,
      id: z.number().int().nullable(),
      title: z.string(),
      type: z.string(),
      topic_ids: z.array(z.number().int()),
      can_delete: z.boolean(),
      group_id: z.number().int().nullable(),
      put_away: z.boolean(),
      updated_at: z.string(),
    })
  ),
  groups: z.array(z.looseObject({ id: z.number().int(), name: z.string() })),
  group_suggestions: z.array(
    z.looseObject({
      id: z.number().int(),
      kind: z.enum(['group', 'put_away']),
      name: z.string().nullable(),
      entry_ids: z.array(z.number().int()),
    })
  ),
});

export const knowledgeRefSchema = z.looseObject({ id: z.number().int(), title: z.string(), type: z.string() });

export const topicsOverviewApi = {
  /** Every topic and every knowledge entry, and which belong together. */
  get: (): Parsed<TopicsOverview> => parseResponse(overviewSchema)(api.get('/api/topics/overview')),
  link: (topicId: number, entryId: number) => api.put<void>(`/api/topics/${topicId}/knowledge/${entryId}`),
  unlink: (topicId: number, entryId: number) => api.delete<void>(`/api/topics/${topicId}/knowledge/${entryId}`),
  /** Files a topic under another one, or on its own (`null`). */
  file: (topicId: number, parentId: number | null) => api.patch<void>(`/api/topics/${topicId}`, { parent_id: parentId }),
  /** A new concept, or the entry that already has this name. */
  createConcept: (name: string, topicId?: number): Parsed<KnowledgeRef> =>
    parseResponse(knowledgeRefSchema)(api.post('/api/topics/knowledge', { name, topic_id: topicId ?? null })),
  /** Only an entry no source mentions can be deleted. */
  deleteEntry: (entryId: number) => api.delete<void>(`/api/topics/knowledge/${entryId}`),
  /** Accepts and dismisses suggested groups, all or none. */
  decideGroups: (decisions: GroupDecision[]) => api.post<void>('/api/topics/knowledge/groups/decisions', { decisions }),
  /** Lets Janus think again about the entries without a group. */
  sortAgain: (): Parsed<ApiSchemas['SortingAgain']> =>
    parseResponse(z.looseObject({ entries: z.number().int(), enabled: z.boolean() }))(api.post('/api/topics/knowledge/groups/again')),
  renameGroup: (groupId: number, name: string) => api.patch<void>(`/api/topics/knowledge/groups/${groupId}`, { name }),
  dissolveGroup: (groupId: number) => api.delete<void>(`/api/topics/knowledge/groups/${groupId}`),
  /** Puts an entry into the group with this name (a new one if needed), into none (`null`), or away. */
  place: (entryId: number, place: { group: string | null; put_away: boolean }) =>
    api.put<void>(`/api/topics/knowledge/${entryId}/place`, place),
};

/** What a knowledge entry is, in the user's words; `page` is a page whose subject is gone. */
export const kindLabel = (type: string): string => type.charAt(0).toUpperCase() + type.slice(1).replace(/_/g, ' ');

/** A topic with the topics filed under it that share its list. */
export type TopicNode = { topic: OverviewTopic; subtopics: TopicNode[] };

/**
 * The topics with one status as trees, in the order given. A topic whose parent is not in the same list stands
 * on its own, so every topic is in exactly one list.
 */
export const topicTrees = (topics: OverviewTopic[], status: TopicStatus): TopicNode[] => {
  const nodes = new Map(
    topics.filter((topic) => topic.status === status).map((topic) => [topic.id, { topic, subtopics: [] as TopicNode[] }])
  );
  const roots: TopicNode[] = [];
  for (const node of nodes.values()) {
    const parent = node.topic.parent_id === null ? undefined : nodes.get(node.topic.parent_id);
    (parent?.subtopics ?? roots).push(node);
  }
  return roots;
};

const contains = (text: string, query: string) => text.toLowerCase().includes(query);

/** What a search finds: by name first, then the pages in whose text the words are. */
export const searchOverview = (
  { topics, knowledge }: Pick<TopicsOverview, 'topics' | 'knowledge'>,
  query: string,
  textPageIds: number[]
): Pick<TopicsOverview, 'topics' | 'knowledge'> => {
  const wanted = query.trim().toLowerCase();
  const inText = new Set(textPageIds);
  const pick = <T extends { title: string; page_id: number | null }>(rows: T[]): T[] => {
    const byName = rows.filter((row) => contains(row.title, wanted));
    return [...byName, ...rows.filter((row) => !byName.includes(row) && row.page_id !== null && inText.has(row.page_id))];
  };
  return { topics: pick(topics), knowledge: pick(knowledge) };
};
