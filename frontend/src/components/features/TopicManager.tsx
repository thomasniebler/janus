import React, { useEffect, useRef, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Plus, RefreshCw, Settings, Share2, Tags } from 'lucide-react';

import { topicApi } from '../../api';
import { useConfirmDialog } from '../../hooks/useConfirmDialog';
import { useTopicsPageContext } from '../../hooks/pageContextSections';
import type { TopicsOverview } from '../../lib/topicsOverview';
import type { TopicDetail, TopicStatus, TopicUpdate } from '../../types';
import { Button } from '../ui/Button';
import { HelpTip } from '../ui/HelpTip';
import { KnowledgeGraphView } from './KnowledgeGraphView';
import { EntryPage } from './topics/EntryPage';
import { NewEntryForm } from './topics/NewEntryForm';
import { TextSettings } from './topics/TextSettings';
import { TopicPage } from './topics/TopicPage';
import { TopicsPanel } from './topics/TopicsPanel';
import { EMPTY_DRAFT, type NewEntryDraft } from './topics/topicWords';
import { useTopicSelection } from './topics/useTopicSelection';
import { useTopicsOverview } from './topics/useTopicsOverview';

const EMPTY_OVERVIEW: TopicsOverview = { topics: [], knowledge: [], groups: [], group_suggestions: [] };

/** Refreshes every view a topic edit changes: the lists, the dashboard, and the open topic. */
const TOPIC_VIEWS = [['topics'], ['dashboard'], ['topic-detail']];

/** Changes and deletes topics, asking before it deletes. */
const useTopicEdits = (onDeleted: () => void) => {
  const queryClient = useQueryClient();
  const { confirm, dialog } = useConfirmDialog();
  const refresh = () => Promise.all(TOPIC_VIEWS.map((queryKey) => queryClient.invalidateQueries({ queryKey })));
  const update = useMutation({
    mutationFn: ({ id, data }: { id: number; data: TopicUpdate }) => topicApi.update(id, data),
    onSuccess: refresh,
  });
  const remove = useMutation({
    mutationFn: (id: number) => topicApi.delete(id),
    onSuccess: () => {
      onDeleted();
      return refresh();
    },
  });
  const confirmDelete = (topic: { id: number; title: string }) =>
    confirm({
      title: 'Delete topic?',
      message: `Delete topic "${topic.title}" and its text? The knowledge linked to it stays.`,
      confirmLabel: 'Delete',
      tone: 'warning',
      onConfirm: () => remove.mutate(topic.id),
    });
  return { update, remove, confirmDelete, dialog };
};

/** Brings the top of what was opened into view when it lies above the screen. */
const useShowFromTop = (openKey: string) => {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (openKey !== '' && ref.current && ref.current.getBoundingClientRect().top < 0) ref.current.scrollIntoView?.();
  }, [openKey]);
  return ref;
};

type Panel = 'new' | 'graph' | 'settings' | null;

const Header: React.FC<{ panel: Panel; onPanel: (panel: Panel) => void; hiddenWhenNarrow: boolean }> = ({ panel, onPanel, hiddenWhenNarrow }) => {
  const toggle = (next: Panel) => () => onPanel(panel === next ? null : next);
  return (
    <div className={`items-center justify-between gap-2 ${hiddenWhenNarrow ? 'hidden @3xl:flex' : 'flex'}`}>
      <div className="flex items-center gap-1">
        <h2 className="flex items-center gap-3 text-2xl font-bold tracking-tight">
          <Tags className="text-primary" />
          Topics
        </h2>
        <HelpTip label="Topics">
          Topics are what is going on and end one day. Knowledge is what stays: concepts, people, places. Link them to each other.
        </HelpTip>
      </div>
      <div className="flex items-center gap-1">
        <Button type="button" variant="ghost" size="sm" aria-pressed={panel === 'new'} icon={<Plus size={16} />} onClick={toggle('new')}>
          New
        </Button>
        <Button type="button" variant="ghost" size="sm" aria-pressed={panel === 'graph'} aria-label="Graph" icon={<Share2 size={16} />} onClick={toggle('graph')} />
        <Button type="button" variant="ghost" size="sm" aria-pressed={panel === 'settings'} aria-label="Text settings" icon={<Settings size={16} />} onClick={toggle('settings')} />
      </div>
    </div>
  );
};

/**
 * Memory › Topics: what is going on (topics) and what lasts (knowledge), with one page for each. On a wide screen
 * the page opens beside the list, on a narrow one in its place. The address says what is open.
 */
export const TopicManager: React.FC = () => {
  const { data: overview, isError } = useTopicsOverview();
  const selection = useTopicSelection(overview);
  const { open, missingName } = selection;
  const [typed, setTyped] = useState<{ value: string; link: string | null } | null>(null);
  // A link without a matching page leaves its name in the search box.
  const query = typed?.link === missingName ? typed.value : (missingName ?? '');
  const setQuery = (value: string) => setTyped({ value, link: missingName });
  const [unfolded, setUnfolded] = useState<TopicStatus | 'all'>('active');
  const [chosenPanel, setPanel] = useState<Panel>(null);
  const [draft, setDraft] = useState<NewEntryDraft>(EMPTY_DRAFT);
  const { update, remove, confirmDelete, dialog } = useTopicEdits(selection.close);
  const pageRef = useShowFromTop(open ? `${open.kind}:${open.id}` : '');
  const topicId = open?.kind === 'topic' ? open.id : null;

  const { data: topic, isLoading, error } = useQuery<TopicDetail>({
    queryKey: ['topic-detail', topicId],
    queryFn: async () => (await topicApi.get(topicId ?? 0)).data,
    enabled: topicId !== null,
    retry: false,
  });

  // Janus fills the form in chat; then it has to be on the screen.
  const setField = (field: keyof NewEntryDraft) => (value: string) => {
    setDraft((previous) => ({ ...previous, [field]: value }));
    setPanel('new');
  };
  const openTopic = (id: number) => selection.openItem({ kind: 'topic', id });
  const openPage = (id: number) => {
    setPanel(null);
    selection.openPage(id);
  };
  const { topics } = overview ?? EMPTY_OVERVIEW;
  useTopicsPageContext(
    topics.filter((row) => unfolded === 'all' || row.status === 'active' || row.status === unfolded),
    topic,
    unfolded,
    query,
    {
      setStatus: setUnfolded,
      setSearch: setQuery,
      select: (id) => (id === null ? selection.close() : openTopic(id)),
      form: {
        title: [draft.title, setField('title')],
        summary: [draft.summary, setField('summary')],
        marker_keywords: [draft.marker_keywords, setField('marker_keywords')],
      },
    }
  ); // what Janus sees and may drive in chat (JAN-250, JAN-251)

  const page = open && overview && (
    <div ref={pageRef} className="min-w-0 scroll-mt-4">
      {open.kind === 'topic' ? (
        <TopicPage
          key={open.id}
          topic={topic}
          overview={overview}
          isLoading={isLoading}
          isError={error != null}
          onLeave={selection.close}
          onOpenTopic={openTopic}
          onOpenEntry={(id) => selection.openItem({ kind: 'entry', id })}
          onOpenPage={openPage}
          onUpdate={(id, data) => update.mutate({ id, data })}
          isSaving={update.isPending}
          onDelete={confirmDelete}
          isDeleting={remove.isPending}
        />
      ) : (
        <EntryPage key={`${open.kind}:${open.id}`} overview={overview} open={open} onLeave={selection.close} onOpenTopic={openTopic} onOpenPage={openPage} />
      )}
    </div>
  );

  return (
    <div className="@container">
      <div className="space-y-4">
        <Header panel={chosenPanel} onPanel={setPanel} hiddenWhenNarrow={open !== null && chosenPanel === null} />
        {chosenPanel === 'settings' && <TextSettings />}
        {chosenPanel === 'new' && (
          <NewEntryForm
            draft={draft}
            onDraft={setDraft}
            onCancel={() => setPanel(null)}
            onCreated={(item) => {
              setDraft(EMPTY_DRAFT);
              setPanel(null);
              selection.openItem(item);
            }}
          />
        )}
        {missingName !== null && (
          <p className="text-sm text-gray-500 dark:text-gray-400" role="status">
            There is no page called “{missingName}” yet.
          </p>
        )}
        {isError && (
          <p role="alert" className="text-sm text-red-500">
            Your topics could not be loaded. Try again in a moment.
          </p>
        )}
        {!overview && !isError && <RefreshCw className="animate-spin text-primary" aria-label="Loading topics" />}
        {chosenPanel === 'graph' ? (
          <KnowledgeGraphView onOpenPage={openPage} />
        ) : (
          overview && (
            <div className={open ? 'grid items-start gap-4 @3xl:grid-cols-[19rem_minmax(0,1fr)]' : ''}>
              <div className={open ? 'hidden @3xl:sticky @3xl:top-0 @3xl:block @3xl:max-h-[calc(100dvh-8rem)] @3xl:overflow-y-auto' : ''}>
                <TopicsPanel
                  overview={overview}
                  open={open}
                  onOpen={selection.openItem}
                  view={selection.view}
                  onView={selection.showList}
                  query={query}
                  onQuery={setQuery}
                  unfolded={unfolded}
                  onUnfold={setUnfolded}
                  onConfirm={(id) => update.mutate({ id, data: { status: 'active' } })}
                />
              </div>
              {page}
            </div>
          )
        )}
        {dialog}
      </div>
    </div>
  );
};
