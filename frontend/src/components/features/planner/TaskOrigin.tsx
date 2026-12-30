import React from 'react';
import { ExternalLink } from 'lucide-react';

import type { Task } from '../../../types';
import { TopicChip } from '../topics/TopicChip';

/** Only web addresses become links; the address comes from the service. */
const isWebAddress = (url: string | null | undefined): url is string => /^https:\/\//.test(url ?? '');

/** Where a task lives: the service, the list in it, and the way there. */
export const TaskOrigin: React.FC<{ task: Task }> = ({ task }) => {
  const place = [task.source_label, task.list_name].filter(Boolean).join(' · ');
  if (!isWebAddress(task.external_url)) return <span className="break-words">{place}</span>;
  return (
    <a
      href={task.external_url}
      target="_blank"
      rel="noreferrer"
      title={`Open in ${task.source_label}`}
      className="inline-flex max-w-full items-center gap-1 hover:underline"
    >
      <span className="min-w-0 break-words">{place}</span>
      <ExternalLink size={11} aria-hidden="true" className="shrink-0" />
    </a>
  );
};

/** Below a task's title: its notes in one line, unless they only repeat the title, where it lives, and its topic. */
export const TaskDetails: React.FC<{ task: Task; showOrigin: boolean; className?: string }> = ({
  task,
  showOrigin,
  className = '',
}) => {
  const notes = task.description?.trim();
  return (
    <>
      {notes && notes !== task.title && <p title={notes} className={`truncate ${className}`}>{notes}</p>}
      {showOrigin && <p className={className}><TaskOrigin task={task} /></p>}
      {task.topic && <TopicChip topic={task.topic} item={{ kind: 'task', id: task.id }} className="mt-1" />}
    </>
  );
};
