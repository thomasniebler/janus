import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import type { AxiosResponse } from 'axios';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, useLocation } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { conversationApi, plannerApi, topicApi } from '../../../api';
import { topicLinksApi } from '../../../lib/topicLinksApi';
import { topicNotesApi } from '../../../lib/topicNotesApi';
import { TopicChip } from './TopicChip';
import { TopicPage } from './TopicPage';
import { aiContents, aiGroup, emptyContents, kitchenContents, kitchenTopic } from './topicFixtures';

vi.mock('../../../api', async (importOriginal) => {
  const { mockApiModule } = await import('../../../test/apiMock');
  return mockApiModule(importOriginal);
});

const answer = <T,>(data: T) => ({ data }) as AxiosResponse<T>;

const Where = () => {
  const { pathname, search } = useLocation();
  return <output data-testid="where">{pathname + search}</output>;
};

const show = (ui: React.ReactNode) =>
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter>
        {ui}
        <Where />
      </MemoryRouter>
    </QueryClientProvider>
  );

const page = <TopicPage topic={kitchenTopic} onLeave={vi.fn()} onUpdate={vi.fn()} onDelete={vi.fn()} />;

beforeEach(() => {
  vi.resetAllMocks();
  vi.spyOn(topicNotesApi, 'list').mockResolvedValue(answer([]));
  vi.spyOn(topicLinksApi, 'contents').mockResolvedValue(answer(kitchenContents));
  vi.spyOn(topicLinksApi, 'set').mockResolvedValue(answer(null));
});

describe('TopicPage', () => {
  it('shows what each thread, automation and mention is about to the user', async () => {
    show(page);
    const threads = await screen.findByRole('list', { name: 'Threads' });
    expect(threads).toHaveTextContent('Janus is working, step 2 of 4');
    expect(within(threads).getByRole('link', { name: /find a date for the fitter/i })).toHaveTextContent('Needs you');
    expect(within(threads).getByRole('link', { name: /compare the three/i })).toHaveAttribute('href', '/chat?conversation=11');
    expect(screen.getByRole('list', { name: 'Automations' })).toHaveTextContent('Weekly budget checkSwitched off');
    expect(screen.getByRole('list', { name: 'Mentioned in' })).toHaveTextContent('Event,');
    expect(screen.getByText('The newest 2 are shown.')).toBeInTheDocument();
  });

  it('adds a task under the topic and ticks one off', async () => {
    vi.mocked(plannerApi.createLocalTask).mockResolvedValue({ data: { id: 77 } } as never);
    vi.mocked(plannerApi.updateLocalTask).mockResolvedValue({ data: { id: 21 } } as never);
    const user = userEvent.setup();
    show(page);
    await user.type(await screen.findByLabelText('New task'), ' Order tiles {Enter}');
    await waitFor(() => expect(topicLinksApi.set).toHaveBeenCalledWith({ kind: 'task', item_id: 77, topic_id: 1 }));
    expect(plannerApi.createLocalTask).toHaveBeenCalledWith({ title: 'Order tiles' });
    await user.click(screen.getByRole('checkbox', { name: /choose the worktop/i }));
    await waitFor(() => expect(plannerApi.updateLocalTask).toHaveBeenCalledWith(21, { status: 'Done' }));
  });

  it('starts a thread about the topic and opens it', async () => {
    vi.mocked(conversationApi.startThread).mockResolvedValue(answer({ id: 99 }) as never);
    show(page);
    await userEvent.click(screen.getByRole('button', { name: 'Talk about this' }));
    expect(conversationApi.startThread).toHaveBeenCalledWith(undefined, [], 1);
    await waitFor(() => expect(screen.getByTestId('where')).toHaveTextContent('/chat?conversation=99'));
  });

  it('shows what a group gathered, and saves its keywords or none', async () => {
    vi.mocked(topicLinksApi.contents).mockResolvedValue(answer(aiContents));
    const onUpdate = vi.fn();
    const user = userEvent.setup();
    show(<TopicPage topic={aiGroup} onLeave={vi.fn()} onUpdate={onUpdate} onDelete={vi.fn()} />);
    const subtopics = await screen.findByRole('list', { name: 'Subtopics' });
    expect(within(subtopics).getByRole('link', { name: /local models/i })).toHaveAttribute('href', '/memory?tab=topics&topic=51');
    expect(screen.getByRole('list', { name: 'Mentioned in' })).toHaveTextContent('The AI weekly');
    expect(screen.queryByRole('list', { name: 'Threads' })).not.toBeInTheDocument();

    await user.click(screen.getByText('What Janus knows this topic by'));
    const keywords = screen.getByLabelText('Edit manual topic marker keywords');
    await user.clear(keywords);
    await user.click(screen.getByRole('button', { name: 'Save changes' }));
    expect(onUpdate).toHaveBeenLastCalledWith(5, { title: 'AI', summary: '', marker_keywords: [] });
    await user.type(keywords, 'AI, GPT');
    await user.click(screen.getByRole('button', { name: 'Save changes' }));
    expect(onUpdate).toHaveBeenLastCalledWith(5, { title: 'AI', summary: '', marker_keywords: ['AI', 'GPT'] });
  });

  it('names the topic it is filed under', () => {
    show(<TopicPage topic={{ ...kitchenTopic, parent: { id: 5, title: 'AI' } }} onLeave={vi.fn()} onUpdate={vi.fn()} onDelete={vi.fn()} />);
    expect(screen.getByRole('link', { name: 'AI' })).toHaveAttribute('href', '/memory?tab=topics&topic=5');
  });

  it('says when nothing belongs to it yet, and when it could not be loaded', async () => {
    vi.mocked(topicLinksApi.contents).mockResolvedValueOnce(answer(emptyContents));
    const { unmount } = show(page);
    expect(await screen.findByText('No thread about this yet.')).toBeInTheDocument();
    unmount();
    vi.mocked(topicLinksApi.contents).mockRejectedValueOnce(new Error('down'));
    show(page);
    expect(await screen.findByRole('alert')).toHaveTextContent('could not be loaded');
  });
});

describe('TopicChip', () => {
  it('puts something under a topic, never under one that only gathers others', async () => {
    const group = { ...kitchenTopic, id: 3, title: 'Home', is_group: true };
    vi.mocked(topicApi.list).mockResolvedValue(answer([kitchenTopic, group]));
    const user = userEvent.setup();
    show(<TopicChip topic={null} item={{ kind: 'automation', id: 5 }} />);
    await user.click(screen.getByRole('button', { name: 'Add to a topic' }));
    await screen.findByRole('option', { name: 'Kitchen renovation' });
    expect(screen.queryByRole('option', { name: 'Home' })).not.toBeInTheDocument();
    await user.selectOptions(screen.getByLabelText('Topic'), 'Kitchen renovation');
    await waitFor(() => expect(topicLinksApi.set).toHaveBeenCalledWith({ kind: 'automation', item_id: 5, topic_id: 1 }));
    await waitFor(() => expect(screen.queryByLabelText('Topic')).not.toBeInTheDocument());
  });

  it('says so when the change fails, and stays open', async () => {
    vi.mocked(topicApi.list).mockResolvedValue(answer([kitchenTopic]));
    vi.mocked(topicLinksApi.set).mockRejectedValue(new Error('down'));
    const user = userEvent.setup();
    show(<TopicChip topic={{ id: 1, title: 'Kitchen renovation' }} item={{ kind: 'thread', id: 5 }} />);
    await user.click(screen.getByRole('button', { name: 'Change the topic Kitchen renovation' }));
    await waitFor(() => expect(screen.getByLabelText('Topic')).toBeEnabled());
    await user.selectOptions(screen.getByLabelText('Topic'), 'No topic');
    expect(topicLinksApi.set).toHaveBeenCalledWith({ kind: 'thread', item_id: 5, topic_id: null });
    expect(await screen.findByRole('alert')).toBeInTheDocument();
  });

  it('only links where the topic cannot be changed', () => {
    show(<TopicChip topic={{ id: 1, title: 'Kitchen renovation' }} />);
    expect(screen.getByRole('link', { name: 'Kitchen renovation' })).toHaveAttribute('href', '/memory?tab=topics&topic=1');
    expect(screen.queryByRole('button')).not.toBeInTheDocument();
  });
});
