import React, { useState } from 'react';
import { RotateCcw } from 'lucide-react';
import { runRetryApi } from '../../../runRetryApi';
import type { RuntimeTrigger } from '../../../types';

type Phase = 'idle' | 'sending' | 'queued' | 'refused';

const refusal = (error: unknown): string => {
  const detail = (error as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
  return typeof detail === 'string' ? detail : 'The run could not be queued again.';
};

/**
 * Queues a run that was given up on once more. Shown only for such a run.
 *
 * It keeps its own state instead of a query mutation, so the run lists can show it wherever they are rendered;
 * the lists refresh themselves and then show the run as queued.
 */
export const RunRetryButton: React.FC<{ trigger: Pick<RuntimeTrigger, 'trigger_id' | 'status'>; onRetried?: () => void }> = ({
  trigger,
  onRetried,
}) => {
  const [phase, setPhase] = useState<Phase>('idle');
  const [message, setMessage] = useState('');
  if (trigger.status !== 'exhausted') return null;
  if (phase === 'queued') return <span data-testid="run-retry-queued">Queued again.</span>;
  const retry = async () => {
    setPhase('sending');
    try {
      await runRetryApi.retry(trigger.trigger_id);
      setPhase('queued');
      onRetried?.();
    } catch (error) {
      setMessage(refusal(error));
      setPhase('refused');
    }
  };
  return (
    <span className="inline-flex items-center gap-2">
      {phase === 'refused' && (
        <span role="alert" className="text-red-600 dark:text-red-300">
          {message}
        </span>
      )}
      <button
        type="button"
        data-testid="run-retry-button"
        title="Runs this once more from the start. Tools the earlier attempts ran can run again."
        className="inline-flex items-center gap-1 font-medium text-primary hover:underline disabled:opacity-60"
        disabled={phase === 'sending'}
        onClick={retry}
      >
        <RotateCcw size={12} aria-hidden /> {phase === 'sending' ? 'Queueing…' : 'Try again'}
      </button>
    </span>
  );
};
