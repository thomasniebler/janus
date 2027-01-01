import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import type { AxiosResponse } from 'axios';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, useLocation } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { conversationApi, plannerApi, topicApi, wikiApi } from '../../../api';
import { topicLinksApi } from '../../../lib/topicLinksApi';
import { topicNotesApi } from '../../../lib/topicNotesApi';
import { topicsOverviewApi, type TopicsOverview } from '../../../lib/topicsOverview';
import { TopicChip } from './TopicChip';
import { TopicPage } from './TopicPage';
import { aiContents, aiGroup, emptyContents, homeOverview, kitchenContents, kitchenTopic, overviewTopic } from './topicFixtures';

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

const opened = { onOpenTopic: vi.fn(), onOpenEntry: vi.fn(), onOpenPage: vi.fn() };
/** Without a written page, so that no page text is loaded. */
const overview: TopicsOverview = {
  ...homeOverview,
  topics: [overviewTopic({ id: 1, title: 'Kitchen renovation', knowledge_ids: [90, 91] }), ...homeOverview.topics.slice(1)],
};
const base = { overview, ...opened, onLeave: vi.fn(), onUpdate: vi.fn(), onDelete: vi.fn() };
const page = <TopicPage topic={kitchenTopic} {...base} />;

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
    show(<TopicPage topic={aiGroup} {...base} onUpdate={onUpdate} />);
    const subtopics = screen.getByRole('list', { name: 'Belongs to this topic' });
    expect(subtopics).toHaveTextContent('Agent conference in May Topic, watching');
    await user.click(within(subtopics).getByRole('button', { name: /^local models/i }));
    expect(opened.onOpenTopic).toHaveBeenCalledWith(51);
    expect(await screen.findByRole('list', { name: 'Mentioned in' })).toHaveTextContent('The AI weekly');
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
    show(<TopicPage topic={{ ...kitchenTopic, parent: { id: 5, title: 'AI' } }} {...base} />);
    expect(screen.getByRole('link', { name: 'AI' })).toHaveAttribute('href', '/memory?tab=topics&topic=5');
  });

  it('says when nothing belongs to it yet, and when it could not be loaded', async () => {
    vi.mocked(topicLinksApi.contents).mockResolvedValueOnce(answer(emptyContents));
    const { unmount } = show(page);
    expect(await screen.findByText('No thread, automation, artifact or mail about this yet.')).toBeInTheDocument();
    unmount();
    vi.mocked(topicLinksApi.contents).mockRejectedValueOnce(new Error('down'));
    show(page);
    expect(await screen.findByRole('alert')).toHaveTextContent('could not be loaded');
  });
});

describe('what belongs to a topic', () => {
  beforeEach(() => {
    for (const method of ['link', 'unlink', 'file'] as const) vi.spyOn(topicsOverviewApi, method).mockResolvedValue(answer(undefined));
    vi.spyOn(topicsOverviewApi, 'createConcept').mockResolvedValue(answer({ id: 99, title: 'Worktop', type: 'concept' }));
  });
  const belongs = () => screen.getByRole('region', { name: 'Belongs to this topic' });

  it('links knowledge that other topics have too, files topics, and takes both out', async () => {
    const user = userEvent.setup();
    show(page);
    await user.click(screen.getByRole('button', { name: 'Link something' }));
    const search = screen.getByRole('textbox', { name: 'Link something' });
    await user.type(search, 'insur');
    const found = within(belongs()).getByRole('button', { name: /^Travel insurance/ });
    expect(found).toHaveTextContent('also in Trip to Lisbon');
    await user.click(found);
    expect(topicsOverviewApi.link).toHaveBeenCalledWith(1, 93);

    await user.clear(search);
    await user.type(search, 'tax');
    await user.click(await within(belongs()).findByRole('button', { name: /^Tax return 2026/ }));
    expect(topicsOverviewApi.file).toHaveBeenCalledWith(6, 1);

    await user.click(screen.getByRole('button', { name: 'Take out Heat pump X2' }));
    await waitFor(() => expect(topicsOverviewApi.unlink).toHaveBeenCalledWith(1, 90));
  });

  it('makes a new concept only for a name nothing has', async () => {
    const user = userEvent.setup();
    show(page);
    await user.click(screen.getByRole('button', { name: 'Link something' }));
    const search = screen.getByRole('textbox', { name: 'Link something' });
    await user.type(search, 'travel insurance');
    expect(screen.queryByRole('button', { name: /New concept/ })).not.toBeInTheDocument();
    await user.clear(search);
    await user.type(search, 'Worktop');
    await user.click(screen.getByRole('button', { name: 'New concept “Worktop”' }));
    expect(topicsOverviewApi.createConcept).toHaveBeenCalledWith('Worktop', 1);
  });

  it('does not offer the topic itself or the one it lies under', async () => {
    const user = userEvent.setup();
    const local = { ...kitchenTopic, id: 51, title: 'Local models at home' };
    show(<TopicPage topic={local} {...base} />);
    await user.click(screen.getByRole('button', { name: 'Link something' }));
    const matches = screen.getByRole('list', { name: 'Matches' });
    expect(within(matches).queryByRole('button', { name: /^AI/ })).not.toBeInTheDocument();
    expect(within(matches).queryByRole('button', { name: /^Local models/ })).not.toBeInTheDocument();
    await user.type(screen.getByRole('textbox', { name: 'Link something' }), 'kitchen');
    expect(within(matches).getByRole('button', { name: /^Kitchen renovation/ })).toBeInTheDocument();
  });

  it('offers what its mail mentions often, and says why a link failed', async () => {
    vi.mocked(topicsOverviewApi.link).mockRejectedValue(
      Object.assign(new Error('404'), { isAxiosError: true, response: { data: { detail: 'knowledge entry not found' } } })
    );
    show(page);
    await userEvent.click(await screen.findByRole('button', { name: 'Link Clara Peters' }));
    expect(topicsOverviewApi.link).toHaveBeenCalledWith(1, 92);
    expect(await screen.findByRole('alert')).toHaveTextContent('knowledge entry not found');
  });

  it('lets the user write the text before Janus did', async () => {
    vi.mocked(wikiApi.createPage).mockResolvedValue(answer({ id: 300 }) as never);
    show(page);
    expect(screen.getByText(/New kitchen by March/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Write it myself' }));
    expect(wikiApi.createPage).toHaveBeenCalledWith('topic', 1);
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
