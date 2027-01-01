import React, { useState } from 'react';
import { useMutation } from '@tanstack/react-query';
import { ArrowLeft, MessageSquare, Pin, RefreshCw, Save, Trash2 } from 'lucide-react';
import { Link, useNavigate } from 'react-router-dom';

import { conversationApi } from '../../../api';
import { taskChatPath } from '../../../lib/runtimeTasks';
import { formatServerDateTime } from '../../../lib/serverTime';
import type { TopicDetail, TopicUpdate } from '../../../types';
import { Badge } from '../../ui/Badge';
import { Button } from '../../ui/Button';
import { Input } from '../../ui/Input';
import { GroupBackfill } from './GroupBackfill';
import { ParentTopic } from './ParentTopic';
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

interface TopicPageProps {
  topic: TopicDetail | undefined;
  isLoading?: boolean;
  isError?: boolean;
  onLeave: () => void;
  onUpdate: (id: number, data: TopicUpdate) => void;
  isSaving?: boolean;
  onDelete: (topic: TopicDetail) => void;
  isDeleting?: boolean;
}

/** One topic: what it is, everything that belongs to it, and what Janus knows it by. */
export const TopicPage: React.FC<TopicPageProps> = ({ topic, isLoading, isError, onLeave, onUpdate, isSaving, onDelete, isDeleting }) => {
  const navigate = useNavigate();
  const talk = useMutation({
    mutationFn: async (id: number) => (await conversationApi.startThread(undefined, [], id)).data,
    onSuccess: (thread) => navigate(taskChatPath(thread.id)),
  });
  return (
    <div className="space-y-4 md:space-y-5" data-testid="topic-page">
      <Button type="button" variant="ghost" size="sm" onClick={onLeave} icon={<ArrowLeft size={14} />}>
        All topics
      </Button>
      {isLoading && <RefreshCw className="animate-spin text-primary" aria-label="Loading topic" />}
      {!isLoading && !topic && (
        <p role="alert" className="text-sm text-amber-700 dark:text-amber-300">
          {isError ? 'This topic could not be loaded.' : 'This topic does not exist.'}
        </p>
      )}
      {topic && (
        <>
          <div className="space-y-2">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="min-w-0 break-words text-2xl font-bold tracking-tight md:text-3xl">{topic.title}</h2>
              <Badge variant={statusBadgeVariant(topic.status)}>{statusLabels[topic.status]}</Badge>
              {topic.is_group && <Badge variant="gray">Group</Badge>}
              {topic.pinned && <Badge variant="primary">Pinned</Badge>}
              <Link to={`/memory?tab=wiki&topic=${topic.id}`} className="text-xs text-primary underline-offset-2 hover:underline">
                Wiki page
              </Link>
            </div>
            {topic.parent && <ParentTopic topic={topic.parent} />}
            {topic.summary && <p className="whitespace-pre-wrap text-sm text-gray-600 dark:text-gray-300">{topic.summary}</p>}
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
          <TopicNotes topicId={topic.id} isGroup={topic.is_group} />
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
        </>
      )}
    </div>
  );
};
