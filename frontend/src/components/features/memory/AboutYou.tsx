import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Search } from 'lucide-react';
import { Link } from 'react-router-dom';

import { memoryApi } from '../../../api';
import { useConfirmDialog } from '../../../hooks/useConfirmDialog';
import { useMemoryFactsPageContext } from '../../../hooks/pageContextSections';
import type { AgentMemoryFact } from '../../../types';
import { Button } from '../../ui/Button';
import { Card } from '../../ui/Card';
import { Input } from '../../ui/Input';
import { FactGroupCard } from './FactGroupCard';
import { FactProposals } from './FactProposals';
import { FactQuestions } from './FactQuestions';
import { FACT_GROUPS, factsIn, factsToCheckAgain, factsToConfirm } from './factGroups';

/** The most the endpoint lists at once. */
const FACTS_LIMIT = 200;

const EMPTY: Record<string, string> = {
  people: 'Nobody yet. Tell me who matters to you.',
  habits: 'Nothing yet. I notice what you do again and again.',
  likes: 'Nothing yet. Tell me how you like things.',
  ongoing: 'Nothing right now.',
};

const MORE = [
  { tab: 'facts', label: 'All facts, with their sources' },
  { tab: 'knowledge', label: 'Knowledge graph' },
  { tab: 'rules', label: 'Mail rules' },
];

/** Memory's first page: what Janus knows about the user, by group, and what it learned lately to confirm. */
export const AboutYou: React.FC = () => {
  const queryClient = useQueryClient();
  const { confirm, dialog } = useConfirmDialog();
  const [query, setQuery] = useState('');
  const [newFact, setNewFact] = useState('');
  const [openedAt] = useState(() => new Date());
  const search = query.trim();

  const all = useQuery({
    queryKey: ['memory-facts', 'about-you'],
    queryFn: async () => (await memoryApi.list({ limit: FACTS_LIMIT })).data,
  });
  const found = useQuery({
    queryKey: ['memory-facts', 'about-you', search],
    queryFn: async () => (await memoryApi.list({ query: search, limit: 30 })).data,
    enabled: search !== '',
  });
  const refresh = () => queryClient.invalidateQueries({ queryKey: ['memory-facts'] });
  const facts = all.data ?? [];
  useMemoryFactsPageContext(search ? (found.data ?? []) : facts, search, false);

  // Sending the summary back unchanged is how the user confirms a fact.
  const confirmFacts = useMutation({
    mutationFn: (right: AgentMemoryFact[]) => Promise.all(right.map((fact) => memoryApi.update(fact.id, { summary: fact.summary }))),
    onSettled: refresh,
  });
  const forget = useMutation({ mutationFn: (id: number) => memoryApi.delete(id), onSettled: refresh });
  const add = useMutation({
    mutationFn: () => memoryApi.create({ summary: newFact.trim() }),
    onSuccess: () => {
      setNewFact('');
      return refresh();
    },
  });

  const askForget = (fact: AgentMemoryFact) =>
    confirm({
      title: 'Forget this?',
      message: `“${fact.summary}” is deleted from my memory.`,
      confirmLabel: 'Forget',
      tone: 'warning',
      onConfirm: () => forget.mutate(fact.id),
    });

  return (
    <div className="space-y-5">
      {dialog}
      <div className="relative">
        <Search size={18} className="pointer-events-none absolute left-4 top-1/2 -translate-y-1/2 text-gray-400" aria-hidden="true" />
        <Input
          type="search"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder="What do you know about …?"
          aria-label="Search what Janus knows"
          className="py-3 pl-11 text-base"
        />
      </div>
      {(confirmFacts.isError || forget.isError || add.isError) && (
        <p role="alert" className="text-sm text-red-600 dark:text-red-400">That could not be saved. Please try again.</p>
      )}
      {all.isError && <p role="alert" className="text-sm text-red-600 dark:text-red-400">My memory could not be loaded.</p>}

      {search ? (
        found.data && (
          <FactGroupCard key="found" id="found" label="Found" icon={Search} facts={found.data} emptyText="I know nothing about that yet." showAll onForget={askForget} />
        )
      ) : (
        <>
          <FactProposals />
          <FactQuestions
            about="aged"
            facts={factsToCheckAgain(facts)}
            onRight={(right) => confirmFacts.mutate(right)}
            onForget={askForget}
            disabled={confirmFacts.isPending || forget.isPending}
          />
          <FactQuestions
            facts={factsToConfirm(facts, openedAt)}
            onRight={(right) => confirmFacts.mutate(right)}
            onForget={askForget}
            disabled={confirmFacts.isPending || forget.isPending}
          />
          {all.data && (
            <div className="grid items-start gap-5 sm:grid-cols-2">
              {FACT_GROUPS.map(({ category, label, icon }) => {
                const group = factsIn(facts, category);
                if (category === 'other' && group.length === 0) return null;
                return (
                  <FactGroupCard key={category} id={category} label={label} icon={icon} facts={group} emptyText={EMPTY[category] ?? ''} onForget={askForget} />
                );
              })}
            </div>
          )}
          {facts.length === FACTS_LIMIT && (
            <p className="px-2 text-[13px] text-gray-500 dark:text-gray-400">These are the {FACTS_LIMIT} newest facts. The search covers all of them.</p>
          )}
          <Card className="p-3">
            <form
              className="flex flex-wrap items-center gap-2"
              onSubmit={(event) => {
                event.preventDefault();
                if (newFact.trim() && !add.isPending) add.mutate();
              }}
            >
              <div className="min-w-[12rem] flex-1">
                <Input value={newFact} onChange={(event) => setNewFact(event.target.value)} placeholder="Something I should remember" aria-label="Something to remember" />
              </div>
              <Button type="submit" disabled={!newFact.trim()} isLoading={add.isPending}>Remember</Button>
            </form>
          </Card>
        </>
      )}
      <nav aria-label="More of my memory" className="flex flex-wrap gap-x-6 gap-y-2 px-2 text-sm text-gray-500 dark:text-gray-400">
        {MORE.map(({ tab, label }) => (
          <Link key={tab} to={`/memory?tab=${tab}`} className="underline-offset-2 hover:underline">{label}</Link>
        ))}
      </nav>
    </div>
  );
};
