import React from 'react';
import { ChevronDown } from 'lucide-react';
import { Link } from 'react-router-dom';

import type { TidyingCount } from '../../../lib/waitingApi';

const KINDS: Record<TidyingCount['kind'], { one: string; many: string; to: string }> = {
  knowledge: { one: 'possible duplicate', many: 'possible duplicates', to: '/memory?tab=knowledge' },
  wiki: { one: 'wiki change', many: 'wiki changes', to: '/memory?tab=topics' },
  skills: { one: 'suggested skill', many: 'suggested skills', to: '/settings?tab=skills' },
  character: { one: 'change to my character', many: 'changes to my character', to: '/settings?tab=character' },
};

const amountOf = ({ kind, count }: TidyingCount): string => `${count} ${count === 1 ? KINDS[kind].one : KINDS[kind].many}`;

/** Housekeeping nobody is in a hurry for: folded, and not part of the owl's number. */
export const TidyingUp: React.FC<{ counts: TidyingCount[] }> = ({ counts }) => {
  if (counts.length === 0) return null;
  return (
    <details className="group rounded-xl border border-(--janus-card-border) px-4 py-3 text-[15px] uiv2:rounded-none uiv4:rounded-[24px] uiv4:border-0 uiv4:bg-v4-surface uiv5:rounded-none uiv5:border-x-0 uiv5:px-0">
      <summary className="flex min-h-8 cursor-pointer list-none items-center justify-between gap-3 [&::-webkit-details-marker]:hidden">
        <span>
          <b className="font-semibold">Tidying up, {counts.reduce((sum, { count }) => sum + count, 0)}</b>
          <span className="ml-2 opacity-75">{counts.map(amountOf).join(', ')}. Not counted above.</span>
        </span>
        <ChevronDown size={18} className="shrink-0 group-open:rotate-180" aria-hidden="true" />
      </summary>
      <ul className="mt-2 flex flex-wrap gap-x-5">
        {counts.map((entry) => (
          <li key={entry.kind}>
            <Link to={KINDS[entry.kind].to} className="inline-flex min-h-11 items-center underline underline-offset-4">
              Look at {amountOf(entry)}
            </Link>
          </li>
        ))}
      </ul>
    </details>
  );
};
