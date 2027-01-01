import { z } from 'zod';
import api from '../api';
import type { ToolCallPhase } from '../types';
import { parseResponse } from './apiValidation';
import type { Parsed } from './apiValidation';
import { runtimeTaskUrl, type RuntimeTaskRef } from './runtimeTasks';

/** What a run said and did, kept while it works. Mirrors `RunTranscript` in `src/janus/schemas/runtime_tasks.py`. */

/** One line: a text Janus wrote, or a tool call with its answer. */
export interface RunTranscriptEntry {
  id: number;
  step_id: string;
  /** 1 for the first try of the step; a retried run starts over. */
  attempt: number;
  kind: 'text' | 'tool';
  /** Untrusted text: always rendered as plain text. */
  text: string | null;
  tool_name: string | null;
  phase: ToolCallPhase | null;
  args?: unknown;
  args_truncated: boolean;
  result_preview: string | null;
  result_truncated: boolean;
  duration_ms: number | null;
  created_at: string;
}

export interface RunTranscript {
  entries: RunTranscriptEntry[];
}

const runTranscriptSchema = z.looseObject({
  entries: z.array(
    z.looseObject({
      id: z.number().int(),
      step_id: z.string(),
      attempt: z.number().int(),
      kind: z.enum(['text', 'tool']),
      text: z.string().nullable(),
      tool_name: z.string().nullable(),
      phase: z.enum(['start', 'end', 'error', 'blocked']).nullable(),
      args: z.unknown(),
      args_truncated: z.boolean(),
      result_preview: z.string().nullable(),
      result_truncated: z.boolean(),
      duration_ms: z.number().int().nullable(),
      created_at: z.string(),
    })
  ),
});

export const runTranscriptApi = {
  get: (ref: RuntimeTaskRef): Parsed<RunTranscript> =>
    parseResponse(runTranscriptSchema)(api.get(`${runtimeTaskUrl(ref)}/transcript`)),
};

export const runTranscriptQueryKey = (ref: RuntimeTaskRef) => ['run-transcript', ref.kind, ref.ref_id] as const;
