import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import type { AxiosResponse } from 'axios';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { topicLinksApi } from '../../../lib/topicLinksApi';
import type { TopicDetail } from '../../../types';
import { GroupBackfill } from './GroupBackfill';
import { aiGroup, kitchenTopic, ticketBackfill } from './topicFixtures';

const answer = <T,>(data: T) => ({ data }) as AxiosResponse<T>;
const look = () => userEvent.click(screen.getByRole('button', { name: /look/i }));

beforeEach(() => {
  vi.restoreAllMocks();
  vi.spyOn(topicLinksApi, 'previewBackfill').mockResolvedValue(answer(ticketBackfill));
  vi.spyOn(topicLinksApi, 'backfill').mockResolvedValue(answer({ mail_count: 42, topic_count: 1 }));
});

const show = (topic: TopicDetail = aiGroup) =>
  render(
    <QueryClientProvider client={new QueryClient()}>
      <GroupBackfill topic={topic} />
    </QueryClientProvider>
  );

describe('GroupBackfill', () => {
  it.each<TopicDetail>([kitchenTopic, { ...aiGroup, marker_keywords: [] }, { ...aiGroup, status: 'resolved' }])(
    'is only there for an open group with keywords',
    (topic) => {
      show(topic);
      expect(screen.queryByRole('button')).not.toBeInTheDocument();
    }
  );

  it('shows what fits first, and sorts in only what stays ticked', async () => {
    show();
    await look();
    expect(await screen.findByText(/42 older mails would go/)).toBeInTheDocument();
    expect(screen.getByText('2 of 3 mails fit')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Add 42 mails and file 2 topics' })).toBeEnabled();
    expect(topicLinksApi.backfill).not.toHaveBeenCalled();

    await userEvent.click(screen.getByRole('checkbox', { name: /slow search page/i }));
    await userEvent.click(screen.getByRole('button', { name: 'Add 42 mails and file 1 topic' }));
    expect(topicLinksApi.backfill).toHaveBeenCalledWith(5, [71]);
    expect(await screen.findByRole('status')).toHaveTextContent('42 mails added, 1 topic filed');
  });

  it('can be left without a change', async () => {
    show();
    await look();
    await userEvent.click(await screen.findByRole('button', { name: 'Not now' }));
    expect(screen.queryByRole('checkbox')).not.toBeInTheDocument();
    expect(topicLinksApi.backfill).not.toHaveBeenCalled();
  });

  it('says when nothing fits, and offers nothing to save when all is unticked', async () => {
    show();
    vi.mocked(topicLinksApi.previewBackfill).mockResolvedValueOnce(answer({ mail_count: 0, topics: [] }));
    await look();
    expect(await screen.findByText('Nothing else fits this group.')).toBeInTheDocument();
    vi.mocked(topicLinksApi.previewBackfill).mockResolvedValueOnce(answer({ mail_count: 0, topics: [ticketBackfill.topics[0]] }));
    await look();
    await userEvent.click(await screen.findByRole('checkbox'));
    expect(screen.getByRole('button', { name: 'Nothing picked' })).toBeDisabled();
  });

  it('says so when looking or saving fails', async () => {
    show();
    vi.mocked(topicLinksApi.previewBackfill).mockRejectedValueOnce(new Error('down'));
    await look();
    expect(await screen.findByRole('alert')).toHaveTextContent('could not look');
    vi.mocked(topicLinksApi.backfill).mockRejectedValueOnce(new Error('down'));
    await look();
    await userEvent.click(await screen.findByRole('button', { name: /^Add 42/ }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Nothing was changed');
  });
});
