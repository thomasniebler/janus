import type { QueryClient } from '@tanstack/react-query';
import type { Meta, StoryObj } from '@storybook/react';
import { a2aPeersApi } from '../../a2aPeersApi';
import { neverResolving, withApiOverride, withQueryData } from '../../test/storybookQueryClient';
import type { A2APeerQuestion } from '../../types';
import { A2APeerQuestions } from './A2APeerQuestions';

const base: A2APeerQuestion = {
  id: 1,
  peer_id: 2,
  peer_name: 'Anna (colleague)',
  question: 'Who leads the VPN migration, and when is the cut-over?',
  auto_tier: 'pointer',
  status: 'awaiting_approval',
  has_context: true,
  pointer: 'Found with: search_emails, list_events',
  draft: 'Where: mail threads from October with the IT team\n\nTom leads it. The cut-over is planned for 14 December, 18:00.',
  answer: null,
  sent: 'Has context: yes.\nFound with: search_emails, list_events',
  expires_at: '2026-12-08T10:00:00Z',
  decided_at: null,
  created_at: '2026-12-01T10:00:00Z',
};

const questions: A2APeerQuestion[] = [
  base,
  { ...base, id: 2, question: 'Is the grant report finished?', auto_tier: 'existence', pointer: null, draft: 'Found with: search_files\n\nWhere: shared drive, "Reports"\n\nA draft exists; the budget section is missing.', sent: 'Has context: yes.' },
  { ...base, id: 3, status: 'answered', question: 'Any meetings with the board next week?', draft: null, answer: 'Tuesday 10:00.', sent: 'Tuesday 10:00.', decided_at: '2026-11-30T09:00:00Z' },
  { ...base, id: 4, status: 'declined', question: 'What is Tom’s salary?', has_context: null, pointer: null, draft: null, sent: 'The owner declined to share an answer.', decided_at: '2026-11-29T09:00:00Z' },
  { ...base, id: 5, status: 'expired', question: 'Who reviewed the paper draft?', draft: null, sent: "The question expired without the owner's approval.\nHas context: yes.\nFound with: search_emails, list_events" },
];

const seed = (data: A2APeerQuestion[]) => (queryClient: QueryClient) => {
  queryClient.setQueryData(['a2a-peer-questions'], data);
};

const meta = {
  title: 'Features/A2APeerQuestions',
  component: A2APeerQuestions,
} satisfies Meta<typeof A2APeerQuestions>;

export default meta;

type Story = StoryObj<typeof meta>;

/** Two drafts waiting (one from a peer limited to existence), plus answered, declined and expired history. */
export const Waiting: Story = { decorators: [withQueryData(seed(questions))] };

/** Nothing waits; the history stays available. */
export const NothingWaiting: Story = { decorators: [withQueryData(seed(questions.slice(2)))] };

export const Empty: Story = { decorators: [withQueryData(seed([]))] };

export const Loading: Story = {
  decorators: [withQueryData(), withApiOverride(a2aPeersApi, 'questions', () => neverResolving())],
};

export const Unavailable: Story = {
  decorators: [withQueryData(), withApiOverride(a2aPeersApi, 'questions', () => Promise.reject(new Error('unavailable')))],
};
