import React from 'react';

import type { StatsSummary } from '../../../types';
import { Card, CardContent, CardHeader } from '../../ui/Card';
import { formatCost, formatTokens as tokens } from '../triggers/triggerPresentation';
import { DailyBarChart, type DailySeries } from './DailyBarChart';
import { StatTile } from './StatTile';

type Usage = StatsSummary['llm'];

const SERIES: DailySeries<'input_tokens' | 'output_tokens'>[] = [
  { key: 'input_tokens', label: 'Input tokens', color: 'var(--viz-1)' },
  { key: 'output_tokens', label: 'Output tokens', color: 'var(--viz-2)' },
];

const COST_SERIES: DailySeries<'cost'>[] = [{ key: 'cost', label: 'US dollars', color: 'var(--viz-3)' }];

const SURFACE_LABELS: Record<string, string> = {
  chat: 'Chat',
  trigger: 'Automation runs',
  delegated: 'Background steps',
  other: 'Other (mail, extraction, ...)',
};

/** The estimated cost of the range and of one morning briefing; a cost needs a configured price. */
const CostTiles: React.FC<{ usage: Usage; days: number }> = ({ usage, days }) => {
  const cost = formatCost(usage.estimated_cost);
  const briefing = usage.briefing;
  const briefingTokens = briefing?.runs ? `${tokens(briefing.average_tokens)} tokens` : null;
  return (
    <>
      <StatTile
        label="Estimated cost"
        value={cost ?? 'No price set'}
        detail={cost ? `In ${days} days, at the prices in JANUS_LLM_PRICES.` : 'Set JANUS_LLM_PRICES for every model in use to see a cost.'}
      />
      <StatTile
        label="Per morning briefing"
        value={briefingTokens ? (formatCost(briefing?.average_cost) ?? briefingTokens) : 'No runs yet'}
        detail={briefing?.runs ? `${briefingTokens} on average over ${briefing.runs} run${briefing.runs === 1 ? '' : 's'}.` : undefined}
      />
    </>
  );
};

/** How many model calls and tokens Janus used and what they cost, by surface and model (JAN-408). */
export const LlmUsageCard: React.FC<{ usage: Usage; days: number }> = ({ usage, days }) => (
  <Card>
    <CardHeader>
      <h3 className="font-bold">LLM usage</h3>
    </CardHeader>
    <CardContent className="space-y-4">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-3">
        <StatTile label="Model calls" value={usage.totals.calls} />
        <StatTile
          label="Input tokens"
          value={tokens(usage.totals.input_tokens)}
          detail={usage.totals.cached_input_tokens > 0 ? `${tokens(usage.totals.cached_input_tokens)} read from the prompt cache.` : undefined}
        />
        <StatTile label="Output tokens" value={tokens(usage.totals.output_tokens)} />
        <StatTile
          label="Calls without token counts"
          value={usage.totals.unreported_calls}
          detail="Some streamed answers report no usage."
        />
        <CostTiles usage={usage} days={days} />
      </div>
      {usage.per_day.some((day) => day.estimated_cost) && (
        <DailyBarChart
          title="Estimated cost per day"
          data={usage.per_day.map((day) => ({ date: day.date, cost: day.estimated_cost ?? 0 }))}
          series={COST_SERIES}
          summary={`${formatCost(usage.estimated_cost) ?? 'An unknown amount'} in ${days} days (US dollars, days follow UTC).`}
          height={100}
        />
      )}
      <DailyBarChart
        title="Tokens per day"
        data={usage.per_day}
        series={SERIES}
        summary={`${tokens(usage.totals.input_tokens + usage.totals.output_tokens)} tokens in ${days} days (days follow UTC).`}
        height={120}
      />
      {usage.by_surface.length > 0 && (
        <div className="grid gap-3 md:grid-cols-2">
          <table className="w-full text-sm" aria-label="Usage by surface">
            <thead><tr className="text-left text-gray-400"><th>Surface</th><th className="text-right">Calls</th><th className="text-right">Tokens</th></tr></thead>
            <tbody>
              {usage.by_surface.map((row) => (
                <tr key={row.surface}><td>{SURFACE_LABELS[row.surface] ?? row.surface}</td><td className="text-right">{row.calls}</td><td className="text-right">{tokens(row.input_tokens + row.output_tokens)}</td></tr>
              ))}
            </tbody>
          </table>
          <table className="w-full text-sm" aria-label="Usage by model">
            <thead><tr className="text-left text-gray-400"><th>Model</th><th className="text-right">Calls</th><th className="text-right">Tokens</th></tr></thead>
            <tbody>
              {usage.by_model.map((row) => (
                <tr key={row.model}><td className="break-all">{row.model}</td><td className="text-right">{row.calls}</td><td className="text-right">{tokens(row.input_tokens + row.output_tokens)}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </CardContent>
  </Card>
);
