import type { WikiPageDetail, WikiPageSummary } from '../../types';

const summary = (id: number, title: string, parent_id: number | null, extra: Partial<WikiPageSummary> = {}): WikiPageSummary => ({
  id,
  slug: title.toLowerCase().replace(/\s+/g, '-'),
  title,
  subject_type: 'entity',
  parent_id,
  user_edited: false,
  synthesized_at: '2026-11-30T06:00:00Z',
  updated_at: '2026-11-30T06:00:00Z',
  pending_proposals: 0,
  ...extra,
});

/** "ETO Explorer" grouping its parts, next to an unrelated top-level page. */
export const treePages: WikiPageSummary[] = [
  summary(1, 'ETO Explorer', null, { subject_type: 'topic' }),
  summary(2, 'ETO API', 1, { subject_type: 'topic' }),
  summary(3, 'ETO API auth', 2, { pending_proposals: 1 }),
  summary(4, 'ETO UI', 1, { synthesized_at: null }),
  summary(5, 'Acme renewal', null, { subject_type: 'topic' }),
];

/** The "ETO API" page with everything around it. */
export const treeDetail: WikiPageDetail = {
  ...treePages[1],
  body: 'The ETO API serves the [[ETO UI]] [1].',
  citations: [{ n: 1, chunk_id: 1, source_id: 1, source_type: 'email', title: 'API launch', date: '2026-11-20T08:00:00' }],
  proposals: [],
  revisions: [],
  ancestors: [{ id: 1, slug: 'eto-explorer', title: 'ETO Explorer', subject_type: 'topic' }],
  children: [{ id: 3, slug: 'eto-api-auth', title: 'ETO API auth', subject_type: 'entity' }],
  backlinks: [{ id: 4, slug: 'eto-ui', title: 'ETO UI', subject_type: 'entity' }],
};
