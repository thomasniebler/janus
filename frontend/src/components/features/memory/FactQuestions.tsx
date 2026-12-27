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
}

/** What Janus learned lately, to confirm, change or forget. Nothing has to be answered. */
export const FactQuestions: React.FC<FactQuestionsProps> = ({ facts, onRight, onForget, disabled }) => {
  const [showAll, setShowAll] = useState(false);
  // A snapshot, so the open editor and its text survive a refetch that drops the fact.
  const [editing, setEditing] = useState<AgentMemoryFact | null>(null);
  const listed = editing && !facts.some((fact) => fact.id === editing.id) ? [editing, ...facts] : facts;
  if (listed.length === 0) return null;
  const shown = showAll ? listed : listed.slice(0, SHOWN);

  return (
    <Card className="px-5 py-4" role="region" aria-labelledby="fact-questions">
      <h2 id="fact-questions" className="text-base font-bold">New: did I get this right?</h2>
      <ul>
        {shown.map((fact) => (
          <li key={fact.id} data-ui-item={`memory_fact:${fact.id}`} className="py-2.5">
            {editing?.id === fact.id ? (
              <MemoryFactEditor fact={editing} onDone={() => setEditing(null)} />
            ) : (
              <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
                <div className="min-w-[13rem] flex-1">
                  <p className="break-words text-[15px] font-semibold leading-snug">{fact.summary}</p>
                  <p className="text-[13px] text-gray-500 dark:text-gray-400">
                    {fact.source_conversation_id ? (
                      <Link to={`/chat?conversation=${fact.source_conversation_id}`} className="underline-offset-2 hover:underline">From a chat</Link>
                    ) : (
                      'Noted by Janus'
                    )}
                    , {formatServerDateTime(fact.created_at, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })}
                  </p>
                </div>
                <div className="flex gap-1.5">
                  <Button size="sm" disabled={disabled} onClick={() => onRight([fact])} aria-label={`Right: ${fact.summary}`}>Right</Button>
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
            All of these are right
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
