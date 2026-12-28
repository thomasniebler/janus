import React, { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Activity } from 'lucide-react';
import { Link } from 'react-router-dom';
import { runtimeTriggerApi } from '../../api';
import type { RuntimeTriggerWorkerStatus } from '../../types';
import { HelpTip } from '../ui/HelpTip';
import { SuggestedAutomations } from './triggers/SuggestedAutomations';
import { TriggerDefinitionManager } from './triggers/TriggerDefinitionManager';
import { WebhookManager } from './triggers/WebhookManager';
import { TriggerRunHistory } from './triggers/TriggerRunHistory';

const runtimeTriggerWorkerQueryKey = ['runtime-trigger-worker'] as const;

/** Shows the backend's real worker state so queued triggers are never silently stuck. */
const WorkerStatusBanner: React.FC<{ status?: RuntimeTriggerWorkerStatus; isError: boolean }> = ({ status, isError }) => {
  if (isError) {
    return (
      <div role="status" data-worker-state="unknown" className="rounded-xl border border-gray-300 bg-gray-50 px-4 py-3 text-sm text-gray-600 dark:border-gray-700 dark:bg-gray-900/40 dark:text-gray-300">
        Could not load the trigger worker status.
      </div>
    );
  }
  if (!status) return null;
  if (status.running) {
    return (
      <div role="status" data-worker-state="running" className="rounded-xl border border-green-800 bg-green-900/20 px-4 py-3 text-sm text-green-300">
        Trigger worker is running. Queued triggers are executed automatically.
      </div>
    );
  }
  if (status.enabled) {
    return (
      <div role="status" data-worker-state="stopped" className="rounded-xl border border-amber-700 bg-amber-900/20 px-4 py-3 text-sm text-amber-300">
        Trigger worker is enabled but not running in this server process, so new triggers will stay queued. Check the server logs.
      </div>
    );
  }
  return (
    <div role="status" data-worker-state="disabled" className="rounded-xl border border-amber-700 bg-amber-900/20 px-4 py-3 text-sm text-amber-300">
      Trigger worker is disabled by configuration, so triggers stay queued and never run. Set <code>runtime_trigger_worker_enabled = true</code> (or <code>JANUS_RUNTIME_TRIGGER_WORKER_ENABLED=true</code>) and restart Janus to execute them.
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
      <div>
        <div className="flex items-center gap-1">
          <h2 className="text-xl font-bold flex items-center gap-2"><Activity size={22} className="text-primary" /> Triggers</h2>
          <HelpTip label="Triggers">
            Everything Janus does outside chat is a trigger: the briefing, the digest, mail processing and your own automations.{' '}
            <Link to="/docs/runtime-triggers">Read the documentation</Link>
          </HelpTip>
        </div>
      </div>

      <WorkerStatusBanner status={workerStatus} isError={isWorkerStatusError} />


      <SuggestedAutomations />

      <TriggerDefinitionManager highlightedId={highlightedDefinitionId} />

      <WebhookManager />

      <TriggerRunHistory onSelectDefinition={setHighlightedDefinitionId} />
    </div>
  );
};
