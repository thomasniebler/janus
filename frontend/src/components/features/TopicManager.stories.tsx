import type { QueryClient } from '@tanstack/react-query';
import type { Meta, StoryObj } from '@storybook/react';
import { MemoryRouter } from 'react-router-dom';
import { neverResolving, withApiOverride, withQueryData } from '../../test/storybookQueryClient';
import { TopicManager } from './TopicManager';
import type { TopicsOverview } from '../../lib/topicsOverview';
import { topicsOverviewApi } from '../../lib/topicsOverview';
import type { TopicDetail, TopicSummary } from '../../types';
import { emptyContents, homeOverview, overviewTopic } from './topics/topicFixtures';
import { topicContentsQueryKey } from './topics/topicLinks';
import { topicsOverviewQueryKey } from './topics/useTopicsOverview';

const hiringPipeline: TopicSummary = {
  id: 1,
  title: 'Hiring pipeline',
  summary: 'Panel feedback is in for the senior engineer role; offer decision pending.',
  marker_keywords: ['hiring', 'candidate', 'offer'],
  status: 'active',
  pinned: true,
  user_confirmed: true,
  origin: 'auto',
  confidence: 'high',
  first_seen_at: '2026-09-01T08:00:00Z',
  last_seen_at: '2026-09-25T09:00:00Z',
  snoozed_until: null,
  last_briefed_at: '2026-09-25T07:00:00Z',
  last_digested_at: null,
  created_at: '2026-09-01T08:00:00Z',
  updated_at: '2026-09-25T09:00:00Z',
  evidence_count: 6,
};

const homeBlog: TopicSummary = {
  id: 2,
  title: 'Home blog',
  summary: 'Personal blog redesign, hosting, and writing schedule.',
  marker_keywords: ['blog', 'hosting'],
  status: 'active',
  pinned: false,
  user_confirmed: true,
  origin: 'manual',
  confidence: null,
  first_seen_at: '2026-08-01T08:00:00Z',
  last_seen_at: '2026-09-20T08:00:00Z',
  snoozed_until: null,
  last_briefed_at: null,
  last_digested_at: null,
  created_at: '2026-08-01T08:00:00Z',
  updated_at: '2026-09-20T08:00:00Z',
  evidence_count: 2,
};

const hiringDetail: TopicDetail = {
  ...hiringPipeline,
  evidence: [
    {
      id: 1,
      source_type: 'email',
      excerpt: 'Panel feedback for the senior engineer role is ready for review.',
      evidence_role: 'trigger',
      created_at: '2026-09-25T08:00:00Z',
    },
    {
      id: 2,
      source_type: 'email',
      excerpt: 'Following up on the offer decision timeline.',
      evidence_role: 'supporting',
      created_at: '2026-09-24T08:00:00Z',
    },
  ],
};

const manualDetail: TopicDetail = { ...homeBlog, evidence: [] };

const overview: TopicsOverview = {
  ...homeOverview,
  topics: [overviewTopic({ id: 1, title: 'Hiring pipeline', pinned: true }), overviewTopic({ id: 2, title: 'Home blog', knowledge_ids: [91] }), ...homeOverview.topics.slice(3)],
};

const seed = (shown: TopicsOverview, detail?: TopicDetail) => (queryClient: QueryClient) => {
  queryClient.setQueryData(topicsOverviewQueryKey, shown);
  if (!detail) return;
  queryClient.setQueryData(['topic-detail', detail.id], detail);
  queryClient.setQueryData(topicContentsQueryKey(detail.id), emptyContents);
};

const meta = {
  title: 'Features/TopicManager',
  component: TopicManager,
  decorators: [
    (Story, { parameters }) => (
      <MemoryRouter initialEntries={[(parameters.route as string | undefined) ?? '/memory?tab=topics']}>
        <Story />
      </MemoryRouter>
    ),
  ],
} satisfies Meta<typeof TopicManager>;

export default meta;

type Story = StoryObj<typeof meta>;

export const Running: Story = { decorators: [withQueryData(seed(overview))] };

export const Knowledge: Story = { decorators: [withQueryData(seed(overview))], parameters: { route: '/memory?tab=topics&view=knowledge' } };

export const NothingYet: Story = { decorators: [withQueryData(seed({ topics: [], knowledge: [], groups: [], group_suggestions: [] }))] };

export const SelectedAutoTopic: Story = {
  decorators: [withQueryData(seed(overview, hiringDetail))],
  parameters: { route: '/memory?tab=topics&topic=1' },
};

export const SelectedManualTopicEditable: Story = {
  decorators: [withQueryData(seed(overview, manualDetail))],
  parameters: { route: '/memory?tab=topics&topic=2' },
};

export const Loading: Story = {
  decorators: [withQueryData(), withApiOverride(topicsOverviewApi, 'get', () => neverResolving())],
};
