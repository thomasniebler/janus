import React, { useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { ArrowLeft, MessageSquare, Pencil, Pin, RefreshCw, Save, Trash2 } from 'lucide-react';
import { useNavigate } from 'react-router-dom';

import { conversationApi, wikiApi } from '../../../api';
import { taskChatPath } from '../../../lib/runtimeTasks';
import { formatServerDateTime } from '../../../lib/serverTime';
import type { TopicsOverview } from '../../../lib/topicsOverview';
import type { TopicDetail, TopicUpdate } from '../../../types';
import { Badge } from '../../ui/Badge';
import { Button } from '../../ui/Button';
import { Card } from '../../ui/Card';
import { Input } from '../../ui/Input';
import { WikiPageView } from '../WikiPageView';
import { GroupBackfill } from './GroupBackfill';
import { ParentTopic } from './ParentTopic';
import { TopicBelongings } from './TopicBelongings';
import { TopicContentsView } from './TopicContentsView';
import { TopicNotes } from './TopicNotes';
import { parseMarkerKeywords, statusBadgeVariant, statusLabels } from './topicWords';

const ManualTopicEditor: React.FC<{
  topic: TopicDetail;
  isSaving: boolean;
  onSave: (data: TopicUpdate) => void;
}> = ({ topic, isSaving, onSave }) => {
  const [title, setTitle] = useState(topic.title);
  const [summary, setSummary] = useState(topic.summary ?? '');
  const [markerKeywords, setMarkerKeywords] = useState(topic.marker_keywords.join(', '));

  const canSave =
    title.trim().length > 0 &&
    (topic.is_group || (summary.trim().length > 0 && parseMarkerKeywords(markerKeywords).length > 0));

  return (
    <div className="space-y-4 rounded-2xl border border-gray-100 dark:border-gray-800 p-4">
      <div className="flex items-center gap-2">
        <Save size={16} className="text-primary" />
        <h4 className="text-sm font-semibold text-gray-900 dark:text-gray-100">{topic.is_group ? 'Edit group' : 'Edit manual topic'}</h4>
      </div>
      <Input
        label="Title"
        aria-label="Edit manual topic title"
        value={title}
        onChange={(event) => setTitle(event.target.value)}
        placeholder="Topic title"
      />
      <div className="space-y-1">
        <label className="block text-sm font-medium text-gray-700 dark:text-gray-300">Description</label>
        <textarea
          aria-label="Edit manual topic description"
          value={summary}
          onChange={(event) => setSummary(event.target.value)}
          rows={3}
          placeholder="Explain what belongs to this topic."
          className="w-full rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-900 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/50 resize-y"
        />
      </div>
      <Input
        label="Marker keywords"
        aria-label="Edit manual topic marker keywords"
        value={markerKeywords}
        onChange={(event) => setMarkerKeywords(event.target.value)}
        placeholder="Comma-separated keywords, senders, or phrases"
      />
      {topic.is_group && (
        <p className="text-xs text-gray-500 dark:text-gray-400">
          Optional. New mail that contains one of these words goes to this group, and new topics Janus finds in it are filed under it.
        </p>
      )}
      <div className="flex justify-end">
        <Button
          type="button"
          variant="outline"
          onClick={() =>
            onSave({
              title: title.trim(),
              summary: summary.trim(),
              marker_keywords: parseMarkerKeywords(markerKeywords),
            })
          }
          isLoading={isSaving}
          disabled={!canSave}
          icon={<Save size={16} />}
        >
          Save changes
        </Button>
      </div>
    </div>
  );
};

/** Why Janus knows the topic: its keywords and the mail it was seen in. */
const TopicFacts: React.FC<{ topic: TopicDetail }> = ({ topic }) => (
  <div className="space-y-3">
    <div className="flex flex-wrap gap-2">
      <Badge variant="gray">{topic.origin}</Badge>
      {topic.confidence && <Badge variant="secondary">{topic.confidence}</Badge>}
      {topic.marker_keywords.map((keyword) => (
        <Badge key={keyword} variant="gray">
          {keyword}
        </Badge>
      ))}
    </div>
    <p className="text-xs text-gray-500 dark:text-gray-400">
      {topic.evidence_count} evidence item{topic.evidence_count === 1 ? '' : 's'}, last seen {formatServerDateTime(topic.last_seen_at)}
    </p>
    {topic.evidence.length === 0 && (
      <p className="text-sm text-gray-500 dark:text-gray-400">No supporting evidence has been captured yet.</p>
    )}
    {topic.evidence.slice(0, 3).map((evidence) => (
      <div key={evidence.id} className="rounded-2xl border border-gray-100 p-4 dark:border-gray-800">
        <div className="flex flex-wrap items-center gap-2">
          <Badge variant="gray">{evidence.source_type}</Badge>
          <Badge variant="secondary">{evidence.evidence_role}</Badge>
        </div>
        {evidence.excerpt && (
          <p className="mt-2 whitespace-pre-wrap text-sm text-gray-600 dark:text-gray-300">{evidence.excerpt}</p>
        )}
        <p className="mt-2 text-xs text-gray-400 dark:text-gray-500">{formatServerDateTime(evidence.created_at)}</p>
      </div>
    ))}
  </div>
);

const NEXT_STATUS_LABELS = {
  active: 'Mark resolved',
  candidate: 'Confirm',
  snoozed: 'Reactivate',
  resolved: 'Reactivate',
  ignored: 'Reactivate',
} as const;

/** The text about the topic; before Janus wrote one, its description and a way to write it. */
const TopicText: React.FC<{ topic: TopicDetail; pageId: number | null; written: boolean; onOpenPage: (pageId: number) => void }> = ({ topic, pageId, written, onOpenPage }) => {
  const queryClient = useQueryClient();
  const start = useMutation({
    mutationFn: () => wikiApi.createPage('topic', topic.id),
    onSettled: () => Promise.all([['topics'], ['wiki-pages']].map((queryKey) => queryClient.invalidateQueries({ queryKey }))),
  });
  return (
    <>
      {!written && topic.summary && <p className="whitespace-pre-wrap text-sm">{topic.summary}</p>}
      {pageId !== null ? (
        <WikiPageView key={pageId} embedded pageId={pageId} onOpenPage={onOpenPage} />
      ) : (
        <div className="flex flex-wrap items-center gap-2 text-sm text-gray-500 dark:text-gray-400">
          <span>No text yet. Janus writes one from the mail and chats about it once that is turned on.</span>
          <Button type="button" variant="ghost" size="sm" isLoading={start.isPending} icon={<Pencil size={14} />} onClick={() => start.mutate()}>
            Write it myself
          </Button>
        </div>
      )}
      {start.isError && (
        <p role="alert" className="text-sm text-red-500">
          That did not work. Try again.
        </p>
      )}
    </>
  );
};

interface TopicPageProps {
  topic: TopicDetail | undefined;
  overview: TopicsOverview;
  onOpenTopic: (id: number) => void;
  onOpenEntry: (id: number) => void;
  onOpenPage: (pageId: number) => void;
  isLoading?: boolean;
  isError?: boolean;
  onLeave: () => void;
  onUpdate: (id: number, data: TopicUpdate) => void;
  isSaving?: boolean;
  onDelete: (topic: TopicDetail) => void;
  isDeleting?: boolean;
}

/** Title, state, and what can be done with the topic. */
const TopicHead: React.FC<Pick<TopicPageProps, 'onUpdate' | 'isSaving' | 'onDelete' | 'isDeleting'> & { topic: TopicDetail }> = ({ topic, onUpdate, isSaving, onDelete, isDeleting }) => {
  const navigate = useNavigate();
  const talk = useMutation({
    mutationFn: async (id: number) => (await conversationApi.startThread(undefined, [], id)).data,
    onSuccess: (thread) => navigate(taskChatPath(thread.id)),
  });
  return (
    <>
      <div className="space-y-2">
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="min-w-0 break-words text-2xl font-bold tracking-tight md:text-3xl">{topic.title}</h2>
          <Badge variant={statusBadgeVariant(topic.status)}>{statusLabels[topic.status]}</Badge>
          {topic.is_group && <Badge variant="gray">Group</Badge>}
          {topic.pinned && <Badge variant="primary">Pinned</Badge>}
        </div>
        {topic.parent && <ParentTopic topic={topic.parent} />}
        {topic.status === 'candidate' && (
          <p className="text-xs text-gray-500 dark:text-gray-400">
            Watching for now: Janus keeps this out of briefings and digests until more mail mentions it, or until you confirm it.
          </p>
        )}
      </div>
      <div className="flex flex-wrap gap-2">
        {!topic.is_group && (
          <Button type="button" onClick={() => talk.mutate(topic.id)} isLoading={talk.isPending} icon={<MessageSquare size={16} />}>
            Talk about this
          </Button>
        )}
        <Button
          type="button"
          variant="outline"
          onClick={() => onUpdate(topic.id, { status: topic.status === 'active' ? 'resolved' : 'active' })}
          isLoading={isSaving}
        >
          {NEXT_STATUS_LABELS[topic.status]}
        </Button>
        <Button type="button" variant="outline" onClick={() => onUpdate(topic.id, { pinned: !topic.pinned })} isLoading={isSaving} icon={<Pin size={14} />}>
          {topic.pinned ? 'Unpin' : 'Pin'}
        </Button>
        <Button type="button" variant="outline" aria-label={`Delete topic "${topic.title}"`} onClick={() => onDelete(topic)} isLoading={isDeleting} icon={<Trash2 size={14} className="text-red-500" />}>
          Delete
        </Button>
      </div>
      {talk.isError && (
        <p role="alert" className="text-sm text-red-500">
          The thread could not be started. Try again.
        </p>
      )}
    </>
  );
};

/** One topic: what it is, everything that belongs to it, and what Janus knows it by. */
export const TopicPage: React.FC<TopicPageProps> = ({ topic, overview, onOpenTopic, onOpenEntry, onOpenPage, isLoading, isError, onLeave, onUpdate, isSaving, onDelete, isDeleting }) => {
  const listed = overview.topics.find((row) => row.id === topic?.id);
  return (
    <div className="space-y-3" data-testid="topic-page">
      <Button type="button" variant="ghost" size="sm" className="@3xl:hidden" onClick={onLeave} icon={<ArrowLeft size={14} />}>
        All topics
      </Button>
      {isLoading && <RefreshCw className="animate-spin text-primary" aria-label="Loading topic" />}
      {!isLoading && !topic && (
        <p role="alert" className="text-sm text-amber-700 dark:text-amber-300">
          {isError ? 'This topic could not be loaded.' : 'This topic does not exist.'}
        </p>
      )}
      {topic && (
        <Card className="space-y-5 p-4 md:p-5">
          <TopicHead topic={topic} onUpdate={onUpdate} isSaving={isSaving} onDelete={onDelete} isDeleting={isDeleting} />
          <TopicText topic={topic} pageId={listed?.page_id ?? null} written={listed?.written ?? false} onOpenPage={onOpenPage} />
          <TopicNotes topicId={topic.id} isGroup={topic.is_group} />
          <TopicBelongings overview={overview} topicId={topic.id} onOpenTopic={onOpenTopic} onOpenEntry={onOpenEntry} />
          <TopicContentsView topicId={topic.id} isGroup={topic.is_group} />
          <GroupBackfill topic={topic} />
          <details>
            <summary className="cursor-pointer select-none text-sm font-semibold">What Janus knows this topic by</summary>
            <div className="mt-3 space-y-4">
              {topic.origin === 'manual' && (
                <ManualTopicEditor
                  key={`${topic.id}:${topic.updated_at}`}
                  topic={topic}
                  isSaving={isSaving ?? false}
                  onSave={(data) => onUpdate(topic.id, data)}
                />
              )}
              <TopicFacts topic={topic} />
            </div>
          </details>
        </Card>
      )}
    </div>
  );
};
