import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useSearchParams } from 'react-router-dom';
import { BookOpen, List, Settings, Share2 } from 'lucide-react';
import { wikiApi } from '../../api';
import type { WikiPageSummary, WikiSynthesisStatus } from '../../types';
import { Button } from '../ui/Button';
import { Card } from '../ui/Card';
import { HelpTip } from '../ui/HelpTip';
import { useConfirmDialog } from '../../hooks/useConfirmDialog';
import { KnowledgeGraphView } from './KnowledgeGraphView';
import { WikiBrowser } from './WikiBrowser';
import { useWikiSelection } from './wikiLinkTarget';

const cloudWarning = (model: string) =>
  `Wiki synthesis sends the passages and memory facts behind your topics and entities (from mail, chats, calendar, tasks, and ` +
  `documents) to ${model}. Turn it on?`;

/** The Wiki synthesis switch (JAN-244); it shares the knowledge budget shown on the Knowledge tab. */
const SynthesisCard: React.FC = () => {
  const queryClient = useQueryClient();
  const { confirm, dialog } = useConfirmDialog();
  const { data: status, isError } = useQuery<WikiSynthesisStatus>({
    queryKey: ['wiki-synthesis'],
    queryFn: async () => (await wikiApi.getSynthesis()).data,
  });
  const mutation = useMutation({
    mutationFn: (enabled: boolean) => wikiApi.updateSynthesis(enabled),
    onSuccess: (response) => queryClient.setQueryData(['wiki-synthesis'], response.data),
  });
  if (isError) {
    return (
      <Card className="p-4 md:p-6">
        <p className="text-sm text-red-600 dark:text-red-400" role="alert">
          Could not load the wiki settings.
        </p>
      </Card>
    );
  }
  if (!status) return null;
  return (
    <Card className="p-4 md:p-6 flex flex-col md:flex-row md:items-center justify-between gap-4">
      <div>
        <div className="flex items-center gap-1">
          <h3 className="text-lg font-bold">Wiki synthesis</h3>
          <HelpTip label="Wiki synthesis">
            Every hour, {status.model} updates pages whose sources changed. Pages you edited get proposals instead.
          </HelpTip>
        </div>
        <p className="text-sm text-gray-500 dark:text-gray-400 mt-1">
          {status.tokens_used.toLocaleString('en-US')} of {status.monthly_token_budget.toLocaleString('en-US')} tokens used
          in {status.period}
        </p>
        {status.is_cloud && (
          <p className="mt-2 text-xs rounded-xl p-3 bg-amber-50 text-amber-700 dark:bg-amber-900/20 dark:text-amber-300">
            {status.model} is a cloud model: with synthesis on, the passages and memory facts behind your pages go to that provider.
          </p>
        )}
      </div>
      <label className="flex items-center gap-2 text-sm font-medium shrink-0">
        <input
          type="checkbox"
          aria-label="Wiki synthesis"
          checked={status.enabled}
          disabled={mutation.isPending}
          onChange={(event) => {
            const enabled = event.target.checked;
            if (enabled && status.is_cloud) {
              confirm({
                title: 'Send passages to a cloud model?',
                message: cloudWarning(status.model),
                confirmLabel: 'Turn on',
                tone: 'warning',
                onConfirm: () => mutation.mutate(enabled),
              });
              return;
            }
            mutation.mutate(enabled);
          }}
        />
        {status.enabled ? 'On' : 'Off'}
      </label>
      {dialog}
    </Card>
  );
};

/** Switches the Wiki tab between the page list and the knowledge graph (JAN-334). */
const ViewSwitch: React.FC<{ graph: boolean; onChange: (graph: boolean) => void }> = ({ graph, onChange }) => (
  <div className="flex gap-2" role="group" aria-label="Wiki view">
    <Button type="button" variant={graph ? 'ghost' : 'secondary'} icon={<List size={16} />} aria-pressed={!graph} onClick={() => onChange(false)}>
      Pages
    </Button>
    <Button type="button" variant={graph ? 'secondary' : 'ghost'} icon={<Share2 size={16} />} aria-pressed={graph} onClick={() => onChange(true)}>
      Graph
    </Button>
  </div>
);

/**
 * The Wiki tab (JAN-244): synthesis switch, page list with search, and the open page (or `?wiki=` link target);
 * the Graph view (JAN-334) shows how topics and entities connect and opens their pages.
 */
export const WikiManager: React.FC = () => {
  const [searchParams] = useSearchParams();
  const [graph, setGraph] = useState(false);
  const [settings, setSettings] = useState(false);
  const topicParam = searchParams.get('topic');
  const wiki = useWikiSelection();
  const { data: topicPages } = useQuery<WikiPageSummary[]>({
    queryKey: ['wiki-pages', 'topic', topicParam],
    queryFn: async () => (await wikiApi.listPages({ subjectType: 'topic', subjectId: Number(topicParam) })).data,
    enabled: topicParam !== null && !Number.isNaN(Number(topicParam)),
  });
  // A wiki link (?wiki=<title>) or topic link (?topic=<id>) opens its page until the user picks another one.
  const current = wiki.closed ? null : wiki.pickedId ?? wiki.linkedPageId ?? topicPages?.[0]?.id ?? null;
  const openPage = (id: number) => {
    wiki.pick(id);
    setGraph(false);
  };

  return (
    <div className="@container space-y-4">
      <div className={`flex-wrap items-center justify-between gap-2 ${current !== null && !graph ? 'hidden @3xl:flex' : 'flex'}`}>
        <div className="flex items-center gap-1">
          <h2 className="text-2xl font-bold tracking-tight flex items-center gap-3">
            <BookOpen className="text-primary" />
            Wiki
          </h2>
          <HelpTip label="Wiki">Pages about your topics and the people, organizations and projects that come up often, with sources.</HelpTip>
        </div>
        <div className="flex items-center gap-1">
          <ViewSwitch graph={graph} onChange={setGraph} />
          <Button type="button" variant="ghost" aria-label="Wiki settings" aria-expanded={settings} icon={<Settings size={16} />} onClick={() => setSettings(!settings)} />
        </div>
      </div>
      {settings && <SynthesisCard />}
      {topicParam !== null && topicPages && topicPages.length === 0 && (
        <p className="text-sm text-gray-500 dark:text-gray-400">
          This topic has no wiki page yet; it gets one on the next synthesis run while the topic is active or pinned.
        </p>
      )}
      {wiki.missingName !== null && (
        <p className="text-sm text-gray-500 dark:text-gray-400" role="status">
          No wiki page called “{wiki.missingName}” yet.
        </p>
      )}
      {graph ? (
        <KnowledgeGraphView onOpenPage={openPage} />
      ) : (
        <WikiBrowser
          query={wiki.query}
          onQueryChange={wiki.setQuery}
          current={current}
          onPick={wiki.pick}
          onClose={wiki.close}
        />
      )}
    </div>
  );
};
