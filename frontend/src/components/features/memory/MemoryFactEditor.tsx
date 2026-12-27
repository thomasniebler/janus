import React, { useId, useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';

import { memoryApi } from '../../../api';
import type { AgentMemoryCategory, AgentMemoryFact } from '../../../types';
import { Button } from '../../ui/Button';
import { Input, Select } from '../../ui/Input';
import { FACT_GROUPS, FACT_TEXTAREA_CLASS } from './factGroups';

const errorMessage = (error: unknown): string => {
  const detail = (error as { response?: { data?: { detail?: unknown } } } | null)?.response?.data?.detail;
  return typeof detail === 'string' && detail ? detail : 'Could not save the memory fact.';
};

/** Inline editor for one fact's summary, detail and category (JAN-224). */
export const MemoryFactEditor: React.FC<{ fact: AgentMemoryFact; onDone: () => void }> = ({ fact, onDone }) => {
  const queryClient = useQueryClient();
  const detailId = useId();
  const [summary, setSummary] = useState(fact.summary);
  const [detail, setDetail] = useState(fact.detail ?? '');
  const [category, setCategory] = useState<AgentMemoryCategory | ''>(fact.category ?? '');
  const updateMutation = useMutation({
    mutationFn: () => memoryApi.update(fact.id, { summary, detail, ...(category ? { category } : {}) }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['memory-facts'] });
      onDone();
    },
  });

  return (
    <form
      className="space-y-3"
      aria-label={`Edit memory fact "${fact.summary}"`}
      onSubmit={(event) => {
        event.preventDefault();
        updateMutation.mutate();
      }}
    >
      <Input label="Summary" value={summary} onChange={(event) => setSummary(event.target.value)} />
      <div className="space-y-1">
        <label htmlFor={detailId} className="block text-sm font-medium text-gray-700 dark:text-gray-300">
          Detail
        </label>
        <textarea
          id={detailId}
          value={detail}
          onChange={(event) => setDetail(event.target.value)}
          rows={3}
          className={FACT_TEXTAREA_CLASS}
        />
      </div>
      <Select label="About" value={category} onChange={(event) => setCategory(event.target.value as AgentMemoryCategory | '')}>
        {!fact.category && <option value="">Let Janus sort it</option>}
        {FACT_GROUPS.map((group) => (
          <option key={group.category} value={group.category}>{group.label}</option>
        ))}
      </Select>
      {updateMutation.isError && (
        <p role="alert" className="text-sm text-red-600 dark:text-red-400">
          {errorMessage(updateMutation.error)}
        </p>
      )}
      <div className="flex justify-end gap-2">
        <Button type="button" variant="ghost" size="sm" onClick={onDone}>
          Cancel
        </Button>
        <Button type="submit" size="sm" isLoading={updateMutation.isPending} disabled={!summary.trim()}>
          Save changes
        </Button>
      </div>
    </form>
  );
};
