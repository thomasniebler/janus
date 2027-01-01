import type { QueryClient } from '@tanstack/react-query';
import type { Meta, StoryObj } from '@storybook/react';
import { automationBudgetQueryKey, automationCostsApi, automationUsageQueryKey } from '../../../automationCostsApi';
import { neverResolving, withApiOverride, withQueryData } from '../../../test/storybookQueryClient';
import type { AutomationBudget, AutomationUsage } from '../../../types';
import { AutomationCosts } from './AutomationCosts';
import { triggerDefinitionQueryKey } from './triggerDefinitionQueries';

const usage: AutomationUsage[] = [
  { definition_id: 1, runs: 30, llm_calls: 96, input_tokens: 410_000, output_tokens: 38_000, changed_runs: 4, estimated_cost: 1.2 },
  { definition_id: 2, runs: 12, llm_calls: 20, input_tokens: 52_000, output_tokens: 6_000, changed_runs: 12, estimated_cost: 0.0042 },
];

const seed = (budget: AutomationBudget, rows: AutomationUsage[]) => (queryClient: QueryClient) => {
  queryClient.setQueryData(automationBudgetQueryKey, budget);
  queryClient.setQueryData(automationUsageQueryKey(30), rows);
  queryClient.setQueryData(triggerDefinitionQueryKey, [
    { id: 1, name: 'Morning briefing' },
    { id: 2, name: 'File invoices' },
  ]);
};

const meta = { title: 'Features/Triggers/AutomationCosts', component: AutomationCosts } satisfies Meta<typeof AutomationCosts>;

export default meta;

type Story = StoryObj<typeof meta>;

/** Two automations ran; a daily limit is set and partly used. */
export const WithLimit: Story = {
  decorators: [withQueryData(seed({ daily_tokens: 200_000, per_automation_daily_tokens: 0, used_today: 64_000 }, usage))],
};

/** No limit, and no price configured: tokens are shown, a cost is not. */
export const NoLimitNoPrice: Story = {
  decorators: [
    withQueryData(
      seed(
        { daily_tokens: 0, per_automation_daily_tokens: 0, used_today: 1200 },
        usage.map((row) => ({ ...row, estimated_cost: null })),
      ),
    ),
  ],
};

export const NothingRan: Story = {
  decorators: [withQueryData(seed({ daily_tokens: 0, per_automation_daily_tokens: 0, used_today: 0 }, []))],
};

export const Loading: Story = {
  decorators: [
    withQueryData(),
    withApiOverride(automationCostsApi, 'budget', () => neverResolving()),
    withApiOverride(automationCostsApi, 'usage', () => neverResolving()),
  ],
};

export const Unavailable: Story = {
  decorators: [
    withQueryData(),
    withApiOverride(automationCostsApi, 'budget', () => Promise.reject(new Error('unavailable'))),
    withApiOverride(automationCostsApi, 'usage', () => Promise.reject(new Error('unavailable'))),
  ],
};
