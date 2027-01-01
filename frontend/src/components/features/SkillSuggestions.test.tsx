import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import type { AxiosResponse } from 'axios';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { skillSuggestionsApi, type SkillSuggestion } from '../../skillSuggestionsApi';
import { SkillSuggestions } from './SkillSuggestions';

// Spies on the shared object (not vi.mock): with `isolate: false`, SkillManager's tests may load this
// component with the real module first in the same worker.
beforeEach(() => {
  vi.spyOn(skillSuggestionsApi, 'list');
  vi.spyOn(skillSuggestionsApi, 'dismiss');
  vi.spyOn(skillSuggestionsApi, 'intents').mockResolvedValue(response({ intents: {} }));
});
afterEach(() => vi.restoreAllMocks());

const response = <T,>(data: T): AxiosResponse<T> => ({ data }) as AxiosResponse<T>;

const suggestion: SkillSuggestion = {
  key: 'k1',
  tools: ['search_mail', 'create_task'],
  optional: [false, false],
  turns: 8,
  chats: 6,
  examples: ['Invoices', 'Travel'],
  requests: [],
  intent: 'Turn invoice mails into tasks',
  extends: null,
  brief: 'Janus handled these requests with the tools search_mail -> create_task ...',
};

const renderIt = (onDraft = vi.fn(), onExtend = vi.fn()) => {
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })}>
      <SkillSuggestions onDraft={onDraft} onExtend={onExtend} />
    </QueryClientProvider>
  );
  return { onDraft, onExtend };
};

describe('SkillSuggestions', () => {
  it('renders nothing without suggestions', async () => {
    vi.mocked(skillSuggestionsApi.list).mockResolvedValue(response([]));
    renderIt();
    await vi.waitFor(() => expect(skillSuggestionsApi.list).toHaveBeenCalled());
    expect(screen.queryByTestId('skill-suggestions')).not.toBeInTheDocument();
  });

  it('shows the routine and hands its brief to the designer', async () => {
    vi.mocked(skillSuggestionsApi.list).mockResolvedValue(response([suggestion]));
    const { onDraft } = renderIt();
    const user = userEvent.setup();
    expect(await screen.findByText('search_mail → create_task')).toBeInTheDocument();
    expect(screen.getByText('Turn invoice mails into tasks')).toBeInTheDocument();
    expect(screen.getByText(/In 6 chats, e.g. Invoices, Travel/)).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Draft skill' }));
    expect(onDraft).toHaveBeenCalledWith(suggestion.brief, ['search_mail', 'create_task']);
    expect(skillSuggestionsApi.intents).not.toHaveBeenCalled();
  });

  it('marks optional steps and shows what the user asked', async () => {
    vi.mocked(skillSuggestionsApi.list).mockResolvedValue(
      response([{ ...suggestion, tools: ['search_mail', 'create_task', 'notify'], optional: [false, false, true], requests: ['Make tasks from invoices'] }])
    );
    renderIt();
    expect(await screen.findByText('search_mail → create_task → (notify)')).toBeInTheDocument();
    expect(screen.getByText('You asked: “Make tasks from invoices”')).toBeInTheDocument();
  });

  it('offers to extend the library skill that already covers part of the routine', async () => {
    vi.mocked(skillSuggestionsApi.list).mockResolvedValue(response([{ ...suggestion, extends: { id: 7, name: 'mail-triage' } }]));
    const { onDraft, onExtend } = renderIt();
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Extend mail-triage' }));
    expect(onExtend).toHaveBeenCalledWith(7, suggestion.brief, ['search_mail', 'create_task']);
    expect(onDraft).not.toHaveBeenCalled();
    expect(screen.queryByRole('button', { name: 'Draft skill' })).not.toBeInTheDocument();
  });

  it('asks the model once for missing goals and reloads the suggestions when it wrote some', async () => {
    vi.mocked(skillSuggestionsApi.list)
      .mockResolvedValueOnce(response([{ ...suggestion, intent: null }]))
      .mockResolvedValue(response([suggestion]));
    vi.mocked(skillSuggestionsApi.intents).mockResolvedValue(response({ intents: { k1: 'Turn invoice mails into tasks' } }));
    renderIt();
    expect(await screen.findByText('Turn invoice mails into tasks')).toBeInTheDocument();
    expect(skillSuggestionsApi.intents).toHaveBeenCalledTimes(1);
    expect(skillSuggestionsApi.list).toHaveBeenCalledTimes(2);
  });

  it('does not retry when no goal could be written', async () => {
    vi.mocked(skillSuggestionsApi.list).mockResolvedValue(response([{ ...suggestion, intent: null }]));
    renderIt();
    expect(await screen.findByText('search_mail → create_task')).toBeInTheDocument();
    await vi.waitFor(() => expect(skillSuggestionsApi.intents).toHaveBeenCalledTimes(1));
    expect(skillSuggestionsApi.list).toHaveBeenCalledTimes(1);
  });

  it('dismisses a suggestion', async () => {
    vi.mocked(skillSuggestionsApi.list).mockResolvedValue(response([suggestion]));
    vi.mocked(skillSuggestionsApi.dismiss).mockResolvedValue(response(undefined) as never);
    renderIt();
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Not now' }));
    expect(skillSuggestionsApi.dismiss).toHaveBeenCalledWith('k1');
  });
});
