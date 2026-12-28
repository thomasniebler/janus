import React from 'react';
import type { A2AShareableTool, AnswerTier } from '../../types';
import { isShown } from './toolPolicyShared';

/** Answer tiers, lowest first, as the owner chooses them. */
const TIER_OPTIONS: { value: AnswerTier; label: string; hint: string }[] = [
  { value: 'none', label: 'Nothing automatic', hint: 'You approve every answer, even "I have context".' },
  { value: 'existence', label: 'Whether I have context', hint: 'A yes or no goes out automatically.' },
  { value: 'pointer', label: 'Context and where to look', hint: 'Plus one short line, such as "mail threads from October". Good for colleagues.' },
  { value: 'full', label: 'Full answers', hint: 'Everything goes out without asking. Only for your own instances.' },
];

/** How much goes out before the owner approves. */
export const TierSelect: React.FC<{ id: string; value: AnswerTier; onChange: (tier: AnswerTier) => void; disabled?: boolean }> = ({ id, value, onChange, disabled }) => (
  <div className="space-y-1.5">
    <label htmlFor={id} className="ml-1 text-xs font-bold uppercase tracking-wider text-gray-400 dark:text-gray-500">Sent without asking you</label>
    <select
      id={id}
      value={value}
      disabled={disabled}
      onChange={(event) => onChange(event.target.value as AnswerTier)}
      className="block w-full rounded-xl border border-gray-200 bg-gray-50 px-4 py-2.5 text-sm outline-none focus:border-primary focus:ring-2 focus:ring-primary/20 dark:border-gray-700 dark:bg-dark-bg"
    >
      {TIER_OPTIONS.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}
    </select>
    <p className="ml-1 text-xs text-gray-400">{TIER_OPTIONS.find((option) => option.value === value)?.hint}</p>
  </div>
);

/** What the other side may read; nothing ticked refuses every question. */
export const ToolPicker: React.FC<{ tools: A2AShareableTool[]; selected: string[]; onChange: (ids: string[]) => void; legend: string }> = ({ tools, selected, onChange, legend }) => (
  <fieldset className="space-y-2">
    <legend className="ml-1 text-xs font-bold uppercase tracking-wider text-gray-400 dark:text-gray-500">{legend}</legend>
    <div className="grid gap-2 sm:grid-cols-2">
      {tools.filter((tool) => isShown(tool, selected)).map((tool) => (
        <label key={tool.id} className="flex items-center gap-2 rounded-lg bg-black/10 px-3 py-2 text-sm">
          <input
            type="checkbox"
            checked={selected.includes(tool.id)}
            onChange={(event) => onChange(event.target.checked ? [...selected, tool.id] : selected.filter((id) => id !== tool.id))}
          />
          <span className="min-w-0">{tool.name}<span className="block text-xs text-gray-500">{tool.id}</span></span>
        </label>
      ))}
    </div>
    {selected.length === 0 && <p className="ml-1 text-xs text-amber-400">Nothing shared: every question from this peer is refused.</p>}
  </fieldset>
);
