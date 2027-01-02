import React, { useState } from 'react';
import { Link } from 'react-router-dom';

import { formatServerDateTime } from '../../../lib/serverTime';
import type { AgentMemoryFact } from '../../../types';
import { Button } from '../../ui/Button';
import { Card } from '../../ui/Card';
import { MemoryFactEditor } from './MemoryFactEditor';

const SHOWN = 3;

interface FactQuestionsProps {
  facts: AgentMemoryFact[];
  onRight: (facts: AgentMemoryFact[]) => void;
  onForget: (fact: AgentMemoryFact) => void;
  disabled?: boolean;
  /** `aged` asks about old facts Janus keeps using instead of new ones. */
  about?: 'new' | 'aged';
}

const DAY = { day: 'numeric', month: 'short', year: 'numeric' } as const;

const WORDING = {
  new: { id: 'fact-questions', title: 'New: did I get this right?', right: 'Right', all: 'All of these are right' },
  aged: { id: 'fact-questions-aged', title: 'I keep using these. Are they still true?', right: 'Still true', all: 'All of these are still true' },
};

/** Where an old fact stands: when the user last confirmed it, or when Janus learned it, and how often it was used. */
const agedLine = (fact: AgentMemoryFact): string => {
  const since = fact.user_confirmed_at
    ? `You confirmed this on ${formatServerDateTime(fact.user_confirmed_at, DAY)}`
    : `I learned this on ${formatServerDateTime(fact.created_at, DAY)}`;
  return `${since} and have used it ${fact.access_count ?? 0} times.`;
};

/** What Janus learned lately, or old facts it keeps using, to confirm, change or forget. Nothing has to be answered. */
export const FactQuestions: React.FC<FactQuestionsProps> = ({ facts, onRight, onForget, disabled, about = 'new' }) => {
  const wording = WORDING[about];
  const [showAll, setShowAll] = useState(false);
  // A snapshot, so the open editor and its text survive a refetch that drops the fact.
  const [editing, setEditing] = useState<AgentMemoryFact | null>(null);
  const listed = editing && !facts.some((fact) => fact.id === editing.id) ? [editing, ...facts] : facts;
  if (listed.length === 0) return null;
  const shown = showAll ? listed : listed.slice(0, SHOWN);

  return (
    <Card className="px-5 py-4" role="region" aria-labelledby={wording.id}>
      <h2 id={wording.id} className="text-base font-bold">{wording.title}</h2>
      <ul>
        {shown.map((fact) => (
          <li key={fact.id} data-ui-item={`memory_fact:${fact.id}`} className="py-2.5">
            {editing?.id === fact.id ? (
              <MemoryFactEditor fact={editing} onDone={() => setEditing(null)} />
            ) : (
              <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
                <div className="min-w-[13rem] flex-1">
                  <p className="break-words text-[15px] font-semibold leading-snug">{fact.summary}</p>
                  {about === 'aged' && <p className="text-[13px] text-gray-500 dark:text-gray-400">{agedLine(fact)}</p>}
                  <p className={about === 'aged' ? 'hidden' : 'text-[13px] text-gray-500 dark:text-gray-400'}>
                    {fact.source_conversation_id ? (
                      <Link to={`/chat?conversation=${fact.source_conversation_id}`} className="underline-offset-2 hover:underline">From a chat</Link>
                    ) : (
                      'Noted by Janus'
                    )}
                    , {formatServerDateTime(fact.created_at, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })}
                  </p>
                </div>
                <div className="flex gap-1.5">
                  <Button size="sm" disabled={disabled} onClick={() => onRight([fact])} aria-label={`${wording.right}: ${fact.summary}`}>{wording.right}</Button>
                  <Button size="sm" variant="secondary" disabled={disabled} onClick={() => setEditing(fact)} aria-label={`Change: ${fact.summary}`}>Change</Button>
                  <Button size="sm" variant="ghost" disabled={disabled} onClick={() => onForget(fact)} aria-label={`Forget: ${fact.summary}`}>Forget</Button>
                </div>
              </div>
            )}
          </li>
        ))}
      </ul>
      {listed.length > 1 && (
        <div className="flex flex-wrap gap-4 pt-1 text-sm">
          <button type="button" disabled={disabled} onClick={() => onRight(shown)} className="underline-offset-2 hover:underline">
            {wording.all}
          </button>
          {listed.length > shown.length && (
            <button type="button" onClick={() => setShowAll(true)} className="underline-offset-2 hover:underline">
              Show {listed.length - shown.length} more
            </button>
          )}
        </div>
      )}
    </Card>
  );
};
