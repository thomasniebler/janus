import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { queryKeysForDomains } from '../../../lib/domainChanges';
import { runTranscriptApi, type RunTranscript as Transcript } from '../../../lib/runTranscript';
import type { RuntimeTaskDetail } from '../../../lib/runtimeTasks';
import { RunTranscript } from './RunTranscript';
import { completedTaskDetail, queuedTaskDetail, retriedTranscript, runningTaskDetail, runningTranscript } from './taskFixtures';

const answer = (transcript: Transcript) => ({ data: transcript }) as Awaited<ReturnType<typeof runTranscriptApi.get>>;

const renderTranscript = (task: RuntimeTaskDetail, transcript: Transcript) => {
  const load = vi.spyOn(runTranscriptApi, 'get').mockResolvedValue(answer(transcript));
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const view = (shown: RuntimeTaskDetail) => (
    <QueryClientProvider client={queryClient}>
      <RunTranscript task={shown} />
    </QueryClientProvider>
  );
  const { rerender } = render(view(task));
  return { load, queryClient, show: (shown: RuntimeTaskDetail) => rerender(view(shown)) };
};

describe('RunTranscript', () => {
  afterEach(() => vi.restoreAllMocks());

  it('shows notes and calls in order, and the next lines as the backend announces them', async () => {
    const { load, queryClient } = renderTranscript(runningTaskDetail, { entries: runningTranscript.entries.slice(0, 2) });
    expect(await screen.findByText(/I first look for a reply/)).toBeInTheDocument();
    expect(screen.getByText('Live')).toBeInTheDocument();
    expect(screen.getByText(/Janus is thinking/)).toBeInTheDocument();

    load.mockResolvedValue(answer(runningTranscript));
    for (const queryKey of queryKeysForDomains(['run_transcripts'])) await queryClient.invalidateQueries({ queryKey });
    expect(await screen.findByRole('button', { name: 'read_email, running' })).toBeInTheDocument();
    expect(screen.queryByText(/Janus is thinking/)).not.toBeInTheDocument();
    expect(screen.getAllByTestId('transcript-entry').map((entry) => entry.textContent)).toEqual([
      expect.stringContaining('I first look'),
      expect.stringContaining('search_emails'),
      expect.stringContaining('There is one reply'),
      expect.stringContaining('read_email'),
    ]);

    await userEvent.click(screen.getByRole('button', { name: /^search_emails, done/ }));
    expect(screen.getByText(/Re: Offsite in May/)).toBeInTheDocument();
  });

  it('marks a call without an answer as cut off once the run is over', async () => {
    const { show } = renderTranscript(runningTaskDetail, runningTranscript);
    await screen.findByRole('button', { name: 'read_email, running' });
    show({ ...runningTaskDetail, status: 'exhausted' });
    await userEvent.click(screen.getByRole('button', { name: 'read_email, failed' }));
    expect(screen.getByText('The run ended before this call answered.')).toBeInTheDocument();
    expect(screen.queryByText('Live')).not.toBeInTheDocument();
  });

  it('folds an attempt that a later one replaced', async () => {
    renderTranscript(completedTaskDetail, retriedTranscript);
    expect(await screen.findByText(/I was not allowed to answer it/)).toBeVisible();
    const earlier = screen.getByText('Attempt 1, which did not finish').closest('details') as HTMLElement;
    expect(earlier).not.toHaveAttribute('open');
    expect(within(earlier).getByText('I read the new mail.')).toBeInTheDocument();
    expect(within(earlier).getByRole('button', { name: 'read_email, failed', hidden: true })).toBeInTheDocument();
  });

  it('says that a run has started, and shows nothing for a run without a transcript', async () => {
    const { load, show } = renderTranscript(queuedTaskDetail, { entries: [] });
    await waitFor(() => expect(load).toHaveBeenCalled());
    expect(screen.queryByTestId('run-transcript')).not.toBeInTheDocument();
    show(runningTaskDetail);
    expect(await screen.findByText(/Janus is thinking/)).toBeInTheDocument();
    show({ ...runningTaskDetail, status: 'completed' });
    expect(screen.queryByTestId('run-transcript')).not.toBeInTheDocument();
  });

  it('says when the transcript could not be loaded', async () => {
    const { load, queryClient } = renderTranscript(completedTaskDetail, retriedTranscript);
    await screen.findByTestId('run-transcript');
    load.mockRejectedValue(new Error('offline'));
    await queryClient.invalidateQueries();
    expect(screen.getByTestId('run-transcript')).toBeInTheDocument();
    await queryClient.resetQueries();
    expect(await screen.findByRole('alert')).toHaveTextContent('Could not load the transcript.');
  });
});
