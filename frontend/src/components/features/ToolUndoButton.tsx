import React, { useState } from 'react';
import { Undo2 } from 'lucide-react';
import { toolUndoApi } from '../../toolUndoApi';

type Phase = 'idle' | 'sending' | 'undone' | 'failed';

const reason = (error: unknown): string => {
  const response = (error as { response?: { status?: number; data?: { detail?: unknown } } })?.response;
  if (response?.status === 410) return 'This can no longer be undone.';
  return typeof response?.data?.detail === 'string' ? response.data.detail : 'Undo did not work.';
};

/**
 * Takes back what a chat tool call did (task created, event changed, mail filed, fact remembered), for ten minutes
 * after the call. It keeps its own state, so the tool line shows "undone" until the page is loaded again.
 */
export const ToolUndoButton: React.FC<{ callId: string; name: string }> = ({ callId, name }) => {
  const [phase, setPhase] = useState<Phase>('idle');
  const [message, setMessage] = useState('');
  if (phase === 'undone') {
    return (
      <span className="text-[10px] text-gray-400" data-testid="tool-undone">
        undone
      </span>
    );
  }
  const undo = async () => {
    setPhase('sending');
    try {
      await toolUndoApi.undo(callId);
      setPhase('undone');
    } catch (error) {
      setMessage(reason(error));
      setPhase('failed');
    }
  };
  return (
    <>
      <button
        type="button"
        onClick={undo}
        disabled={phase === 'sending'}
        aria-label={`Undo ${name}`}
        className="inline-flex items-center gap-0.5 rounded-full border border-gray-300 px-1.5 py-0.5 text-[10px] text-gray-600 hover:bg-gray-100 disabled:opacity-60 dark:border-gray-600 dark:text-gray-300 dark:hover:bg-gray-800"
      >
        <Undo2 size={10} aria-hidden="true" />
        {phase === 'sending' ? 'Undoing…' : 'Undo'}
      </button>
      {phase === 'failed' && (
        <span role="alert" className="text-[10px] text-red-600 dark:text-red-300">
          {message}
        </span>
      )}
    </>
  );
};
