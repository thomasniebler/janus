import React, { useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { History } from 'lucide-react';

import { topicLinksApi, type BackfillPreview } from '../../../lib/topicLinksApi';
import type { TopicDetail } from '../../../types';
import { Badge } from '../../ui/Badge';
import { Button } from '../../ui/Button';
import { Card } from '../../ui/Card';
import { statusBadgeVariant, statusLabels } from './topicWords';

const count = (number: number, word: string) => `${number} ${word}${number === 1 ? '' : 's'}`;

/** The topics that fit, each with a tick, and what the button will do. */
const Preview: React.FC<{
  found: BackfillPreview;
  isSaving: boolean;
  onApply: (topicIds: number[]) => void;
  onSkip: () => void;
}> = ({ found, isSaving, onApply, onSkip }) => {
  const [picked, setPicked] = useState(() => new Set(found.topics.map((topic) => topic.id)));
  const toggle = (id: number) =>
    setPicked((previous) => {
      const next = new Set(previous);
      if (!next.delete(id)) next.add(id);
      return next;
    });
  const work = [
    ...(found.mail_count > 0 ? [`add ${count(found.mail_count, 'mail')}`] : []),
    ...(picked.size > 0 ? [`file ${count(picked.size, 'topic')}`] : []),
  ].join(' and ');
  return (
    <>
      <p className="text-sm">
        {found.mail_count > 0 ? `${count(found.mail_count, 'older mail')} would go to this group.` : 'No older mail to add.'}{' '}
        {found.topics.length > 0 ? 'These topics fit and would become its subtopics:' : 'No other topic fits.'}
      </p>
      {found.topics.length > 0 && (
        <ul aria-label="Topics that fit" className="max-h-96 space-y-2 overflow-y-auto">
          {found.topics.map((topic) => (
            <li key={topic.id}>
              <label className="flex items-center gap-3 rounded-2xl border border-gray-100 px-3 py-2 dark:border-gray-800">
                <input type="checkbox" checked={picked.has(topic.id)} onChange={() => toggle(topic.id)} className="shrink-0" />
                <span className="min-w-0 flex-1">
                  <span className="block break-words text-sm font-semibold">{topic.title}</span>
                  <span className="text-xs text-gray-500 dark:text-gray-400">
                    {topic.mail_count === 0 ? 'No mail' : `${topic.matching_mail_count} of ${count(topic.mail_count, 'mail')} fit`}
                  </span>
                </span>
                <Badge variant={statusBadgeVariant(topic.status)}>{statusLabels[topic.status]}</Badge>
              </label>
            </li>
          ))}
        </ul>
      )}
      <div className="flex flex-wrap gap-2">
        <Button type="button" onClick={() => onApply([...picked])} isLoading={isSaving} disabled={!work}>
          {work ? work[0].toUpperCase() + work.slice(1) : 'Nothing picked'}
        </Button>
        <Button type="button" variant="ghost" onClick={onSkip} disabled={isSaving}>
          Not now
        </Button>
      </div>
    </>
  );
};

const BackfillCard: React.FC<{ groupId: number }> = ({ groupId }) => {
  const queryClient = useQueryClient();
  const look = useMutation({ mutationFn: async () => (await topicLinksApi.previewBackfill(groupId)).data });
  const apply = useMutation({
    mutationFn: async (topicIds: number[]) => (await topicLinksApi.backfill(groupId, topicIds)).data,
    onSuccess: () => {
      look.reset();
      for (const queryKey of [['topics'], ['topic-detail'], ['topic-contents'], ['dashboard'], ['wiki-pages'], ['wiki-page']])
        queryClient.invalidateQueries({ queryKey });
    },
  });
  const found = look.data;
  const nothing = found && found.mail_count === 0 && found.topics.length === 0;
  return (
    <Card className="space-y-3 p-4 md:p-5">
      <h3 className="text-base font-bold">Older mail and topics</h3>
      {found && !nothing ? (
        <Preview found={found} isSaving={apply.isPending} onApply={apply.mutate} onSkip={() => look.reset()} />
      ) : (
        <>
          <p className="text-sm text-gray-500 dark:text-gray-400">
            {nothing ? 'Nothing else fits this group.' : 'The keywords only sort new mail. Janus can also look through what is there; you see it before anything changes.'}
          </p>
          <Button
            type="button"
            variant="outline"
            icon={<History size={16} />}
            isLoading={look.isPending}
            onClick={() => {
              apply.reset();
              look.mutate();
            }}
          >
            {nothing ? 'Look again' : 'Look for what fits'}
          </Button>
        </>
      )}
      {apply.data && (
        <p role="status" className="text-sm">
          Done: {count(apply.data.mail_count, 'mail')} added, {count(apply.data.topic_count, 'topic')} filed here.
        </p>
      )}
      {(look.isError || apply.isError) && (
        <p role="alert" className="text-sm text-red-500">
          {apply.isError ? 'Nothing was changed. Try again.' : 'Janus could not look. Try again.'}
        </p>
      )}
    </Card>
  );
};

/**
 * Looks for older mail and existing topics that fit a group, shows them, and sorts in what the user picks.
 * Only an open group with marker keywords has it; new keywords start it afresh.
 */
export const GroupBackfill: React.FC<{ topic: Pick<TopicDetail, 'id' | 'is_group' | 'marker_keywords' | 'status'> }> = ({ topic }) =>
  topic.is_group && topic.marker_keywords.length > 0 && !['resolved', 'ignored'].includes(topic.status) ? (
    <BackfillCard key={`${topic.id}:${topic.marker_keywords.join()}`} groupId={topic.id} />
  ) : null;
