import React, { useEffect, useRef, useState } from 'react';
import { Inbox } from 'lucide-react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { a2aPeersApi } from '../../a2aPeersApi';
import type { A2APeerQuestion } from '../../types';
import { Badge } from '../ui/Badge';
import { Button } from '../ui/Button';
import { Card, CardContent, CardHeader } from '../ui/Card';
import { waitingPeerQuestionsQueryKey } from './peerQuestionCount';

const STATUS: Record<A2APeerQuestion['status'], { label: string; variant: 'primary' | 'success' | 'warning' | 'danger' | 'gray' }> = {
  working: { label: 'Working', variant: 'primary' },
  awaiting_approval: { label: 'Waiting for you', variant: 'warning' },
  answered: { label: 'Answered', variant: 'success' },
  declined: { label: 'Declined', variant: 'gray' },
  expired: { label: 'Expired', variant: 'gray' },
  failed: { label: 'Failed', variant: 'danger' },
};

const errorMessage = (error: unknown): string => {
  if (error && typeof error === 'object' && 'response' in error) {
    const detail = (error as { response?: { data?: { detail?: unknown } } }).response?.data?.detail;
    if (typeof detail === 'string') return detail;
  }
  return 'The decision could not be saved.';
};

/** What already went out automatically, by tier. */
const sentAutomatically = (question: A2APeerQuestion): string | null => {
  const parts: string[] = [];
  if (question.has_context != null && question.auto_tier !== 'none') parts.push(question.has_context ? 'has context' : 'no context');
  if (question.pointer && (question.auto_tier === 'pointer' || question.auto_tier === 'full')) parts.push(`where: ${question.pointer}`);
  return parts.length ? parts.join(' · ') : null;
};

const Waiting: React.FC<{ question: A2APeerQuestion; onDone: () => void }> = ({ question, onDone }) => {
  const [answer, setAnswer] = useState(question.draft ?? '');
  const approve = useMutation({ mutationFn: () => a2aPeersApi.approve(question.id, answer === question.draft ? undefined : answer), onSuccess: onDone });
  const decline = useMutation({ mutationFn: () => a2aPeersApi.decline(question.id), onSuccess: onDone });
  const auto = sentAutomatically(question);
  return (
    <li className="space-y-2 rounded-lg border border-amber-500/30 p-3" data-testid={`peer-question-${question.id}`}>
      <p className="text-xs text-gray-400">{question.peer_name} asked · expires {new Date(question.expires_at).toLocaleString()}</p>
      <p className="font-medium">{question.question}</p>
      {auto && <p className="text-xs text-gray-400">Already sent automatically: {auto}</p>}
      <label htmlFor={`peer-answer-${question.id}`} className="ml-1 block text-xs font-bold uppercase tracking-wider text-gray-400 dark:text-gray-500">Answer to send (edit before approving)</label>
      <textarea
        id={`peer-answer-${question.id}`}
        value={answer}
        rows={4}
        maxLength={20000}
        onChange={(event) => setAnswer(event.target.value)}
        className="block w-full rounded-xl border border-gray-200 bg-gray-50 px-4 py-2.5 text-sm outline-none focus:border-primary focus:ring-2 focus:ring-primary/20 dark:border-gray-700 dark:bg-dark-bg"
      />
      <div className="flex flex-wrap gap-2">
        <Button size="sm" isLoading={approve.isPending} disabled={!answer.trim() || decline.isPending} onClick={() => approve.mutate()}>Approve and send</Button>
        <Button size="sm" variant="secondary" isLoading={decline.isPending} disabled={approve.isPending} onClick={() => decline.mutate()}>Decline</Button>
      </div>
      {(approve.error ?? decline.error) && <p className="text-sm text-red-400">{errorMessage(approve.error ?? decline.error)}</p>}
    </li>
  );
};

const History: React.FC<{ question: A2APeerQuestion }> = ({ question }) => {
  const status = STATUS[question.status];
  const auto = sentAutomatically(question);
  return (
    <li className="space-y-1 border-b border-white/5 py-2 text-sm last:border-0">
      <div className="flex flex-wrap items-center gap-2">
        <Badge variant={status.variant}>{status.label}</Badge>
        <span className="text-xs text-gray-400">{question.peer_name} · {new Date(question.created_at).toLocaleString()}</span>
      </div>
      <p>{question.question}</p>
      {(auto || question.answer) && (
        <p className="text-xs text-gray-400">Sent: {[auto, question.answer].filter(Boolean).join(' · ')}</p>
      )}
    </li>
  );
};

/** The owner's approval queue for peer questions, and a log of what every peer asked and got. */
export const A2APeerQuestions: React.FC = () => {
  const queryClient = useQueryClient();
  const anchor = useRef<HTMLDivElement>(null);
  const { data, isLoading, isError } = useQuery({
    queryKey: ['a2a-peer-questions'],
    queryFn: async () => (await a2aPeersApi.questions()).data,
    refetchInterval: 30000,
  });
  const refresh = () => {
    queryClient.invalidateQueries({ queryKey: ['a2a-peer-questions'] });
    queryClient.invalidateQueries({ queryKey: waitingPeerQuestionsQueryKey });
  };
  useEffect(() => {
    // The action inbox links here; bring the queue into view once it has rendered.
    if (window.location.hash === '#peer-questions' && data) anchor.current?.scrollIntoView({ block: 'start' });
  }, [data]);

  const waiting = (data ?? []).filter((question) => question.status === 'awaiting_approval');
  const history = (data ?? []).filter((question) => question.status !== 'awaiting_approval').slice(0, 20);
  return (
    <div id="peer-questions" ref={anchor}>
      <Card>
        <CardHeader>
          <h2 className="flex items-center gap-2 text-lg font-bold"><Inbox size={18} /> Questions from peers</h2>
          <p className="mt-1 text-sm text-gray-400">Answers above a peer&apos;s automatic tier wait here for you. Unanswered questions expire after seven days.</p>
        </CardHeader>
        <CardContent className="space-y-4">
          {isLoading && <p className="text-sm text-gray-400">Loading questions…</p>}
          {isError && <p className="text-sm text-red-400">Questions are unavailable.</p>}
          {data && waiting.length === 0 && <p className="text-sm text-gray-500">Nothing waits for your approval.</p>}
          {waiting.length > 0 && <ul className="space-y-3">{waiting.map((question) => <Waiting key={question.id} question={question} onDone={refresh} />)}</ul>}
          {history.length > 0 && (
            <details>
              <summary className="cursor-pointer text-sm text-gray-400">What peers asked and got ({history.length})</summary>
              <ul className="mt-2">{history.map((question) => <History key={question.id} question={question} />)}</ul>
            </details>
          )}
        </CardContent>
      </Card>
    </div>
  );
};
