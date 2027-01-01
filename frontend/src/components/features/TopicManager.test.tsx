import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import type { AxiosResponse } from 'axios';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, useLocation, useNavigate } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { topicApi, wikiApi } from '../../api';
import { knowledgeStackApi } from '../../lib/knowledgeStack';
import { topicLinksApi } from '../../lib/topicLinksApi';
import { topicsOverviewApi, type TopicsOverview } from '../../lib/topicsOverview';
import type { TopicDetail, WikiPageDetail, WikiPageSummary, WikiSynthesisStatus } from '../../types';
import { sampleGraph, sampleProvenance } from './knowledgeStackFixtures';
import { TopicManager } from './TopicManager';
import { emptyContents, homeOverview, kitchenTopic, overviewEntry, overviewTopic } from './topics/topicFixtures';

// Shared factory; see src/test/apiMock.ts for why every file must use it.
vi.mock('../../api', async (importOriginal) => {
  const { mockApiModule } = await import('../../test/apiMock');
  return mockApiModule(importOriginal);
});

const answer = <T,>(data: T) => ({ data }) as AxiosResponse<T>;

const summary = (overrides: Partial<WikiPageSummary> = {}): WikiPageSummary => ({
  id: 293,
  slug: 'travel-insurance',
  title: 'Travel insurance',
  subject_type: 'entity',
  subject_id: 93,
  user_edited: false,
  synthesized_at: '2026-09-29T06:00:00Z',
  updated_at: '2026-09-29T06:00:00Z',
  pending_proposals: 0,
  ...overrides,
});

const detail = (overrides: Partial<WikiPageDetail> = {}): WikiPageDetail => ({
  ...summary(),
  body: 'Covers trips of up to 42 days [1].',
  citations: [{ n: 1, chunk_id: 3, source_id: 2, source_type: 'email', title: 'Policy mail', date: null }],
  proposals: [],
  revisions: [
    { id: 11, body: 'Covers trips of up to 42 days [1].', citations: [], author: 'janus', kind: 'published', created_at: '2026-09-29T06:00:00Z' },
    { id: 10, body: 'Older text', citations: [], author: 'janus', kind: 'published', created_at: '2026-09-28T06:00:00Z' },
  ],
  ancestors: [],
  children: [],
  backlinks: [],
  ...overrides,
});

const synthesis = (overrides: Partial<WikiSynthesisStatus> = {}): WikiSynthesisStatus => ({
  enabled: false,
  model: 'ollama/llama3',
  is_cloud: false,
  monthly_token_budget: 2_000_000,
  period: '2026-09',
  tokens_used: 1000,
  ...overrides,
});

const Where = () => {
  const { pathname, search } = useLocation();
  const navigate = useNavigate();
  return (
    <>
      <output data-testid="where">{pathname + search}</output>
      <button type="button" onClick={() => navigate(-1)}>
        Browser back
      </button>
    </>
  );
};

const show = (entry = '/memory?tab=topics') =>
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })}>
      <MemoryRouter initialEntries={[entry]}>
        <Where />
        <TopicManager />
      </MemoryRouter>
    </QueryClientProvider>
  );

const overviewIs = (overview: TopicsOverview) => vi.spyOn(topicsOverviewApi, 'get').mockResolvedValue(answer(overview));
const where = () => screen.getByTestId('where');
const ENTRY = '/memory?tab=topics&entry=93';

beforeEach(() => {
  vi.resetAllMocks();
  overviewIs(homeOverview);
  vi.spyOn(topicLinksApi, 'contents').mockResolvedValue(answer(emptyContents));
  vi.mocked(topicApi.get).mockImplementation(async (id) => answer({ ...kitchenTopic, id, title: id === 1 ? 'Kitchen renovation' : `Topic ${id}` }));
  vi.mocked(wikiApi.listPages).mockResolvedValue(answer([]));
  vi.mocked(wikiApi.getPage).mockImplementation(async (id) => answer(detail({ id })));
  vi.mocked(wikiApi.getSynthesis).mockResolvedValue(answer(synthesis()));
});
afterEach(() => vi.restoreAllMocks());

describe('the lists', () => {
  it('shows running topics with what belongs to them, and folds the rest away', async () => {
    const user = userEvent.setup();
    show();
    const running = await screen.findByRole('list', { name: 'Running topics' });
    expect(within(running).getByRole('button', { name: /^Tax return 2026/ })).toHaveTextContent('new version to check');
    expect(within(running).queryByText('Heat pump X2')).not.toBeInTheDocument();
    await user.click(within(running).getByRole('button', { name: 'What belongs to Kitchen renovation' }));
    expect(screen.getByRole('list', { name: 'In Kitchen renovation' })).toHaveTextContent('Heat pump X2Product');
    await user.click(within(running).getByRole('button', { name: 'What belongs to AI' }));
    expect(screen.getByRole('list', { name: 'In AI' })).toHaveTextContent('Local models at home');

    expect(screen.queryByText('Trip to Lisbon')).not.toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /^Finished/ }));
    expect(screen.getByRole('list', { name: 'Finished topics' })).toHaveTextContent('Trip to Lisbon');
  });

  it('shows long lists in steps', async () => {
    overviewIs({
      ...homeOverview,
      topics: Array.from({ length: 50 }, (_, index) => overviewTopic({ id: index + 1, title: `Topic ${index + 1}` })),
      knowledge: Array.from({ length: 20 }, (_, index) => overviewEntry({ id: index + 1, title: `Concept ${index + 1}` })),
    });
    const user = userEvent.setup();
    show();
    const running = await screen.findByRole('list', { name: 'Running topics' });
    expect(within(running).getAllByRole('listitem')).toHaveLength(12);
    await user.click(screen.getByRole('button', { name: '38 more topics' }));
    expect(within(running).getAllByRole('listitem')).toHaveLength(42);
    await user.click(screen.getByRole('button', { name: 'Knowledge' }));
    await user.click(screen.getByRole('button', { name: '8 more entries' }));
    expect(within(screen.getByRole('list', { name: 'Knowledge' })).getAllByRole('listitem')).toHaveLength(20);
  });

  it('confirms a watched topic from the list', async () => {
    vi.mocked(topicApi.update).mockResolvedValue(answer({}) as never);
    const user = userEvent.setup();
    show();
    await user.click(await screen.findByRole('button', { name: /^Watching/ }));
    expect(screen.getByText(/keeps these out of briefings and digests/)).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Confirm Agent conference in May' }));
    await waitFor(() => expect(topicApi.update).toHaveBeenCalledWith(52, { status: 'active' }));
  });

  it('filters and orders knowledge', async () => {
    const user = userEvent.setup();
    show('/memory?tab=topics&view=knowledge');
    const list = await screen.findByRole('list', { name: 'Knowledge' });
    expect(list).toHaveTextContent('Energy savingno text yetConcept');
    await user.selectOptions(screen.getByRole('combobox', { name: 'Order' }), 'A to Z');
    expect(within(screen.getByRole('list', { name: 'Knowledge' })).getAllByRole('button')[0]).toHaveTextContent('Clara Peters');
    await user.selectOptions(screen.getByRole('combobox', { name: 'Kind' }), 'concept');
    expect(within(screen.getByRole('list', { name: 'Knowledge' })).getAllByRole('button')).toHaveLength(2);
  });

  it('searches names in both lists and the text of the pages', async () => {
    vi.mocked(wikiApi.listPages).mockImplementation(async (params) => answer(params?.query === 'trip' ? [summary({ id: 290 })] : []));
    show();
    await userEvent.type(await screen.findByRole('textbox', { name: 'Search topics and knowledge' }), 'trip');
    expect(screen.getByRole('list', { name: 'Topics found' })).toHaveTextContent('Trip to Lisbonresolved');
    await waitFor(() => expect(screen.getByRole('list', { name: 'Knowledge found' })).toHaveTextContent('Heat pump X2'));
    await userEvent.type(screen.getByRole('textbox', { name: 'Search topics and knowledge' }), 'xyz');
    expect(await screen.findByText('Nothing matches this search.')).toBeInTheDocument();
  });

  it('says when nothing could be loaded', async () => {
    vi.spyOn(topicsOverviewApi, 'get').mockRejectedValue(new Error('down'));
    show();
    expect(await screen.findByRole('alert')).toHaveTextContent('could not be loaded');
  });
});

describe('opening something', () => {
  it('opens a topic and its knowledge, each a step for the Back button', async () => {
    const user = userEvent.setup();
    show();
    await user.click(await screen.findByRole('button', { name: /^Kitchen renovation/ }));
    expect(await screen.findByRole('heading', { name: 'Kitchen renovation' })).toBeInTheDocument();
    await user.click(within(screen.getByTestId('topic-page')).getByRole('button', { name: /^Heat pump X2/ }));
    expect(await screen.findByTestId('entry-page')).toBeInTheDocument();
    expect(where()).toHaveTextContent('/memory?tab=topics&entry=90');
    await user.click(screen.getByRole('button', { name: 'Browser back' }));
    expect(where()).toHaveTextContent('/memory?tab=topics&topic=1');
    await user.click(screen.getByRole('button', { name: 'All topics' }));
    expect(where()).toHaveTextContent(/\/memory\?tab=topics$/);
  });

  it('shows the topics an entry came up in, finished ones too, and links another', async () => {
    vi.spyOn(topicsOverviewApi, 'link').mockResolvedValue(answer(undefined));
    const user = userEvent.setup();
    show(ENTRY);
    const topics = await screen.findByRole('region', { name: 'Came up in' });
    expect(topics).toHaveTextContent('Trip to Lisbon Topic, resolved');
    await user.click(within(topics).getByRole('button', { name: 'Link a topic' }));
    await user.click(within(topics).getByRole('button', { name: /^Kitchen renovation/ }));
    expect(topicsOverviewApi.link).toHaveBeenCalledWith(1, 93);
  });

  it('opens the topic or entry a ?wiki link names, by exact title in any case or by slug', async () => {
    vi.mocked(wikiApi.listPages).mockResolvedValue(
      answer([summary({ id: 290, title: 'Travel insurance notes', slug: 'travel-insurance-notes' }), summary()])
    );
    const { unmount } = show('/memory?tab=wiki&wiki=TRAVEL%20INSURANCE');
    expect(await screen.findByRole('region', { name: 'Came up in' })).toBeInTheDocument();
    expect(wikiApi.getPage).toHaveBeenCalledWith(293);
    expect(wikiApi.getPage).not.toHaveBeenCalledWith(290);
    unmount();

    vi.mocked(wikiApi.listPages).mockResolvedValue(answer([summary({ id: 201, title: 'Kitchen renovation', slug: 'kitchen' })]));
    show('/memory?tab=topics&wiki=kitchen');
    expect(await screen.findByTestId('topic-page')).toBeInTheDocument();
  });

  it('says when a ?wiki link has no page yet and leaves its name in the search box', async () => {
    show('/memory?tab=topics&wiki=Other%20Page');
    expect(await screen.findByText('There is no page called “Other Page” yet.')).toBeInTheDocument();
    expect(screen.getByRole('textbox', { name: 'Search topics and knowledge' })).toHaveValue('Other Page');
    await userEvent.clear(screen.getByRole('textbox', { name: 'Search topics and knowledge' }));
    expect(screen.getByRole('list', { name: 'Running topics' })).toBeInTheDocument();
  });

  it('follows a [[wiki link]] inside a page', async () => {
    vi.mocked(wikiApi.getPage).mockImplementation(async (id) => answer(detail({ id, body: id === 293 ? 'See [[Old notes|the notes]].' : 'The old notes.' })));
    vi.mocked(wikiApi.listPages).mockResolvedValue(answer([summary({ id: 294, title: 'Old notes', slug: 'old-notes' })]));
    show(ENTRY);
    await userEvent.click(await screen.findByRole('link', { name: 'the notes' }));
    expect(await screen.findByText('The old notes.')).toBeInTheDocument();
  });

  it('opens a node of the graph', async () => {
    vi.spyOn(knowledgeStackApi, 'getGraph').mockResolvedValue({ data: sampleGraph() } as never);
    show();
    await userEvent.click(await screen.findByRole('button', { name: 'Graph' }));
    await userEvent.click(await screen.findByRole('button', { name: 'person: Dana Whitfield' }));
    await userEvent.click(screen.getByRole('button', { name: 'Open wiki page' }));
    await waitFor(() => expect(wikiApi.getPage).toHaveBeenLastCalledWith(4));
    expect(screen.getByRole('list', { name: 'Knowledge' })).toBeInTheDocument();
  });

  it('deletes only an entry no source mentions', async () => {
    vi.spyOn(topicsOverviewApi, 'deleteEntry').mockResolvedValue(answer(undefined));
    const { unmount } = show(ENTRY);
    await screen.findByRole('region', { name: 'Came up in' });
    expect(screen.queryByRole('button', { name: /^Delete/ })).not.toBeInTheDocument();
    unmount();
    // The list no longer has the entry when it is read again.
    vi.mocked(topicsOverviewApi.deleteEntry).mockImplementation(async () => {
      overviewIs({ ...homeOverview, knowledge: homeOverview.knowledge.filter((entry) => entry.id !== 91) });
      return answer(undefined);
    });
    show('/memory?tab=topics&entry=91');
    await userEvent.click(await screen.findByRole('button', { name: 'Delete Energy saving' }));
    await userEvent.click(within(await screen.findByRole('dialog', { name: 'Delete entry?' })).getByRole('button', { name: 'Delete' }));
    expect(topicsOverviewApi.deleteEntry).toHaveBeenCalledWith(91);
    await waitFor(() => expect(where()).not.toHaveTextContent('entry='));
  });
});

describe('the text of a page', () => {
  it('links citations to its sources and restores an older version', async () => {
    vi.mocked(wikiApi.restoreRevision).mockResolvedValue(answer(detail({ body: 'Older text' })));
    show(ENTRY);
    const page = await screen.findByLabelText('Wiki page');
    expect(within(page).getByRole('link', { name: '[1]' })).toHaveAttribute('href', '#wiki-cite-1');
    expect(within(page).getByRole('list', { name: 'Sources' })).toHaveTextContent('Policy mail');
    await userEvent.click(within(page).getByRole('button', { name: 'History' }));
    await userEvent.click(within(within(page).getByRole('list', { name: 'Revisions' })).getByRole('button', { name: 'Restore' }));
    expect(wikiApi.restoreRevision).toHaveBeenCalledWith(10);
    expect(await within(page).findByText('Older text')).toBeInTheDocument();
  });

  it('can be edited on a topic’s page', async () => {
    vi.mocked(wikiApi.editPage).mockResolvedValue(answer(detail({ id: 201, body: 'My notes', user_edited: true })));
    show('/memory?tab=topics&topic=1');
    await userEvent.click(await screen.findByRole('button', { name: 'Edit' }));
    const editor = screen.getByLabelText(/Page text/);
    await userEvent.clear(editor);
    await userEvent.type(editor, 'My notes');
    await userEvent.click(screen.getByRole('button', { name: 'Save' }));
    expect(wikiApi.editPage).toHaveBeenCalledWith(201, 'My notes');
    expect(await screen.findByText('Edited by you')).toBeInTheDocument();
  });

  it('shows a proposal next to the current text and dismisses it', async () => {
    const proposal = { id: 20, body: 'Janus rewrite', citations: [], author: 'janus' as const, kind: 'proposed' as const, status: 'pending' as const, created_at: '2026-09-29T07:00:00Z' };
    vi.mocked(wikiApi.getPage).mockResolvedValue(answer(detail({ user_edited: true, proposals: [proposal], pending_proposals: 1 })));
    vi.mocked(wikiApi.dismissRevision).mockResolvedValue(answer(undefined));
    show(ENTRY);
    const box = await screen.findByLabelText('Proposed revision');
    expect(within(box).getByText('Janus rewrite')).toBeInTheDocument();
    await userEvent.click(within(box).getByRole('button', { name: 'Dismiss' }));
    expect(wikiApi.dismissRevision).toHaveBeenCalledWith(20);
    await waitFor(() => expect(wikiApi.getPage).toHaveBeenCalledTimes(2));
  });

  it('drills down from a [n] marker to the raw passage on the Sources tab (JAN-334)', async () => {
    vi.spyOn(knowledgeStackApi, 'getProvenance').mockResolvedValue({ data: sampleProvenance() } as never);
    show(ENTRY);
    const page = await screen.findByLabelText('Wiki page');
    await userEvent.click(within(page).getByRole('link', { name: '[1]' }));
    expect(within(page).getByRole('tab', { name: 'Sources' })).toHaveAttribute('aria-selected', 'true');
    const passage = await within(page).findByLabelText('Passage 1');
    expect(passage).toHaveTextContent('sign the renewal by 1 November');
    expect(passage.closest('li')).toHaveAttribute('aria-current', 'true');
    expect(within(page).getByText('Mentions: Dana Whitfield, Northwind')).toBeInTheDocument();
    const citations = within(page).getByRole('list', { name: 'Citations' });
    await userEvent.click(within(citations).getByRole('button', { name: /\[2\] Renewal budget/ }));
    expect(within(citations).getByText('Agreed with finance in September.')).toBeInTheDocument();
    expect(within(page).getByRole('list', { name: 'Linked facts' })).toHaveTextContent('not cited yet');

    const entities = within(page).getByRole('list', { name: 'Linked entities' });
    expect(within(entities).queryByRole('button', { name: /Northwind/ })).not.toBeInTheDocument();
    await userEvent.click(within(entities).getByRole('button', { name: 'Open the wiki page about Dana Whitfield' }));
    await waitFor(() => expect(wikiApi.getPage).toHaveBeenLastCalledWith(4));
  });
});

describe('the settings', () => {
  const openSettings = async () => userEvent.click(await screen.findByRole('button', { name: 'Text settings' }));

  it('ask before texts are written with a cloud model', async () => {
    vi.mocked(wikiApi.getSynthesis).mockResolvedValue(answer(synthesis({ is_cloud: true, model: 'openai/gpt' })));
    vi.mocked(wikiApi.updateSynthesis).mockResolvedValue(answer(synthesis({ is_cloud: true, model: 'openai/gpt', enabled: true })));
    show();
    await openSettings();
    await userEvent.click(await screen.findByRole('checkbox', { name: 'Wiki synthesis' }));
    // The in-app ConfirmDialog asks, not the browser (JAN-292).
    const dialog = await screen.findByRole('dialog', { name: 'Send passages to a cloud model?' });
    expect(within(dialog).getByText(/openai\/gpt/)).toBeInTheDocument();
    await userEvent.click(within(dialog).getByRole('button', { name: 'Cancel' }));
    expect(wikiApi.updateSynthesis).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole('checkbox', { name: 'Wiki synthesis' }));
    await userEvent.click(within(await screen.findByRole('dialog', { name: 'Send passages to a cloud model?' })).getByRole('button', { name: 'Turn on' }));
    expect(wikiApi.updateSynthesis).toHaveBeenCalledWith(true);
  });

  it('say when they could not be loaded', async () => {
    vi.mocked(wikiApi.getSynthesis).mockRejectedValue(new Error('down'));
    show();
    await openSettings();
    expect(await screen.findByText('Could not load the wiki settings.')).toBeInTheDocument();
  });
});

describe('New', () => {
  const openForm = async () => {
    await userEvent.click(await screen.findByRole('button', { name: 'New' }));
    return within(screen.getByRole('form', { name: 'New' }));
  };

  it('creates a manual topic with marker keywords and opens it', async () => {
    vi.mocked(topicApi.create).mockResolvedValue(answer({ id: 21 }) as never);
    const user = userEvent.setup();
    show();
    const form = await openForm();
    await user.type(form.getByLabelText('Manual topic title'), 'Home blog');
    await user.type(form.getByLabelText('Manual topic description'), 'Posts, deployments, and workflow mail.');
    expect(form.getByRole('button', { name: 'Save topic' })).toBeDisabled();
    await user.type(form.getByLabelText('Manual topic marker keywords'), ' example.com, deploy preview ');
    await user.click(form.getByRole('button', { name: 'Save topic' }));
    await waitFor(() =>
      expect(topicApi.create).toHaveBeenCalledWith({
        title: 'Home blog',
        summary: 'Posts, deployments, and workflow mail.',
        marker_keywords: ['example.com', 'deploy preview'],
      })
    );
    await waitFor(() => expect(where()).toHaveTextContent('/memory?tab=topics&topic=21'));
  });

  it('creates a group, and says why it could not', async () => {
    vi.mocked(wikiApi.createGroup).mockRejectedValueOnce(
      Object.assign(new Error('422'), { isAxiosError: true, response: { data: { detail: 'A topic called "ETO" already exists' } } })
    );
    vi.mocked(wikiApi.createGroup).mockResolvedValue(answer(detail({ id: 9, subject_type: 'topic', subject_id: 31 })));
    show();
    const form = await openForm();
    await userEvent.click(form.getByRole('radio', { name: 'Group' }));
    await userEvent.type(form.getByLabelText('Group title'), 'ETO');
    await userEvent.click(form.getByRole('button', { name: 'Save group' }));
    expect(await form.findByRole('alert')).toHaveTextContent('already exists');
    await userEvent.type(form.getByLabelText('Group marker keywords'), 'eto, explorer');
    await userEvent.click(form.getByRole('button', { name: 'Save group' }));
    await waitFor(() => expect(where()).toHaveTextContent('topic=31'));
    expect(wikiApi.createGroup).toHaveBeenLastCalledWith('ETO', [], ['eto', 'explorer']);
  });

  it('creates a concept from its name alone', async () => {
    vi.spyOn(topicsOverviewApi, 'createConcept').mockResolvedValue(answer({ id: 90, title: 'Heat pump', type: 'concept' }));
    show();
    const form = await openForm();
    await userEvent.click(form.getByRole('radio', { name: 'Concept' }));
    await userEvent.type(form.getByLabelText('Concept name'), ' Heat pump ');
    await userEvent.click(form.getByRole('button', { name: 'Save concept' }));
    await waitFor(() => expect(where()).toHaveTextContent('entry=90'));
    expect(topicsOverviewApi.createConcept).toHaveBeenCalledWith('Heat pump');
  });
});

describe('a topic’s page', () => {
  const manual: TopicDetail = { ...kitchenTopic, origin: 'manual' };

  it('edits the marker keywords of a manual topic', async () => {
    vi.mocked(topicApi.get).mockResolvedValue(answer(manual));
    vi.mocked(topicApi.update).mockResolvedValue(answer(manual));
    const user = userEvent.setup();
    show('/memory?tab=topics&topic=1');
    const keywords = await screen.findByLabelText('Edit manual topic marker keywords');
    await user.clear(keywords);
    await user.type(keywords, 'kitchen, tiles');
    await user.click(screen.getByRole('button', { name: /save changes/i }));
    await waitFor(() =>
      expect(topicApi.update).toHaveBeenCalledWith(1, { title: manual.title, summary: manual.summary, marker_keywords: ['kitchen', 'tiles'] })
    );
  });

  it('deletes the topic only after the in-app confirmation (JAN-292)', async () => {
    vi.mocked(topicApi.delete).mockResolvedValue(answer(undefined));
    const user = userEvent.setup();
    show('/memory?tab=topics&topic=1');
    await user.click(await screen.findByRole('button', { name: 'Delete topic "Kitchen renovation"' }));
    await user.click(within(await screen.findByRole('dialog', { name: 'Delete topic?' })).getByRole('button', { name: 'Cancel' }));
    expect(topicApi.delete).not.toHaveBeenCalled();
    await user.click(screen.getByRole('button', { name: 'Delete topic "Kitchen renovation"' }));
    const dialog = await screen.findByRole('dialog', { name: 'Delete topic?' });
    expect(dialog).toHaveTextContent('The knowledge linked to it stays.');
    await user.click(within(dialog).getByRole('button', { name: 'Delete' }));
    await waitFor(() => expect(topicApi.delete).toHaveBeenCalledWith(1));
    await waitFor(() => expect(where()).not.toHaveTextContent('topic='));
  });
});
