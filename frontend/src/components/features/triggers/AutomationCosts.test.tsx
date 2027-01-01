import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import type { AxiosResponse } from 'axios';
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { triggerDefinitionApi } from '../../../api';
import { automationCostsApi } from '../../../automationCostsApi';
import type { TriggerDefinition } from '../../../types';
import { AutomationCosts } from './AutomationCosts';
import { formatCost, formatRunUsage, formatTokens } from './triggerPresentation';

beforeEach(() => {
  for (const method of ['budget', 'setBudget', 'usage'] as const) vi.spyOn(automationCostsApi, method);
  vi.spyOn(triggerDefinitionApi, 'list');
});
afterEach(() => vi.restoreAllMocks());

const response = <T,>(data: T): AxiosResponse<T> => ({ data }) as AxiosResponse<T>;

const renderCard = () =>
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })}>
      <AutomationCosts />
    </QueryClientProvider>,
  );

describe('AutomationCosts', () => {
  beforeEach(() => {
    vi.mocked(triggerDefinitionApi.list).mockResolvedValue(response([{ id: 1, name: 'Morning briefing' } as TriggerDefinition]));
    vi.mocked(automationCostsApi.budget).mockResolvedValue(response({ daily_tokens: 0, per_automation_daily_tokens: 0, used_today: 64_000 }));
    vi.mocked(automationCostsApi.usage).mockResolvedValue(
      response([
        { definition_id: 1, runs: 30, llm_calls: 96, input_tokens: 410_000, output_tokens: 38_000, changed_runs: 4, estimated_cost: 1.2 },
        { definition_id: 9, runs: 2, llm_calls: 2, input_tokens: 900, output_tokens: 50, changed_runs: 0, estimated_cost: null },
      ]),
    );
  });

  it('lists what each automation used, with a cost only where a price is set', async () => {
    renderCard();

    const rows = await screen.findAllByTestId('automation-usage-row');
    expect(within(rows[0]).getByText('Morning briefing')).toBeInTheDocument();
    expect(rows[0]).toHaveTextContent('448k');
    expect(rows[0]).toHaveTextContent('about $1.20');
    expect(within(rows[1]).getByText('Deleted automation')).toBeInTheDocument();
    expect(rows[1]).toHaveTextContent('No price set');
    expect(await screen.findByTestId('automation-used-today')).toHaveTextContent('Used today: 64k tokens.');
  });

  it('saves the limits and shows today against the new limit', async () => {
    vi.mocked(automationCostsApi.setBudget).mockResolvedValue(
      response({ daily_tokens: 200_000, per_automation_daily_tokens: 0, used_today: 64_000 }),
    );
    renderCard();

    const field = await screen.findByLabelText('All automations, tokens per day');
    expect(screen.getByRole('button', { name: 'Save limits' })).toBeDisabled();
    await userEvent.clear(field);
    await userEvent.type(field, '200000');
    await userEvent.click(screen.getByRole('button', { name: 'Save limits' }));

    expect(automationCostsApi.setBudget).toHaveBeenCalledWith({ daily_tokens: 200_000, per_automation_daily_tokens: 0 });
    expect(await screen.findByText(/Used today: 64k tokens of 200k\./)).toBeInTheDocument();
  });

  it('asks for another range', async () => {
    renderCard();
    await screen.findAllByTestId('automation-usage-row');
    await userEvent.click(screen.getByRole('button', { name: '7 days' }));
    expect(automationCostsApi.usage).toHaveBeenLastCalledWith(7);
  });
});

describe('run usage text', () => {
  it('says what a run used and whether it called writing tools', () => {
    expect(formatRunUsage({ llm_calls: 2, input_tokens: 2000, output_tokens: 400, write_calls: 1, estimated_cost: 0.008 })).toBe(
      '2 model calls · 2400 tokens · about $0.0080 · 1 writing tool call',
    );
    expect(formatRunUsage({ llm_calls: 1, input_tokens: 20_000, output_tokens: 0, write_calls: 0, estimated_cost: null })).toBe(
      '1 model call · 20k tokens · only read',
    );
    expect(formatRunUsage({ llm_calls: 0 })).toBeNull();
  });

  it('formats tokens and costs', () => {
    expect([formatTokens(950), formatTokens(12_400), formatTokens(1_400_000)]).toEqual(['950', '12k', '1.4M']);
    expect([formatCost(null), formatCost(0), formatCost(1.234)]).toEqual([null, '$0', 'about $1.23']);
  });
});
