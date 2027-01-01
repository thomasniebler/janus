import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import type { AxiosResponse } from 'axios';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { topicNotesApi } from '../../../lib/topicNotesApi';
import { TopicNotes } from './TopicNotes';
import { tripNotes } from './topicFixtures';

vi.mock('../../../lib/topicNotesApi', async (original) => ({
  ...(await original<typeof import('../../../lib/topicNotesApi')>()),
  topicNotesApi: { list: vi.fn(), add: vi.fn(), edit: vi.fn(), delete: vi.fn() },
}));

const answer = <T,>(data: T) => ({ data }) as AxiosResponse<T>;
const show = () =>
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <TopicNotes topicId={7} />
    </QueryClientProvider>
  );

describe('TopicNotes', () => {
  beforeEach(() => {
    vi.resetAllMocks();
    vi.mocked(topicNotesApi.list).mockResolvedValue(answer(tripNotes));
  });

  it('shows who wrote a note, and adds, changes and deletes one', async () => {
    vi.mocked(topicNotesApi.add).mockResolvedValue(answer(tripNotes[0]));
    vi.mocked(topicNotesApi.edit).mockResolvedValue(answer(tripNotes[0]));
    const user = userEvent.setup();
    show();
    expect(await screen.findByText(/^Janus,/)).toBeInTheDocument();
    expect(screen.getByText(/^You,/)).toBeInTheDocument();

    await user.type(screen.getByLabelText('New note'), ' Pack the skis ');
    await user.click(screen.getByRole('button', { name: 'Add' }));
    expect(topicNotesApi.add).toHaveBeenCalledWith(7, 'Pack the skis');
    await waitFor(() => expect(screen.getByLabelText('New note')).toHaveValue(''));

    await user.click(screen.getByRole('button', { name: `Change note: ${tripNotes[0].text}` }));
    const text = screen.getByLabelText('Change note');
    await user.clear(text);
    expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled();
    await user.type(text, 'By train');
    await user.click(screen.getByRole('button', { name: 'Save' }));
    expect(topicNotesApi.edit).toHaveBeenCalledWith(7, tripNotes[0].id, 'By train');
    await waitFor(() => expect(screen.queryByLabelText('Change note')).not.toBeInTheDocument());

    await user.click(screen.getByRole('button', { name: `Delete note: ${tripNotes[1].text}` }));
    expect(topicNotesApi.delete).toHaveBeenCalledWith(7, tripNotes[1].id);
  });

  it('says when the notes could not be loaded, and keeps the text that could not be saved', async () => {
    vi.mocked(topicNotesApi.list).mockRejectedValue(new Error('down'));
    vi.mocked(topicNotesApi.add).mockRejectedValue(new Error('down'));
    const user = userEvent.setup();
    show();
    expect(await screen.findByRole('alert')).toHaveTextContent('could not be loaded');
    await user.type(screen.getByLabelText('New note'), 'Pack the skis{Enter}');
    expect(await screen.findByText(/could not be saved/)).toBeInTheDocument();
    expect(screen.getByLabelText('New note')).toHaveValue('Pack the skis');
  });
});
