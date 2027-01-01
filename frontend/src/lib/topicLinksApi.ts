import { z } from 'zod';

import api from './httpClient';
import type { components } from '../generated/api';
import { parseResponse, type Parsed } from './apiValidation';
import { knowledgeRefSchema, type KnowledgeRef } from './topicsOverview';

type ApiSchemas = components['schemas'];

/** The topic a thread, a task, an automation or a run belongs to. */
export type TopicRef = ApiSchemas['TopicRef'];
export type TopicLink = ApiSchemas['TopicLink'];
/** Something Janus made that the user keeps, with its newest version. */
export type ArtifactSummary = Required<ApiSchemas['ArtifactSummary']>;
export type TopicContents = Omit<Required<ApiSchemas['TopicContents']>, 'subtopics' | 'threads' | 'tasks' | 'automations' | 'artifacts' | 'mentions' | 'suggested_knowledge'> & {
  subtopics: Required<ApiSchemas['Subtopic']>[];
  threads: Required<ApiSchemas['TopicThread']>[];
  tasks: Required<ApiSchemas['TopicTask']>[];
  automations: Required<ApiSchemas['TopicAutomation']>[];
  artifacts: ArtifactSummary[];
  mentions: Required<ApiSchemas['TopicMention']>[];
  /** What its sources mention most and that is not linked yet. */
  suggested_knowledge: KnowledgeRef[];
};

/** What older mail and which existing topics would go to a group. */
export type BackfillPreview = Omit<ApiSchemas['BackfillPreview'], 'topics'> & { topics: Required<ApiSchemas['BackfillTopic']>[] };
export type BackfillResult = ApiSchemas['BackfillResult'];

/** The topic something belongs to. */
export const topicRefSchema = z.looseObject({ id: z.number().int(), title: z.string() });

export const artifactSummarySchema = z.looseObject({
  id: z.number().int(),
  kind: z.enum(['text', 'table', 'chart', 'image', 'google_doc', 'google_sheet']),
  title: z.string(),
  version: z.number().int(),
  note: z.string().nullable(),
  image_url: z.string().nullable(),
  external_url: z.string().nullable(),
  topic: topicRefSchema.nullable(),
  updated_at: z.string(),
});

export const topicContentsSchema = z.looseObject({
  subtopics: z.array(
    z.looseObject({
      id: z.number().int(),
      title: z.string(),
      status: z.enum(['candidate', 'active', 'snoozed', 'resolved', 'ignored']),
    })
  ),
  threads: z.array(
    z.looseObject({
      id: z.number().int(),
      title: z.string().nullable(),
      state: z.enum(['empty', 'waiting', 'running', 'approval', 'interrupted', 'open', 'done']),
      step: z.number().int().nullable(),
      step_count: z.number().int().nullable(),
      preview: z.string().nullable(),
      updated_at: z.string(),
    })
  ),
  tasks: z.array(
    z.looseObject({ id: z.number().int(), title: z.string(), done: z.boolean(), due_at: z.string().nullable() })
  ),
  automations: z.array(
    z.looseObject({
      id: z.number().int(),
      name: z.string(),
      enabled: z.boolean(),
      kind: z.string(),
      last_run_at: z.string().nullable(),
      next_run_at: z.string().nullable(),
    })
  ),
  artifacts: z.array(artifactSummarySchema),
  mentions: z.array(
    z.looseObject({
      kind: z.enum(['email', 'event']),
      id: z.number().int(),
      title: z.string(),
      at: z.string(),
      all_day: z.boolean(),
    })
  ),
  mention_count: z.number().int(),
  suggested_knowledge: z.array(knowledgeRefSchema),
});

const backfillPreviewSchema = z.looseObject({
  mail_count: z.number().int(),
  topics: z.array(
    z.looseObject({
      id: z.number().int(),
      title: z.string(),
      status: z.enum(['candidate', 'active', 'snoozed', 'resolved', 'ignored']),
      mail_count: z.number().int(),
      matching_mail_count: z.number().int(),
    })
  ),
});
const backfillResultSchema = z.looseObject({ mail_count: z.number().int(), topic_count: z.number().int() });

export const topicLinksApi = {
  /** What older mail and which existing topics fit a group; changes nothing. */
  previewBackfill: (groupId: number): Parsed<BackfillPreview> => parseResponse(backfillPreviewSchema)(api.get(`/api/topics/${groupId}/backfill`)),
  /** Adds the older mail to a group and files the picked topics under it. */
  backfill: (groupId: number, topicIds: number[]): Parsed<BackfillResult> =>
    parseResponse(backfillResultSchema)(api.post(`/api/topics/${groupId}/backfill`, { topic_ids: topicIds })),
  /** Everything that belongs to a topic. */
  contents: (id: number): Parsed<TopicContents> => parseResponse(topicContentsSchema)(api.get(`/api/topics/${id}/contents`)),
  /** Puts a thread, a task, an automation or an artifact under a topic; `topic_id` null takes it out. */
  set: (link: TopicLink): Parsed<TopicRef | null> => parseResponse(topicRefSchema.nullable())(api.put('/api/topics/links', link)),
};
