import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import type { AxiosResponse } from 'axios';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { skillApi } from '../../api';
import { skillSuggestionsApi, type SkillSuggestion } from '../../skillSuggestionsApi';
import { SkillSuggestions, SkillSuggestionThreshold } from './SkillSuggestions';
import { skillSuggestion } from './skillSuggestionFixtures';

// Spies on the shared objects (not vi.mock): with `isolate: false`, SkillManager.test loads this component with the real API.
const response = <T,>(data: T): AxiosResponse<T> => ({ data }) as AxiosResponse<T>;

beforeEach(() => {
  vi.spyOn(skillSuggestionsApi, 'list').mockResolvedValue(response([skillSuggestion()]));
  vi.spyOn(skillSuggestionsApi, 'dismiss').mockResolvedValue(response(undefined));
  vi.spyOn(skillSuggestionsApi, 'getMinChats').mockResolvedValue(response({ min_chats: 5 }));
  vi.spyOn(skillSuggestionsApi, 'setMinChats').mockResolvedValue(response({ min_chats: 10 }));
  vi.spyOn(skillApi, 'createSkill').mockResolvedValue(response({}) as never);
  vi.spyOn(skillApi, 'updateSkill').mockResolvedValue(response({}) as never);
});
afterEach(() => vi.restoreAllMocks());

const show = (children: React.ReactNode) => {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={client}>{children}</QueryClientProvider>);
};

const renderIt = (suggestions?: SkillSuggestion[]) => {
  if (suggestions) vi.mocked(skillSuggestionsApi.list).mockResolvedValue(response(suggestions));
  const onChange = vi.fn();
  show(<SkillSuggestions onChange={onChange} />);
  return onChange;
};

describe('SkillSuggestions', () => {
  it('renders nothing without suggestions', async () => {
    renderIt([]);
    await waitFor(() => expect(skillSuggestionsApi.list).toHaveBeenCalled());
    expect(screen.queryByTestId('skill-suggestions')).not.toBeInTheDocument();
  });

  it('says what the skill is for and what would change, and saves it with one press', async () => {
    renderIt();
    expect(await screen.findByText('Turn new invoices into tasks with a due date')).toBeInTheDocument();
    expect(screen.getByText(/You asked for this in 6 chats, last on/)).toBeInTheDocument();
    expect(screen.getByText('Look for invoices in all mailboxes.')).toBeInTheDocument();
    vi.mocked(skillSuggestionsApi.list).mockResolvedValue(response([]));
    await userEvent.setup().click(screen.getByRole('button', { name: 'Save skill' }));
    await waitFor(() => expect(screen.queryByTestId('skill-suggestions')).not.toBeInTheDocument());
    const { name, description, content, id } = skillSuggestion();
    expect(skillApi.createSkill).toHaveBeenCalledWith({ name, description, content, suggestion_id: id });
  });

  it('saves a new version of the skill it extends, and says which', async () => {
    renderIt([skillSuggestion({ extends_skill_id: 4, name: 'mail-triage' })]);
    expect(await screen.findByText(/Changes your skill mail-triage/)).toBeInTheDocument();
    await userEvent.setup().click(screen.getByRole('button', { name: 'Save skill' }));
    await waitFor(() => expect(skillApi.updateSkill).toHaveBeenCalledWith(4, expect.objectContaining({ suggestion_id: 7 })));
    expect(skillApi.createSkill).not.toHaveBeenCalled();
  });

  it('hands the skill over to be changed', async () => {
    const onChange = renderIt();
    await userEvent.setup().click(await screen.findByRole('button', { name: 'Change it' }));
    expect(onChange).toHaveBeenCalledWith(skillSuggestion());
  });

  it('closes what is not useful, and says when that failed', async () => {
    vi.mocked(skillSuggestionsApi.dismiss).mockRejectedValueOnce(new Error('down'));
    renderIt();
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Not useful' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('That did not work');
    await user.click(screen.getByRole('button', { name: 'Not useful' }));
    await waitFor(() => expect(skillSuggestionsApi.dismiss).toHaveBeenCalledTimes(2));
    expect(skillSuggestionsApi.dismiss).toHaveBeenLastCalledWith(7);
  });
});

describe('SkillSuggestionThreshold', () => {
  it('shows and saves how often is enough', async () => {
    show(<SkillSuggestionThreshold />);
    const select = await screen.findByLabelText('Suggest a skill when I ask for the same thing in');
    expect(select).toHaveValue('5');
    vi.mocked(skillSuggestionsApi.getMinChats).mockResolvedValue(response({ min_chats: 10 }));
    await userEvent.setup().selectOptions(select, '10 chats');
    expect(skillSuggestionsApi.setMinChats).toHaveBeenCalledWith(10);
    await waitFor(() => expect(select).toBeEnabled());
    expect(select).toHaveValue('10');
  });
});
