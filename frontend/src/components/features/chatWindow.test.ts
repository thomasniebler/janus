import { describe, expect, it } from 'vitest';

import type { ChatMessage } from '../../contexts/chatSession';
import type { ChatVisit } from '../../lib/chatVisit';
import type { Episode } from '../../lib/episodeApi';
import { chatThread, questionRow, threadReport } from '../../test/chatFixtures';
import { placeThreads } from './chatThreads';
import { linesAbove, questionsAbove, sinceLabel, transcriptWindow, type TranscriptRow } from './chatWindow';

const at = (minute: number) => new Date(Date.UTC(2026, 11, 26, 9, minute)).toISOString();
const ms = (minute: number) => new Date(at(minute)).getTime();

/** Twenty messages, one a minute from 9:00, the user first. */
const messages: ChatMessage[] = Array.from({ length: 20 }, (_, index) => ({
  id: index + 1,
  role: index % 2 ? 'assistant' : 'user',
  content: `m${index + 1}`,
  createdAt: at(index),
}));
const visit = (since: number | null, until = 60): ChatVisit => ({ chatId: 1, since: since == null ? null : ms(since), until: ms(until) });
const main = { isMain: true, extra: 0 };
const names = (rows: TranscriptRow[]) =>
  rows.map((row) => (row.kind === 'message' ? row.message.content : row.kind === 'divider' ? `-- ${row.count} new --` : `${row.kind}:${row.thread.title}`));

describe('transcriptWindow', () => {
  it('shows a thread or another chat whole', () => {
    const shown = transcriptWindow(messages, new Map(), null, { isMain: false, extra: 0 });
    expect(shown.rows).toHaveLength(20);
    expect(shown.hidden).toBe(0);
  });

  it('opens the main chat at its last few messages when nothing is new', () => {
    const shown = transcriptWindow(messages, new Map(), visit(30), main);
    expect(names(shown.rows)).toEqual(['m15', 'm16', 'm17', 'm18', 'm19', 'm20']);
    expect([shown.hidden, shown.firstMessageId]).toEqual([14, 15]);
  });

  it('marks where the new part begins and keeps a few messages above it', () => {
    // Last seen between m12 and m13: eight are new, four of them from Janus.
    const shown = transcriptWindow(messages, new Map(), visit(11.5), main);
    expect(names(shown.rows)).toEqual(['m9', 'm10', 'm11', 'm12', '-- 4 new --', 'm13', 'm14', 'm15', 'm16', 'm17', 'm18', 'm19', 'm20']);
  });

  it('counts nothing as new that came in while the user watched, or on a first look', () => {
    expect(names(transcriptWindow(messages, new Map(), visit(11.5, 12), main).rows)).not.toContain('-- 4 new --');
    expect(transcriptWindow(messages, new Map(), visit(null), main).rows).toHaveLength(6);
    expect(transcriptWindow(messages, new Map(), null, main).rows).toHaveLength(6);
  });

  it('brings back earlier messages a step at a time', () => {
    expect(transcriptWindow(messages, new Map(), visit(30), { isMain: true, extra: 4 }).hidden).toBe(10);
    expect(transcriptWindow(messages, new Map(), visit(30), { isMain: true, extra: 400 }).hidden).toBe(0);
  });

  it('shows a done thread the user has seen as one line, where it last spoke', () => {
    const done = chatThread({ id: 5, title: 'Tyres', done_at: at(18), state: 'done', report: threadReport({ created_at: at(17.5) }) });
    const open = chatThread({ id: 6, title: 'Trip', created_at: at(16.5) });
    const placed = placeThreads(messages, [{ ...done, created_at: at(15.5) }, open]);
    const shown = transcriptWindow(messages, placed, visit(30), main);
    expect(names(shown.rows)).toEqual(['m15', 'm16', 'm17', 'card:Trip', 'm18', 'line:Tyres', 'm19', 'm20']);
    expect([...shown.threadIds]).toEqual([6, 5]);
  });

  it('keeps a result whole that the user has not seen, or that finished during this look', () => {
    const report = threadReport({ created_at: at(17.5) });
    const unread = chatThread({ id: 5, title: 'Unread', done_at: at(18), unread: true, report });
    const justNow = chatThread({ id: 6, title: 'Just now', done_at: at(70), report });
    const asking = chatThread({ id: 7, title: 'Asking', done_at: at(18), report: { ...report, ui_blocks: [questionRow()] } });
    const fresh = chatThread({ id: 8, title: 'Fresh', done_at: at(18), report: threadReport({ created_at: at(40) }) });
    const placed = placeThreads(messages, [unread, justNow, asking, fresh].map((thread) => ({ ...thread, created_at: at(-5) })));
    const shown = transcriptWindow(messages, placed, visit(30), main);
    expect(names(shown.rows).filter((name) => name.includes(':'))).toEqual(['report:Unread', 'report:Just now', 'report:Asking', 'report:Fresh']);
    expect(names(shown.rows)).toContain('-- 1 new --');
  });

  it('leaves out what belongs above the first message shown', () => {
    const old = chatThread({ id: 5, title: 'Old', created_at: at(2.5) });
    const before = chatThread({ id: 6, title: 'Before all', created_at: at(-5) });
    const placed = placeThreads(messages, [old, before]);
    expect(transcriptWindow(messages, placed, visit(30), main).threadIds.size).toBe(0);
    const all = transcriptWindow(messages, placed, visit(30), { isMain: true, extra: 400 });
    expect(names(all.rows).slice(0, 2)).toEqual(['card:Before all', 'm1']);
  });
});

const episode = (overrides: Partial<Episode>): Episode => ({
  id: 1,
  kind: 'thread',
  title: 'Tyres',
  result: 'Contact 7',
  happened_at: at(0),
  thread_id: 5,
  first_message_id: null,
  last_message_id: null,
  fade: 0,
  fades_at: at(0),
  ...overrides,
});

describe('linesAbove and questionsAbove', () => {
  const shown = transcriptWindow(messages, placeThreads(messages, [chatThread({ id: 5, created_at: at(18.5) })]), visit(30), main);
  const section = (last: number) => episode({ id: last, kind: 'section', thread_id: null, first_message_id: last - 1, last_message_id: last });

  it('lists finished work whose original is not on the screen below', () => {
    const lines = linesAbove([episode({ id: 1 }), episode({ id: 2, thread_id: 9 }), section(10), section(16)], shown, false);
    expect(lines.map((line) => line.id)).toEqual([2, 10]);
  });

  it('lists no subject of a chat that is shown whole', () => {
    const whole = transcriptWindow(messages, new Map(), visit(30), { isMain: true, extra: 400 });
    expect(linesAbove([section(10)], whole, false)).toEqual([]);
    expect(linesAbove([section(10)], { ...whole, firstMessageId: 40 }, true)).toHaveLength(1);
  });

  it('lists the open questions from further up', () => {
    const asking = (id: number, done_at: string | null = null) =>
      chatThread({ id, done_at, report: threadReport({ ui_blocks: [questionRow()] }) });
    const answered = chatThread({ id: 8, report: threadReport({ ui_blocks: [questionRow({ answer: 'Yes', answered_at: at(1) })] }) });
    expect(questionsAbove([asking(5), asking(6), asking(7, at(3)), answered], shown).map((thread) => thread.id)).toEqual([6]);
  });

  it('lists a thread that waits for a word on its ticked-off task, also without a question', () => {
    const waiting = (id: number) => chatThread({ id, state: 'running', close_asked: true });
    expect(questionsAbove([waiting(5), waiting(6)], shown).map((thread) => thread.id)).toEqual([6]);
  });
});

describe('sinceLabel', () => {
  const now = new Date(2026, 11, 26, 9, 0).getTime();
  const ago = (days: number, hour = 21) => new Date(2026, 11, 26 - days, hour, 40).getTime();

  it('names when the user last looked', () => {
    expect(sinceLabel(ago(0, 7), now)).toMatch(/^since 0?7[:.]40/);
    expect(sinceLabel(ago(1), now)).toBe('since yesterday');
    expect(sinceLabel(ago(3), now)).toBe(`since ${new Date(ago(3)).toLocaleDateString(undefined, { weekday: 'long' })}`);
    expect(sinceLabel(ago(20), now)).toBe(`since ${new Date(ago(20)).toLocaleDateString(undefined, { day: 'numeric', month: 'short' })}`);
  });
});
