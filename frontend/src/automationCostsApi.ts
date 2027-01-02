import { z } from 'zod';
import api from './lib/httpClient';
import { parseResponse } from './lib/apiValidation';
import type { Parsed } from './lib/apiValidation';
import type { AutomationBudget, AutomationBudgetInput, AutomationUsage } from './types';

const DEFINITIONS = '/api/runtime/definitions';

const budgetSchema = z.looseObject({
  daily_tokens: z.number().int(),
  per_automation_daily_tokens: z.number().int(),
  used_today: z.number().int(),
});

const usageListSchema = z.array(
  z.looseObject({
    definition_id: z.number().int(),
    runs: z.number().int(),
    llm_calls: z.number().int(),
    input_tokens: z.number().int(),
    output_tokens: z.number().int(),
    changed_runs: z.number().int(),
    estimated_cost: z.number().nullable(),
  }),
);

export const automationBudgetQueryKey = ['automation-budget'] as const;
export const automationUsageQueryKey = (days: number) => ['automation-usage', days] as const;

/** What automations used, and the user's daily limits for unattended work. */
export const automationCostsApi = {
  /** The daily limits, with today's usage. */
  budget: (): Parsed<AutomationBudget> => parseResponse(budgetSchema)(api.get(`${DEFINITIONS}/budget`)),
  setBudget: (data: AutomationBudgetInput): Parsed<AutomationBudget> =>
    parseResponse(budgetSchema)(api.put(`${DEFINITIONS}/budget`, data)),
  /** Runs, tokens, estimated cost and runs that changed something, per automation. */
  usage: (days: number): Parsed<AutomationUsage[]> =>
    parseResponse(usageListSchema)(api.get(`${DEFINITIONS}/usage`, { params: { days } })),
};
