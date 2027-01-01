import type { BackfillPreview, TopicContents } from '../../../lib/topicLinksApi';
import type { OverviewKnowledge, OverviewTopic, TopicsOverview } from '../../../lib/topicsOverview';
import { floorPlan, quoteComparison } from '../artifacts/artifactFixtures';
import type { TopicNote } from '../../../lib/topicNotesApi';
import type { TopicDetail } from '../../../types';

export const kitchenTopic: TopicDetail = {
  id: 1,
  title: 'Kitchen renovation',
  summary: 'New kitchen by March. Three quotes are in, the worktop is still open.',
  marker_keywords: ['kitchen', 'fitter'],
  status: 'active',
  pinned: false,
  user_confirmed: true,
  origin: 'auto',
  confidence: 'high',
  first_seen_at: '2026-12-01T08:00:00Z',
  last_seen_at: '2026-12-30T07:38:00Z',
  snoozed_until: null,
  last_briefed_at: null,
  last_digested_at: null,
  created_at: '2026-12-01T08:00:00Z',
  updated_at: '2026-12-30T07:38:00Z',
  evidence_count: 1,
  evidence: [
    {
      id: 1,
      source_type: 'email',
      excerpt: 'Quote no. 2 with delivery times.',
      evidence_role: 'trigger',
      created_at: '2026-12-30T07:38:00Z',
    },
  ],
};

export const tripNotes: TopicNote[] = [
  { id: 81, text: 'To Ruhpolding by car, not by bus.', by_user: false, updated_at: '2027-01-01T03:17:00Z' },
  { id: 82, text: 'Back on Sunday evening at the latest.', by_user: true, updated_at: '2026-12-30T18:00:00Z' },
];

export const emptyContents: TopicContents = { subtopics: [], threads: [], tasks: [], automations: [], artifacts: [], mentions: [], mention_count: 0, suggested_knowledge: [] };

const thread = { step: null, step_count: null, preview: null, updated_at: '2026-12-30T08:00:00Z' };

export const kitchenContents: TopicContents = {
  subtopics: [],
  threads: [
    { ...thread, id: 11, title: 'Compare the three quotes', state: 'running', step: 2, step_count: 4 },
    { ...thread, id: 12, title: 'Find a date for the fitter', state: 'approval' },
    { ...thread, id: 13, title: 'Which oven fits?', state: 'open', preview: 'The 60 cm model fits.' },
    { ...thread, id: 14, title: 'Ask for quotes', state: 'done' },
  ],
  tasks: [
    { id: 21, title: 'Choose the worktop', done: false, due_at: '2027-01-02T00:00:00Z' },
    { id: 22, title: 'Measure the window wall', done: true, due_at: null },
  ],
  automations: [
    { id: 31, name: 'Watch for mail from the fitter', enabled: true, kind: 'event', last_run_at: '2026-12-30T07:40:00Z', next_run_at: null },
    { id: 32, name: 'Weekly budget check', enabled: false, kind: 'schedule', last_run_at: null, next_run_at: null },
  ],
  artifacts: [quoteComparison, floorPlan],
  mentions: [
    { kind: 'event', id: 41, title: 'Fitter visits the flat', at: '2027-01-07T10:00:00Z', all_day: false },
    { kind: 'email', id: 42, title: 'Quote no. 2 with delivery times', at: '2026-12-30T07:38:00Z', all_day: false },
  ],
  mention_count: 14,
  suggested_knowledge: [{ id: 92, title: 'Clara Peters', type: 'person' }],
};

/** A group with marker keywords, and what it gathered. */
export const aiGroup: TopicDetail = {
  ...kitchenTopic,
  id: 5,
  title: 'AI',
  summary: null,
  marker_keywords: ['AI', 'LLM'],
  origin: 'manual',
  confidence: null,
  is_group: true,
};

export const aiContents: TopicContents = {
  ...emptyContents,
  subtopics: [
    { id: 51, title: 'Local models at home', status: 'active' },
    { id: 52, title: 'Agent conference in May', status: 'candidate' },
  ],
  mentions: [{ kind: 'email', id: 61, title: 'The AI weekly', at: '2026-12-30T07:38:00Z', all_day: false }],
  mention_count: 1,
};

export const ticketBackfill: BackfillPreview = {
  mail_count: 42,
  topics: [
    { id: 71, title: 'CCS-1234 login fails', status: 'active', mail_count: 6, matching_mail_count: 6 },
    { id: 72, title: 'Slow search page', status: 'candidate', mail_count: 3, matching_mail_count: 2 },
  ],
};

const row: Omit<OverviewTopic, 'id' | 'title'> = {
  status: 'active',
  pinned: false,
  is_group: false,
  parent_id: null,
  knowledge_ids: [],
  last_seen_at: '2026-12-30T07:38:00Z',
  page_id: null,
  written: false,
  pending_proposals: 0,
};
export const overviewTopic = (fields: Partial<OverviewTopic> & Pick<OverviewTopic, 'id' | 'title'>): OverviewTopic => ({ ...row, ...fields });
export const overviewEntry = (fields: Partial<OverviewKnowledge> & Pick<OverviewKnowledge, 'id' | 'title'>): OverviewKnowledge => ({
  type: 'concept',
  topic_ids: [],
  can_delete: false,
  group_id: null,
  put_away: false,
  updated_at: '2026-12-30T07:38:00Z',
  page_id: null,
  written: true,
  pending_proposals: 0,
  ...fields,
});

/** Running, watched and finished topics, and the knowledge they share. */
export const homeOverview: TopicsOverview = {
  topics: [
    overviewTopic({ id: 1, title: 'Kitchen renovation', pinned: true, knowledge_ids: [90, 91], page_id: 201, written: true }),
    overviewTopic({ id: 5, title: 'AI', is_group: true }),
    overviewTopic({ id: 51, title: 'Local models at home', parent_id: 5 }),
    overviewTopic({ id: 52, title: 'Agent conference in May', parent_id: 5, status: 'candidate' }),
    overviewTopic({ id: 6, title: 'Tax return 2026', pending_proposals: 1, page_id: 206, written: true }),
    overviewTopic({ id: 7, title: 'Trip to Lisbon', status: 'resolved', knowledge_ids: [93] }),
  ],
  knowledge: [
    overviewEntry({ id: 90, title: 'Heat pump X2', type: 'product', topic_ids: [1], page_id: 290 }),
    overviewEntry({ id: 91, title: 'Energy saving', topic_ids: [1], page_id: 291, written: false, can_delete: true }),
    overviewEntry({ id: 92, title: 'Clara Peters', type: 'person', page_id: 292 }),
    overviewEntry({ id: 93, title: 'Travel insurance', topic_ids: [7], page_id: 293 }),
    overviewEntry({ id: null, title: 'Old notes', type: 'page', page_id: 294 }),
  ],
  groups: [],
  group_suggestions: [],
};

/** The same, with what Janus would do about the list. */
export const suggestedOverview: TopicsOverview = {
  ...homeOverview,
  knowledge: [...homeOverview.knowledge, overviewEntry({ id: 94, title: 'Newsletter team', type: 'organization', page_id: 295 })],
  group_suggestions: [
    { id: 1, kind: 'group', name: 'Home and building', entry_ids: [90, 91] },
    { id: 2, kind: 'group', name: 'Insurance and money', entry_ids: [93] },
    { id: 3, kind: 'put_away', name: null, entry_ids: [94] },
  ],
};

/** The same, sorted. */
export const groupedOverview: TopicsOverview = {
  ...homeOverview,
  groups: [
    { id: 1, name: 'Home and building' },
    { id: 2, name: 'Insurance and money' },
  ],
  knowledge: [
    ...homeOverview.knowledge.map((entry) => ({ ...entry, group_id: entry.id === 93 ? 2 : entry.id === 90 || entry.id === 91 ? 1 : null })),
    overviewEntry({ id: 94, title: 'Newsletter team', type: 'organization', put_away: true }),
  ],
};
