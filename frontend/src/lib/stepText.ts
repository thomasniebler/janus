import type { PlanStepRecord } from './planSteps';

/** Tools that go with an answer (as `ANSWER_TOOL_NAMES` in the backend's `plan_step_events.py`): the text before them is no note. */
const ANSWER_TOOLS: readonly string[] = ['render_ui', 'finish_thread'];

/** Longer text between two tool calls is an answer of its own and stays in full strength. */
const MAX_NOTE_LENGTH = 400;

/** One stretch of a reply: a short note Janus wrote before a tool call, or text to read. */
export interface ReplyPart {
  kind: 'note' | 'text';
  text: string;
}

/**
 * `stepEnds` (where in `content` each note before a tool call ends) after `step` changed;
 * the live counterpart of the stored `step_ends`.
 */
export const noteStepEnd = (stepEnds: number[] | undefined, content: string, step: PlanStepRecord): number[] | undefined => {
  if (step.status !== 'pending' && step.status !== 'running') return stepEnds;
  if (step.tool_names.length > 0 && step.tool_names.every((name) => ANSWER_TOOLS.includes(name))) return stepEnds;
  if (!content.slice(stepEnds?.[stepEnds.length - 1] ?? 0).trim()) return stepEnds;
  return [...(stepEnds ?? []), content.length];
};

/** Only whole blank lines: the indentation of the first line can make it a Markdown code block. */
const BLANK_LINES_BEFORE = /^(?:[ \t]*\r?\n)+/;

const isNote = (text: string): boolean => text.length <= MAX_NOTE_LENGTH && !/\n\s*\n/.test(text);

/**
 * The parts of a reply in order. What was written last is always `text`, so the newest line of a
 * running reply reads in full strength until the next one arrives, and a reply is never all notes.
 */
export const splitReply = (content: string, stepEnds: readonly number[] | null | undefined): ReplyPart[] => {
  if (!stepEnds?.length) return [{ kind: 'text', text: content }];
  const parts = [...stepEnds, content.length]
    .map((end, index) => content.slice(index === 0 ? 0 : stepEnds[index - 1], end).replace(BLANK_LINES_BEFORE, '').trimEnd())
    .filter(Boolean);
  return parts.map((text, index) => ({ kind: index < parts.length - 1 && isNote(text) ? 'note' : 'text', text }));
};
