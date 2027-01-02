import React from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router-dom';

import { memoryProposalsApi, memoryProposalsKey, type MemoryProposal } from '../../../lib/memoryProposalsApi';
import { Button } from '../../ui/Button';
import { Card } from '../../ui/Card';

const WORDING = {
  fact: { id: 'fact-proposals', title: 'Should I remember this?', yes: 'Remember', no: 'Only this once' },
  merge: { id: 'merge-proposals', title: 'These say nearly the same. One instead?', yes: 'Merge', no: 'Keep both' },
} as const;

const MUTED = 'text-[13px] text-gray-500 dark:text-gray-400';

const Where: React.FC<{ proposal: MemoryProposal }> = ({ proposal }) =>
  proposal.kind === 'merge' ? (
    <ul className={`${MUTED} list-disc pl-4`} aria-label={`Instead of, for: ${proposal.summary}`}>
      {proposal.replaces.map((fact) => <li key={fact.id} className="break-words">{fact.summary}</li>)}
    </ul>
  ) : (
    <p className={MUTED}>
      {proposal.quote ? `You said: “${proposal.quote}”` : 'From a chat'}
      {proposal.source_conversation_id !== null && (
        <> · <Link to={`/chat?conversation=${proposal.source_conversation_id}`} className="underline-offset-2 hover:underline">Open the chat</Link></>
      )}
    </p>
  );

/**
 * What the memory review did not decide by itself: entries that may be a standing rule or a wish about one piece
 * of work, and facts that overlap. Until the user answers, nothing of it is in memory and nothing is merged.
 */
export const FactProposals: React.FC = () => {
  const queryClient = useQueryClient();
  const proposals = useQuery({ queryKey: memoryProposalsKey, queryFn: async () => (await memoryProposalsApi.list()).data });
  const answer = useMutation({
    mutationFn: ({ id, accept }: { id: number; accept: boolean }) => memoryProposalsApi.answer(id, accept),
    onSettled: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: ['memory-facts'] }),
        queryClient.invalidateQueries({ queryKey: ['waiting'] }),
      ]),
  });

  return (
    <>
      {answer.isError && <p role="alert" className="text-sm text-red-600 dark:text-red-400">That could not be saved. Please try again.</p>}
      {(['fact', 'merge'] as const).map((kind) => {
        const listed = (proposals.data ?? []).filter((proposal) => proposal.kind === kind);
        const wording = WORDING[kind];
        if (listed.length === 0) return null;
        return (
          <Card key={kind} className="px-5 py-4" role="region" aria-labelledby={wording.id}>
            <h2 id={wording.id} className="text-base font-bold">{wording.title}</h2>
            <ul>
              {listed.map((proposal) => (
                <li key={proposal.id} className="flex flex-wrap items-center gap-x-4 gap-y-2 py-2.5">
                  <div className="min-w-[13rem] flex-1">
                    <p className="break-words text-[15px] font-semibold leading-snug">{proposal.summary}</p>
                    <Where proposal={proposal} />
                  </div>
                  <div className="flex gap-1.5">
                    <Button size="sm" disabled={answer.isPending} onClick={() => answer.mutate({ id: proposal.id, accept: true })} aria-label={`${wording.yes}: ${proposal.summary}`}>
                      {wording.yes}
                    </Button>
                    <Button size="sm" variant="secondary" disabled={answer.isPending} onClick={() => answer.mutate({ id: proposal.id, accept: false })} aria-label={`${wording.no}: ${proposal.summary}`}>
                      {wording.no}
                    </Button>
                  </div>
                </li>
              ))}
            </ul>
          </Card>
        );
      })}
    </>
  );
};
