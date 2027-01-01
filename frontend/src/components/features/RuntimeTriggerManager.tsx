import React, { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { runtimeTriggerApi } from '../../api';
import type { RuntimeTriggerWorkerStatus } from '../../types';
import { SuggestedAutomations } from './triggers/SuggestedAutomations';
import { AutomationCosts } from './triggers/AutomationCosts';
import { AutomationTemplates } from './triggers/AutomationTemplates';
import { TriggerDefinitionManager } from './triggers/TriggerDefinitionManager';
import { WebhookManager } from './triggers/WebhookManager';
import { TriggerRunHistory } from './triggers/TriggerRunHistory';

const runtimeTriggerWorkerQueryKey = ['runtime-trigger-worker'] as const;

/** Shows the backend's real worker state so queued triggers are never silently stuck. */
const WorkerStatusBanner: React.FC<{ status?: RuntimeTriggerWorkerStatus; isError: boolean }> = ({ status, isError }) => {
  if (isError) {
    return (
      <div role="status" data-worker-state="unknown" className="rounded-xl border border-gray-300 bg-gray-50 px-4 py-3 text-sm text-gray-600 dark:border-gray-700 dark:bg-gray-900/40 dark:text-gray-300">
        Could not load the automation worker status.
      </div>
    );
  }
  if (!status) return null;
  if (status.running) {
    return (
      <div role="status" data-worker-state="running" className="rounded-xl border border-green-800 bg-green-900/20 px-4 py-3 text-sm text-green-300">
        The automation worker is running. Queued runs start by themselves.
      </div>
    );
  }
  if (status.enabled) {
    return (
      <div role="status" data-worker-state="stopped" className="rounded-xl border border-amber-700 bg-amber-900/20 px-4 py-3 text-sm text-amber-300">
        The automation worker is enabled but not running in this server process, so new runs will stay queued. Check the server logs.
      </div>
    );
  }
  return (
    <div role="status" data-worker-state="disabled" className="rounded-xl border border-amber-700 bg-amber-900/20 px-4 py-3 text-sm text-amber-300">
      The automation worker is disabled by configuration, so runs stay queued and never start. Set <code>runtime_trigger_worker_enabled = true</code> (or <code>JANUS_RUNTIME_TRIGGER_WORKER_ENABLED=true</code>) and restart Janus to execute them.
    </div>
  );
};

export const RuntimeTriggerManager: React.FC = () => {
  const [highlightedDefinitionId, setHighlightedDefinitionId] = useState<number | null>(null);
  const { data: workerStatus, isError: isWorkerStatusError } = useQuery({
    queryKey: runtimeTriggerWorkerQueryKey,
    queryFn: async () => (await runtimeTriggerApi.workerStatus()).data,
    refetchInterval: 15000,
  });
  return (
    <div className="space-y-4 md:space-y-6">
      <WorkerStatusBanner status={workerStatus} isError={isWorkerStatusError} />

      <SuggestedAutomations />

      <AutomationTemplates />

      <TriggerDefinitionManager highlightedId={highlightedDefinitionId} />

      <AutomationCosts />

      <WebhookManager />

      <TriggerRunHistory onSelectDefinition={setHighlightedDefinitionId} />
    </div>
  );
};
