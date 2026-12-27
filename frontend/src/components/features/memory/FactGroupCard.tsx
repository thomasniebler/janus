import React, { useState } from 'react';
import type { LucideIcon } from 'lucide-react';

import type { AgentMemoryFact } from '../../../types';
import { Button } from '../../ui/Button';
import { Card } from '../../ui/Card';
import { MemoryFactEditor } from './MemoryFactEditor';

const SHOWN = 4;

/** One fact as a line of text; a click opens its detail and what can be done with it. */
const FactLine: React.FC<{ fact: AgentMemoryFact; onForget: () => void }> = ({ fact, onForget }) => {
  const [isOpen, setIsOpen] = useState(false);
  const [isEditing, setIsEditing] = useState(false);
  if (isEditing) {
    return <div className="py-2"><MemoryFactEditor fact={fact} onDone={() => setIsEditing(false)} /></div>;
  }
  return (
    <div>
      <button
        type="button"
        aria-expanded={isOpen}
        onClick={() => setIsOpen((open) => !open)}
        className="w-full break-words rounded-md py-1 text-left text-[15px] leading-snug hover:underline hover:underline-offset-2"
      >
        {fact.summary}
      </button>
      {isOpen && (
        <div className="space-y-2 pb-2">
          {fact.detail && <p className="whitespace-pre-wrap text-sm text-gray-600 dark:text-gray-300">{fact.detail}</p>}
          {fact.evidence_quote && <p className="text-[13px] text-gray-500 dark:text-gray-400">You said: “{fact.evidence_quote}”</p>}
          <div className="flex gap-1.5">
            <Button size="sm" variant="secondary" onClick={() => setIsEditing(true)} aria-label={`Change: ${fact.summary}`}>Change</Button>
            <Button size="sm" variant="ghost" onClick={onForget} aria-label={`Forget: ${fact.summary}`}>Forget</Button>
          </div>
        </div>
      )}
    </div>
  );
};

interface FactGroupCardProps {
  id: string;
  label: string;
  icon: LucideIcon;
  facts: AgentMemoryFact[];
  /** Shown instead of a list when there is nothing in the group. */
  emptyText: string;
  /** Lists every fact at once (search results). */
  showAll?: boolean;
  onForget: (fact: AgentMemoryFact) => void;
}

/** A group of facts (People, Habits, …) with its count and its newest facts. */
export const FactGroupCard: React.FC<FactGroupCardProps> = ({ id, label, icon: Icon, facts, emptyText, showAll = false, onForget }) => {
  const [isExpanded, setIsExpanded] = useState(showAll);
  const shown = isExpanded ? facts : facts.slice(0, SHOWN);
  return (
    <Card className="px-5 py-4" role="region" aria-labelledby={`fact-group-${id}`}>
      <div className="mb-1.5 flex items-center gap-2">
        <Icon size={18} className="text-primary" aria-hidden="true" />
        <h2 id={`fact-group-${id}`} className="flex-1 text-base font-bold">{label}</h2>
        <span className="text-[13px] text-gray-500 dark:text-gray-400">{facts.length}</span>
      </div>
      {facts.length === 0 && <p className="text-[13px] text-gray-500 dark:text-gray-400">{emptyText}</p>}
      <ul>
        {shown.map((fact) => (
          <li key={fact.id} data-ui-item={`memory_fact:${fact.id}`}>
            <FactLine fact={fact} onForget={() => onForget(fact)} />
          </li>
        ))}
      </ul>
      {!showAll && facts.length > SHOWN && (
        <button type="button" onClick={() => setIsExpanded((open) => !open)} className="pt-1 text-[13px] text-gray-500 underline-offset-2 hover:underline dark:text-gray-400">
          {isExpanded ? 'Show less' : `Show all ${facts.length}`}
        </button>
      )}
    </Card>
  );
};
