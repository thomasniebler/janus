import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import type { AxiosResponse } from 'axios';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { skillApi } from '../../api';
import { skillSuggestionsApi, type SkillSuggestion } from '../../skillSuggestionsApi';
import type { SkillSummary } from '../../types';
import { skillSuggestion } from './skillSuggestionFixtures';
import { SkillManager } from './SkillManager';

const response = <T,>(data: T): AxiosResponse<T> => ({ data }) as AxiosResponse<T>;

// Spies on the shared objects (not vi.mock): with `isolate: false`, other tests load the real modules.
beforeEach(() => {
  vi.spyOn(skillApi, 'getSkills');
  vi.spyOn(skillSuggestionsApi, 'list');
  vi.spyOn(skillSuggestionsApi, 'getMinChats').mockResolvedValue(response({ min_chats: 5 }));
  vi.spyOn(skillApi, 'createSkill');
  vi.spyOn(skillApi, 'updateSkill');
});
afterEach(() => vi.restoreAllMocks());

const skill: SkillSummary = {
  id: 1,
  name: 'incident-response',
  description: 'Triage production incidents.',
  license: 'MIT',
  created_at: '2026-06-01T00:00:00Z',
  updated_at: '2026-06-01T00:00:00Z',
};

const suggestion = skillSuggestion();

const renderIt = (isAdmin: boolean, suggestions: SkillSuggestion[] = [suggestion]) => {
  vi.mocked(skillApi.getSkills).mockResolvedValue(response([skill]));
  vi.mocked(skillSuggestionsApi.list).mockResolvedValue(response(suggestions));
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <SkillManager isAdmin={isAdmin} />
    </QueryClientProvider>
  );
};

describe('SkillManager', () => {
  it('gives admins the controls that change the shared library', async () => {
    renderIt(true);
    expect(await screen.findByText('incident-response')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'New Skill' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Edit incident-response' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Delete incident-response' })).toBeInTheDocument();
    expect(screen.getByText('Import from GitHub community catalog')).toBeInTheDocument();
    expect(await screen.findByTestId('skill-suggestions')).toBeInTheDocument();
  });

  it('shows non-admins the library read-only', async () => {
    renderIt(false);
    expect(await screen.findByText('incident-response')).toBeInTheDocument();
    expect(screen.getByText(/only admins can change them/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'New Skill' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Edit incident-response' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Delete incident-response' })).not.toBeInTheDocument();
    expect(screen.queryByText('Import from GitHub community catalog')).not.toBeInTheDocument();
    expect(screen.queryByTestId('skill-suggestions')).not.toBeInTheDocument();
  });

  it('opens a suggested skill in the editor, and saving it there takes the suggestion over', async () => {
    vi.mocked(skillApi.createSkill).mockResolvedValue(response({ ...skill, id: 2, content: 'c' }) as never);
    renderIt(true);
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Change it' }));
    const name = screen.getByLabelText('Name');
    expect(name).toHaveValue('invoices-to-tasks');
    await user.clear(name);
    await user.type(name, 'file-invoices');
    await user.click(screen.getByRole('button', { name: 'Create' }));
    expect(skillApi.createSkill).toHaveBeenCalledWith(
      expect.objectContaining({ name: 'file-invoices', content: suggestion.content, suggestion_id: suggestion.id })
    );
  });

  it('edits the skill a suggestion extends, and keeps its license', async () => {
    vi.mocked(skillApi.updateSkill).mockResolvedValue(response({ ...skill, content: 'c' }) as never);
    renderIt(true, [skillSuggestion({ extends_skill_id: 1, name: 'incident-response' })]);
    await screen.findByText('incident-response');
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Change it' }));
    await user.click(screen.getByRole('button', { name: 'Save changes' }));
    expect(skillApi.updateSkill).toHaveBeenCalledWith(1, expect.objectContaining({ license: 'MIT', suggestion_id: suggestion.id }));
  });
});
