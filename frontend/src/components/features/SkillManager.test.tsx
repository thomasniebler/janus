import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import type { AxiosResponse } from 'axios';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { skillApi } from '../../api';
import { skillSuggestionsApi, type SkillSuggestion } from '../../skillSuggestionsApi';
import type { SkillSummary } from '../../types';
import { SkillManager } from './SkillManager';

// Spies on the shared objects (not vi.mock): with `isolate: false`, other tests load the real modules.
beforeEach(() => {
  vi.spyOn(skillApi, 'getSkills');
  vi.spyOn(skillSuggestionsApi, 'list');
  vi.spyOn(skillApi, 'getSkill');
  vi.spyOn(skillApi, 'createSkill');
  vi.spyOn(skillApi, 'updateSkill');
});
afterEach(() => vi.restoreAllMocks());

const response = <T,>(data: T): AxiosResponse<T> => ({ data }) as AxiosResponse<T>;

const skill: SkillSummary = {
  id: 1,
  name: 'incident-response',
  description: 'Triage production incidents.',
  license: 'MIT',
  created_at: '2026-06-01T00:00:00Z',
  updated_at: '2026-06-01T00:00:00Z',
};

const suggestion: SkillSuggestion = {
  key: 'k1',
  tools: ['search_mail', 'create_task'],
  optional: [false, false],
  turns: 3,
  examples: [],
  requests: [],
  intent: 'Handle incidents from mail',
  extends: null,
  brief: 'brief',
};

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

  it('opens the covered skill with the suggestion as the designer goal when a suggestion extends it', async () => {
    vi.mocked(skillApi.getSkill).mockResolvedValue(response({ ...skill, content: 'Existing steps' }) as never);
    renderIt(true, [{ ...suggestion, extends: { id: 1, name: 'incident-response' }, brief: 'Extend it with create_task' }]);
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Extend incident-response' }));
    expect(skillApi.getSkill).toHaveBeenCalledWith(1);
    expect(await screen.findByDisplayValue('Existing steps')).toBeInTheDocument();
    expect(screen.getByLabelText('What should this skill do?')).toHaveValue('Extend it with create_task');
  });

  it('records the routine when an extended skill is saved', async () => {
    vi.mocked(skillApi.getSkill).mockResolvedValue(response({ ...skill, content: 'Existing steps' }) as never);
    vi.mocked(skillApi.updateSkill).mockResolvedValue(response({ ...skill, content: 'Existing steps' }) as never);
    renderIt(true, [{ ...suggestion, extends: { id: 1, name: 'incident-response' } }]);
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Extend incident-response' }));
    await screen.findByDisplayValue('Existing steps');
    await user.click(screen.getByRole('button', { name: /save|update/i }));
    expect(skillApi.updateSkill).toHaveBeenCalledWith(1, expect.objectContaining({ source_tools: ['search_mail', 'create_task'] }));
  });

  it('records the routine when a skill drafted from a suggestion is created', async () => {
    vi.mocked(skillApi.createSkill).mockResolvedValue(response({ ...skill, id: 2, content: 'c' }) as never);
    renderIt(true);
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Draft skill' }));
    await user.type(screen.getByLabelText('Name'), 'mail-tasks');
    await user.type(screen.getByPlaceholderText('# Skill instructions'), 'Steps');
    await user.click(screen.getByRole('button', { name: /create|save/i }));
    expect(skillApi.createSkill).toHaveBeenCalledWith(expect.objectContaining({ name: 'mail-tasks', source_tools: ['search_mail', 'create_task'] }));
  });
});
