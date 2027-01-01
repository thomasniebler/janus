import React, { useState } from 'react';
import { Coins } from 'lucide-react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { automationBudgetQueryKey, automationCostsApi, automationUsageQueryKey } from '../../../automationCostsApi';
import type { AutomationBudget, AutomationUsage } from '../../../types';
import { Button } from '../../ui/Button';
import { Card, CardContent, CardHeader } from '../../ui/Card';
import { Input } from '../../ui/Input';
import { useTriggerDefinitions } from './triggerDefinitionQueries';
import { formatCost, formatTokens } from './triggerPresentation';

const RANGES = [7, 30, 90] as const;

const LimitsForm: React.FC<{ budget: AutomationBudget }> = ({ budget }) => {
  const queryClient = useQueryClient();
  const [daily, setDaily] = useState(String(budget.daily_tokens));
  const [each, setEach] = useState(String(budget.per_automation_daily_tokens));
  const save = useMutation({
    mutationFn: () =>
      automationCostsApi.setBudget({
        daily_tokens: Math.max(0, Math.floor(Number(daily) || 0)),
        per_automation_daily_tokens: Math.max(0, Math.floor(Number(each) || 0)),
      }),
    onSuccess: (response) => queryClient.setQueryData(automationBudgetQueryKey, response.data),
  });
  const unchanged = Number(daily) === budget.daily_tokens && Number(each) === budget.per_automation_daily_tokens;
  return (
    <form
      className="grid items-end gap-3 md:grid-cols-[1fr_1fr_auto]"
      onSubmit={(event) => {
        event.preventDefault();
        save.mutate();
      }}
    >
      <Input
        label="All automations, tokens per day"
        help="When unattended work has used this many tokens on a day, further runs of that day are skipped and you are told once. 0 means no limit. Runs you start yourself always run."
        type="number"
        min={0}
        step={1000}
        value={daily}
        onChange={(event) => setDaily(event.target.value)}
      />
      <Input
        label="Each automation, tokens per day"
        help="The same limit for every single automation. 0 means no limit."
        type="number"
        min={0}
        step={1000}
        value={each}
        onChange={(event) => setEach(event.target.value)}
      />
      <Button type="submit" disabled={unchanged || save.isPending}>
        {save.isPending ? 'Saving…' : 'Save limits'}
      </Button>
      {save.isError && <p role="alert" className="text-sm text-red-600 md:col-span-3">The limits could not be saved.</p>}
    </form>
  );
};

const UsageTable: React.FC<{ rows: AutomationUsage[]; names: Map<number, string> }> = ({ rows, names }) => (
  <table className="w-full text-sm" aria-label="Usage by automation">
    <thead>
      <tr className="text-left text-gray-400">
        <th>Automation</th>
        <th className="text-right">Runs</th>
        <th className="text-right">Runs with writing tools</th>
        <th className="text-right">Tokens</th>
        <th className="text-right">Cost</th>
      </tr>
    </thead>
    <tbody>
      {rows.map((row) => (
        <tr key={row.definition_id} data-testid="automation-usage-row">
          <td>{names.get(row.definition_id) ?? 'Deleted automation'}</td>
          <td className="text-right tabular-nums">{row.runs}</td>
          <td className="text-right tabular-nums">{row.changed_runs}</td>
          <td className="text-right tabular-nums">{formatTokens(row.input_tokens + row.output_tokens)}</td>
          <td className="text-right tabular-nums">{formatCost(row.estimated_cost) ?? 'No price set'}</td>
        </tr>
      ))}
    </tbody>
  </table>
);

/** What automations used, and the daily limits for unattended work. */
export const AutomationCosts: React.FC = () => {
  const [days, setDays] = useState<(typeof RANGES)[number]>(30);
  const budget = useQuery({
    queryKey: automationBudgetQueryKey,
    queryFn: async () => (await automationCostsApi.budget()).data,
  });
  const usage = useQuery({
    queryKey: automationUsageQueryKey(days),
    queryFn: async () => (await automationCostsApi.usage(days)).data,
  });
  const { data: definitions } = useTriggerDefinitions();
  const names = new Map((definitions ?? []).map((definition) => [definition.id, definition.name]));
  const rows = [...(usage.data ?? [])].sort((a, b) => b.input_tokens + b.output_tokens - (a.input_tokens + a.output_tokens));
  const limit = budget.data?.daily_tokens ?? 0;
  return (
    <Card data-testid="automation-costs">
      <CardHeader className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="flex items-center gap-2 font-bold">
          <Coins size={18} aria-hidden="true" /> Cost and limits
        </h3>
        <div className="flex gap-1" role="group" aria-label="Range">
          {RANGES.map((range) => (
            <Button key={range} size="sm" variant={range === days ? 'primary' : 'ghost'} aria-pressed={range === days} onClick={() => setDays(range)}>
              {range} days
            </Button>
          ))}
        </div>
      </CardHeader>
      <CardContent className="space-y-4">
        {budget.isError && <p role="alert" className="text-sm text-red-600">The limits could not be loaded.</p>}
        {budget.data && (
          <>
            <p className="text-sm text-gray-600 dark:text-gray-300" data-testid="automation-used-today">
              Used today: {formatTokens(budget.data.used_today)} tokens
              {limit > 0 ? ` of ${formatTokens(limit)}` : ''}. Days follow UTC.
            </p>
            <LimitsForm key={`${budget.data.daily_tokens}-${budget.data.per_automation_daily_tokens}`} budget={budget.data} />
          </>
        )}
        {usage.isError && <p role="alert" className="text-sm text-red-600">The usage could not be loaded.</p>}
        {usage.data && rows.length === 0 && <p className="text-sm text-gray-500">No automation ran in the last {days} days.</p>}
        {rows.length > 0 && <UsageTable rows={rows} names={names} />}
      </CardContent>
    </Card>
  );
};
