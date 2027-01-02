import { useEffect, useRef, useState } from 'react';
import { parseServerDate } from '../lib/serverTime';
import { toolUndoApi, UNDOABLE_TOOLS } from '../toolUndoApi';
import type { ToolCallRecord } from '../types';

/** Call id to the time (ms) until which the call can be undone. */
export type OpenUndos = Readonly<Record<string, number>>;

const NONE: OpenUndos = {};

/**
 * Which of these tool calls can still be undone. Asks the server only when a call of an undoable tool has finished,
 * again when another one finishes, and forgets each offer when its time is up. The calls a message is shown with
 * (a chat that is opened) share one answer with the other messages; a call that finishes later asks afresh, because
 * a shared answer may be older than the call.
 */
export const useToolUndos = (calls: ToolCallRecord[]): OpenUndos => {
  const [open, setOpen] = useState<OpenUndos>(NONE);
  const ids = calls
    .filter((call) => call.phase === 'end' && UNDOABLE_TOOLS.has(call.tool_name))
    .map((call) => call.call_id)
    .join(' ');
  const shownWith = useRef(ids);

  useEffect(() => {
    if (!ids) return;
    let stale = false;
    const mine = new Set(ids.split(' '));
    toolUndoApi
      .open(ids !== shownWith.current)
      .then((offers) => {
        if (stale) return;
        const next: Record<string, number> = {};
        for (const offer of offers) {
          const end = parseServerDate(offer.expires_at);
          if (end && mine.has(offer.call_id)) next[offer.call_id] = end.getTime();
        }
        setOpen(next);
      })
      .catch(() => undefined); // Without an answer there is no Undo; the call itself is not affected.
    return () => {
      stale = true;
    };
  }, [ids]);

  useEffect(() => {
    const ends = Object.values(open);
    if (ends.length === 0) return;
    const timer = window.setTimeout(
      () => setOpen((current) => Object.fromEntries(Object.entries(current).filter(([, end]) => end > Date.now()))),
      Math.max(0, Math.min(...ends) - Date.now()) + 50,
    );
    return () => window.clearTimeout(timer);
  }, [open]);

  return open;
};
