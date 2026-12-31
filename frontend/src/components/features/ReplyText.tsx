import React from 'react';

import { splitReply, type ReplyPart } from '../../lib/stepText';
import { JanusMarkdown } from './JanusMarkdown';

const PROSE_CLASS = [
  'prose prose-sm max-w-none dark:prose-invert prose-p:my-2.5 prose-p:leading-snug prose-pre:my-2.5 prose-ul:my-2.5 prose-ol:my-2.5',
  '[&>:first-child]:mt-0 [&>:last-child]:mb-0 [&_li>p]:my-0',
].join(' ');

const Prose: React.FC<{ className?: string; children: string }> = ({ className = '', children }) => (
  <article className={`${PROSE_CLASS} ${className}`}>
    <JanusMarkdown>{children}</JanusMarkdown>
  </article>
);

/** The notes in a row go on one rail, everything else stands by itself. */
const groupParts = (parts: ReplyPart[]): ReplyPart[][] =>
  parts.reduce<ReplyPart[][]>((groups, part) => {
    const last = groups[groups.length - 1];
    if (part.kind === 'note' && last?.[0].kind === 'note') last.push(part);
    else groups.push([part]);
    return groups;
  }, []);

const NoteRail: React.FC<{ notes: ReplyPart[] }> = ({ notes }) => (
  <ol aria-label="Steps on the way" className="ml-1 space-y-3 border-l border-current/20 pl-4">
    {notes.map((note, index) => (
      <li key={index} className="relative">
        <span aria-hidden="true" className="absolute -left-[1.2rem] top-[0.4rem] h-1.5 w-1.5 rounded-full bg-current opacity-60" />
        <Prose className="text-[13px] opacity-80">{note.text}</Prose>
      </li>
    ))}
  </ol>
);

interface ReplyTextProps {
  content: string;
  /** Where in `content` each note before a tool call ends (`lib/stepText.ts`); older replies have none. */
  stepEnds?: readonly number[] | null;
}

/**
 * What Janus wrote in a reply. The short notes between its tool calls stand small and quiet on a
 * rail with a dot each; the answer follows in full strength.
 */
export const ReplyText: React.FC<ReplyTextProps> = ({ content, stepEnds }) => (
  <div className="space-y-5">
    {groupParts(splitReply(content, stepEnds)).map((group, index) =>
      group[0].kind === 'note' ? <NoteRail key={index} notes={group} /> : <Prose key={index}>{group[0].text}</Prose>
    )}
  </div>
);
