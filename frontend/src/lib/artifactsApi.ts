import { z } from 'zod';

import api from './httpClient';
import type { components } from '../generated/api';
import { parseResponse, type Parsed } from './apiValidation';
import { artifactSummarySchema, type ArtifactSummary } from './topicLinksApi';

type ApiSchemas = components['schemas'];

/** One version of an artifact: what changed, and the chat or automation it was made in. */
export type ArtifactVersion = Required<ApiSchemas['ArtifactVersion']>;
export type ArtifactDetail = ArtifactSummary & { versions: ArtifactVersion[] };
export type ArtifactContent = Required<ApiSchemas['ArtifactContent']>;

const detailSchema = artifactSummarySchema.extend({
  versions: z.array(
    z.looseObject({
      number: z.number().int(),
      note: z.string().nullable(),
      created_at: z.string(),
      source: z.looseObject({ kind: z.enum(['chat', 'automation']), id: z.number().int(), title: z.string() }).nullable(),
    })
  ),
});

const contentSchema = z.looseObject({
  number: z.number().int(),
  text: z.string().nullable(),
  block: z.record(z.string(), z.unknown()).nullable(),
  image_url: z.string().nullable(),
});

/** What Janus made and the user keeps. */
export const artifactsApi = {
  list: (text = ''): Parsed<ArtifactSummary[]> =>
    parseResponse(z.array(artifactSummarySchema))(api.get('/api/artifacts/', { params: { text } })),
  get: (id: number): Parsed<ArtifactDetail> => parseResponse(detailSchema)(api.get(`/api/artifacts/${id}`)),
  version: (id: number, number: number): Parsed<ArtifactContent> =>
    parseResponse(contentSchema)(api.get(`/api/artifacts/${id}/versions/${number}`)),
  rename: (id: number, title: string): Parsed<ArtifactDetail> => parseResponse(detailSchema)(api.patch(`/api/artifacts/${id}`, { title })),
  remove: (id: number) => api.delete(`/api/artifacts/${id}`),
};
