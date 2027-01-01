import React from 'react';
import { useQuery } from '@tanstack/react-query';
import { Loader2 } from 'lucide-react';

import { runTranscriptApi, runTranscriptQueryKey, type RunTranscriptEntry } from '../../../lib/runTranscript';
import { isActiveTask, taskRef, type RuntimeTaskDetail } from '../../../lib/runtimeTasks';
import type { ToolCallRecord } from '../../../types';
import { ToolCallInspector } from '../ToolCallInspector';

/** The lines of one try of one step. */
interface Attempt {
  key: string;
  stepId: string;
  number: number;
  entries: RunTranscriptEntry[];
}

const groupAttempts = (entries: RunTranscriptEntry[]): Attempt[] =>
  entries.reduce<Attempt[]>((attempts, entry) => {
    const last = attempts[attempts.length - 1];
    if (last?.stepId === entry.step_id && last.number === entry.attempt) last.entries.push(entry);
    else attempts.push({ key: `${entry.step_id}:${entry.attempt}`, stepId: entry.step_id, number: entry.attempt, entries: [entry] });
    return attempts;
  }, []);

/** `canStillFinish` is false once the run is over: a call without an answer then never gets one. */
const toToolCall = (entry: RunTranscriptEntry, canStillFinish: boolean): ToolCallRecord => {
  const isCutOff = entry.phase === 'start' && !canStillFinish;
  return {
    call_id: String(entry.id),
    tool_id: null,
    tool_name: entry.tool_name ?? '',
    phase: isCutOff ? 'error' : (entry.phase ?? 'end'),
    args: entry.args ?? null,
    args_truncated: entry.args_truncated,
    result_preview: isCutOff ? 'The run ended before this call answered.' : entry.result_preview,
    result_truncated: entry.result_truncated,
    duration_ms: entry.duration_ms,
  };
};

const Lines: React.FC<{ attempt: Attempt; isLive: boolean; isThinking?: boolean }> = ({ attempt, isLive, isThinking = false }) => (
  <ol aria-label="Transcript" className="ml-1 space-y-3 border-l border-current/20 pl-4">
    {attempt.entries.map((entry) => (
      <li key={entry.id} className="relative" data-testid="transcript-entry">
        {entry.kind === 'text' ? (
          <>
            <span aria-hidden="true" className="absolute -left-[1.2rem] top-[0.4rem] h-1.5 w-1.5 rounded-full bg-current opacity-60" />
            {/* Untrusted model text: plain text only, never markdown or HTML. */}
            <p className="whitespace-pre-wrap break-words text-sm">{entry.text}</p>
          </>
        ) : (
          <ToolCallInspector calls={[toToolCall(entry, isLive)]} />
        )}
      </li>
    ))}
    {isThinking && <Thinking />}
  </ol>
);

const Thinking: React.FC = () => (
  <li className="flex items-center gap-1.5 text-sm text-gray-500 dark:text-gray-400">
    <Loader2 size={14} aria-hidden className="animate-spin" /> Janus is thinking…
  </li>
);

/** What one run said and did, line by line; it grows while the run works. */
export const RunTranscript: React.FC<{ task: RuntimeTaskDetail }> = ({ task }) => {
  const ref = taskRef(task);
  const isRunning = task.status === 'running';
  const { data, isError } = useQuery({
    queryKey: runTranscriptQueryKey(ref),
    queryFn: async () => (await runTranscriptApi.get(ref)).data,
    // `/ws/changes` announces every line; this covers a socket that is down.
    refetchInterval: isActiveTask(task) ? 5000 : false,
    // Mounted anew when the run is over (`TaskDetail`): its last lines may be newer than the last read.
    refetchOnMount: 'always',
  });
  if (isError && !data) return <p role="alert" className="text-sm text-red-500">Could not load the transcript.</p>;

  const attempts = groupAttempts(data?.entries ?? []);
  if (attempts.length === 0 && !(isRunning && data)) return null;
  const last = attempts[attempts.length - 1];
  const isCalling = last?.entries[last.entries.length - 1].phase === 'start';

  return (
    <section className="space-y-3" data-testid="run-transcript">
      <h3 className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-gray-400 dark:text-gray-500">
        Transcript
        {isRunning && (
          <span className="inline-flex items-center gap-1 text-primary">
            <span aria-hidden="true" className="h-1.5 w-1.5 animate-pulse rounded-full bg-current" /> Live
          </span>
        )}
      </h3>
      {attempts.map((attempt) => {
        const isLast = attempt === last;
        if (attempts.some((other) => other.stepId === attempt.stepId && other.number > attempt.number)) {
          return (
            <details key={attempt.key}>
              <summary className="cursor-pointer text-xs font-medium text-primary">Attempt {attempt.number}, which did not finish</summary>
              <div className="mt-2"><Lines attempt={attempt} isLive={false} /></div>
            </details>
          );
        }
        return <Lines key={attempt.key} attempt={attempt} isLive={isLast && isRunning} isThinking={isLast && isRunning && !isCalling} />;
      })}
      {attempts.length === 0 && <ol aria-label="Transcript"><Thinking /></ol>}
    </section>
  );
};
