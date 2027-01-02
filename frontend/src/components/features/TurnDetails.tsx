import React, { useCallback, useContext, useId, useRef, useState } from 'react';
import { Info } from 'lucide-react';

import { useChatSession, type ToolSelectionEvent } from '../../contexts/chatSession';
import { useDismiss } from '../../hooks/useDismiss';
import { buildTimeline } from '../../lib/planSteps';
import { ToolsetSelectionNote } from './ToolsetSelectionNote';
import { TurnSources } from './TurnSources';
import { TurnTimelineView } from './TurnTimeline';
import { summarizeTurn, TurnTimelineDockContext } from './turnTimelineDock';

const POPOVER_CLASS = [
  'absolute right-0 top-full z-30 mt-1 max-h-[min(24rem,60dvh)] w-full max-w-md space-y-3 overflow-y-auto rounded-xl border border-gray-200 bg-white p-3 text-left text-xs text-gray-600 shadow-2xl dark:border-gray-700 dark:bg-gray-900 dark:text-gray-300',
  'uiv2:rounded-none uiv2:border-v2-border-bright uiv2:bg-v2-bg uiv4:rounded-[22px] uiv4:border-v4-bg uiv4:bg-[#fffaf0] uiv4:text-v4-ink',
].join(' ');

const DeniedTools: React.FC<{ denied: ToolSelectionEvent['denied'] }> = ({ denied }) =>
  denied.length === 0 ? null : (
    <p className="break-words">
      <span className="font-medium">Tools unavailable this turn:</span>{' '}
      {denied.map((denial) => `${denial.tool_id} (${denial.reason.replace(/_/g, ' ')})`).join(', ')}
    </p>
  );

/** What there is to tell about the latest reply; `null` while there is nothing. */
const useTurn = () => {
  const { messages, isChatting, toolSelection } = useChatSession();
  const isDocked = useContext(TurnTimelineDockContext);
  const last = [...messages].reverse().find((message) => message.role === 'assistant');
  const calls = last?.toolCalls;
  const steps = (!isDocked && last?.planSteps) || [];
  const toolset = toolSelection?.toolset;
  const denied = toolSelection?.denied ?? [];
  const sources = toolSelection?.sources ?? [];
  if (!toolset?.narrowed && [steps, denied, sources].every((list) => list.length === 0)) return null;
  const timeline = buildTimeline(steps, calls).steps;
  return {
    steps,
    calls,
    isChatting,
    summary: steps.length > 0 ? summarizeTurn(timeline, isChatting) : 'tools',
    hasFailed: timeline.some((entry) => entry.status === 'failed'),
    toolset,
    denied,
    sources,
  };
};

/**
 * How Janus worked on the latest reply, behind one small button: the turn's steps (unless the shell's
 * sidebar shows them), the tools it picked and why, the tools it could not use, and the facts and finished
 * work it looked up. Renders nothing
 * while there is nothing to tell. The popover hangs from the nearest positioned ancestor, over the
 * transcript, so opening it never moves the chat.
 */
export const TurnDetails: React.FC = () => {
  const turn = useTurn();
  const [isOpen, setIsOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);
  const popoverId = useId();
  useDismiss(rootRef, isOpen, useCallback(() => setIsOpen(false), []));

  if (!turn) return null;
  const { steps, calls, isChatting, summary, hasFailed, toolset, denied, sources } = turn;

  return (
    <div ref={rootRef}>
      <button
        type="button"
        aria-expanded={isOpen}
        aria-controls={isOpen ? popoverId : undefined}
        aria-label={`This turn: ${summary}`}
        title="How Janus worked on this reply"
        onClick={() => setIsOpen((open) => !open)}
        className="relative flex h-10 w-10 items-center justify-center rounded-full text-gray-400 transition-colors hover:bg-gray-500/10 hover:text-gray-600 dark:hover:text-gray-200 uiv4:text-v4-ink-muted"
      >
        <Info size={17} aria-hidden="true" />
        {hasFailed && <span aria-hidden="true" data-testid="turn-failed-dot" className="absolute right-2 top-2 h-2 w-2 rounded-full bg-red-500" />}
      </button>
      {steps.length > 0 && !isOpen && (
        <span className="sr-only" role="status" aria-live="polite">
          {`Turn timeline: ${summary}`}
        </span>
      )}
      {isOpen && (
        <div id={popoverId} role="region" aria-label="About this turn" className={POPOVER_CLASS}>
          {steps.length > 0 && <TurnTimelineView steps={steps} calls={calls} isChatting={isChatting} isFramed={false} />}
          <ToolsetSelectionNote toolset={toolset} />
          <DeniedTools denied={denied} />
          <TurnSources sources={sources} />
        </div>
      )}
    </div>
  );
};
