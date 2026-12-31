import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { CalendarDays, Mail, MessageSquare, Plus, RefreshCw, Tags, Zap, type LucideIcon } from 'lucide-react';
import { Link } from 'react-router-dom';

import { plannerApi } from '../../../api';
import { taskChatPath } from '../../../lib/runtimeTasks';
import { formatServerDate, formatServerDateTime } from '../../../lib/serverTime';
import { topicLinksApi, type TopicContents } from '../../../lib/topicLinksApi';
import { Badge } from '../../ui/Badge';
import { Button } from '../../ui/Button';
import { Card } from '../../ui/Card';
import { Input } from '../../ui/Input';
import { ArtifactRows } from '../artifacts/ArtifactRows';
import { topicContentsQueryKey, topicPath, useSetTopic } from './topicLinks';
import { statusBadgeVariant, statusLabels } from './topicWords';

type Thread = TopicContents['threads'][number];
type Task = TopicContents['tasks'][number];
type Automation = TopicContents['automations'][number];
type Mention = TopicContents['mentions'][number];
type Subtopic = TopicContents['subtopics'][number];

const ROW = 'flex items-center gap-3 rounded-2xl border border-gray-100 bg-white/60 px-3 py-2 dark:border-gray-800 dark:bg-gray-900/40';

const Section: React.FC<{ title: string; count: number; empty: string; children: React.ReactNode }> = ({ title, count, empty, children }) => (
  <Card className="space-y-3 p-4 md:p-5">
    <h3 className="text-base font-bold">
      {title} <span className="ml-1 text-sm font-medium text-gray-500 dark:text-gray-400">{count}</span>
    </h3>
    {count === 0 && <p className="text-sm text-gray-500 dark:text-gray-400">{empty}</p>}
    {children}
  </Card>
);

const Row: React.FC<{ icon: LucideIcon; title: string; detail: string; to?: string; badge?: React.ReactNode }> = ({ icon: Icon, title, detail, to, badge }) => {
  const inner = (
    <>
      <Icon size={16} className="shrink-0 text-primary" aria-hidden="true" />
      <span className="min-w-0 flex-1">
        <span className="block break-words text-sm font-semibold">{title}</span>
        {detail && <span className="line-clamp-2 text-xs text-gray-500 dark:text-gray-400">{detail}</span>}
      </span>
      {badge}
    </>
  );
  return (
    <li>
      {to ? (
        <Link to={to} className={`${ROW} transition-colors hover:border-primary/60`}>
          {inner}
        </Link>
      ) : (
        <div className={ROW}>{inner}</div>
      )}
    </li>
  );
};

const THREAD_WORDS: Record<Thread['state'], string> = {
  empty: 'Not started yet',
  waiting: 'Waits for a free place',
  running: 'Janus is working',
  approval: 'Waits for your approval',
  interrupted: 'Was interrupted',
  open: 'Janus answered',
  done: 'Done',
};

const threadDetail = (thread: Thread): string => {
  const words = THREAD_WORDS[thread.state];
  if (thread.state === 'running' && thread.step && thread.step_count) return `${words}, step ${thread.step} of ${thread.step_count}`;
  return thread.state === 'open' && thread.preview ? thread.preview : words;
};

const threadBadge = (state: Thread['state']) => {
  if (state === 'approval') return <Badge variant="warning">Needs you</Badge>;
  if (state === 'running' || state === 'waiting') return <Badge variant="primary">Working</Badge>;
  return state === 'done' ? <Badge variant="success">Done</Badge> : null;
};

const automationDetail = ({ enabled, last_run_at, next_run_at }: Automation): string => {
  if (!enabled) return 'Switched off';
  const last = last_run_at ? `Last run ${formatServerDateTime(last_run_at)}` : 'No run yet';
  return next_run_at ? `${last}, next ${formatServerDateTime(next_run_at)}` : last;
};

const mentionDetail = ({ kind, at, all_day }: Mention): string =>
  kind === 'email' ? `Mail, ${formatServerDateTime(at)}` : `Event, ${all_day ? formatServerDate(at, { timeZone: 'UTC' }) : formatServerDateTime(at)}`;

const TaskRow: React.FC<{ task: Task; onToggle: (task: Task) => void; disabled: boolean }> = ({ task, onToggle, disabled }) => (
  <li>
    <label className={ROW}>
      <input type="checkbox" checked={task.done} disabled={disabled} onChange={() => onToggle(task)} className="shrink-0" />
      <span className="min-w-0">
        <span className={`block break-words text-sm font-semibold ${task.done ? 'line-through opacity-60' : ''}`}>{task.title}</span>
        {task.due_at && <span className="text-xs text-gray-500 dark:text-gray-400">Due {formatServerDate(task.due_at)}</span>}
      </span>
    </label>
  </li>
);

/** The user's tasks about the topic, and a line to add one. */
const Tasks: React.FC<{ topicId: number; tasks: Task[] }> = ({ topicId, tasks }) => {
  const queryClient = useQueryClient();
  const setTopic = useSetTopic();
  const [title, setTitle] = useState('');
  const refresh = () =>
    Promise.all([topicContentsQueryKey(topicId), ['dashboard', 'tasks'], ['planner']].map((queryKey) => queryClient.invalidateQueries({ queryKey })));
  const add = useMutation({
    mutationFn: async () => {
      const { data: task } = await plannerApi.createLocalTask({ title: title.trim() });
      await setTopic.mutateAsync({ kind: 'task', item_id: Number(task.id), topic_id: topicId });
    },
    onSuccess: () => setTitle(''),
    onSettled: refresh,
  });
  const toggle = useMutation({
    mutationFn: (task: Task) => plannerApi.updateLocalTask(task.id, { status: task.done ? 'Todo' : 'Done' }),
    onSettled: refresh,
  });
  return (
    <Section title="Your tasks" count={tasks.length} empty="No task about this yet.">
      {tasks.length > 0 && (
        <ul aria-label="Your tasks" className="space-y-2">
          {tasks.map((task) => (
            <TaskRow key={task.id} task={task} onToggle={toggle.mutate} disabled={toggle.isPending} />
          ))}
        </ul>
      )}
      <form
        className="flex items-end gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          if (title.trim() && !add.isPending) add.mutate();
        }}
      >
        <div className="min-w-0 flex-1">
          <Input aria-label="New task" placeholder="New task" value={title} onChange={(event) => setTitle(event.target.value)} />
        </div>
        <Button type="submit" variant="outline" isLoading={add.isPending} disabled={!title.trim()} icon={<Plus size={16} />}>
          Add
        </Button>
      </form>
      {(add.isError || toggle.isError) && (
        <p role="alert" className="text-sm text-red-500">
          The task could not be saved. Try again.
        </p>
      )}
    </Section>
  );
};

const Subtopics: React.FC<{ subtopics: Subtopic[] }> = ({ subtopics }) => (
  <Section title="Subtopics" count={subtopics.length} empty="No topic is filed under this one yet.">
    <ul aria-label="Subtopics" className="space-y-2">
      {subtopics.map((topic) => (
        <Row
          key={topic.id}
          icon={Tags}
          title={topic.title}
          detail=""
          to={topicPath(topic.id)}
          badge={<Badge variant={statusBadgeVariant(topic.status)}>{statusLabels[topic.status]}</Badge>}
        />
      ))}
    </ul>
  </Section>
);

const Mentions: React.FC<{ mentions: Mention[]; count: number }> = ({ mentions, count }) => (
  <Section title="Mentioned in" count={count} empty="No mail or event about this yet.">
    <ul aria-label="Mentioned in" className="space-y-2">
      {mentions.map((mention) => (
        <Row key={`${mention.kind}-${mention.id}`} icon={mention.kind === 'email' ? Mail : CalendarDays} title={mention.title} detail={mentionDetail(mention)} />
      ))}
    </ul>
    {count > mentions.length && <p className="text-xs text-gray-500 dark:text-gray-400">The newest {mentions.length} are shown.</p>}
  </Section>
);

/** Everything that belongs to a topic: threads, tasks, automations, artifacts, and the mail and events about it. A group holds only topics and mail. */
export const TopicContentsView: React.FC<{ topicId: number; isGroup?: boolean }> = ({ topicId, isGroup }) => {
  const { data, isError } = useQuery({
    queryKey: topicContentsQueryKey(topicId),
    queryFn: async () => (await topicLinksApi.contents(topicId)).data,
  });
  if (isError) {
    return (
      <p role="alert" className="text-sm text-red-500">
        What belongs to this topic could not be loaded. Try again in a moment.
      </p>
    );
  }
  if (!data) return <RefreshCw className="animate-spin text-primary" aria-label="Loading what belongs to this topic" />;
  if (isGroup) {
    return (
      <div className="grid items-start gap-4 lg:grid-cols-2" data-testid="topic-contents">
        <Subtopics subtopics={data.subtopics} />
        <Mentions mentions={data.mentions} count={data.mention_count} />
      </div>
    );
  }
  return (
    <div className="grid items-start gap-4 lg:grid-cols-2" data-testid="topic-contents">
      <div className="space-y-4">
        {data.subtopics.length > 0 && <Subtopics subtopics={data.subtopics} />}
        <Section title="Threads" count={data.threads.length} empty="No thread about this yet.">
          <ul aria-label="Threads" className="space-y-2">
            {data.threads.map((thread) => (
              <Row key={thread.id} icon={MessageSquare} title={thread.title ?? 'New thread'} detail={threadDetail(thread)} to={taskChatPath(thread.id)} badge={threadBadge(thread.state)} />
            ))}
          </ul>
        </Section>
        <Tasks topicId={topicId} tasks={data.tasks} />
      </div>
      <div className="space-y-4">
        <Section title="Automations" count={data.automations.length} empty="No automation about this yet.">
          <ul aria-label="Automations" className="space-y-2">
            {data.automations.map((automation) => (
              <Row key={automation.id} icon={Zap} title={automation.name} detail={automationDetail(automation)} to="/automations" />
            ))}
          </ul>
        </Section>
        <Section title="Artifacts" count={data.artifacts.length} empty="Janus made nothing about this yet.">
          <ArtifactRows artifacts={data.artifacts} />
        </Section>
        <Mentions mentions={data.mentions} count={data.mention_count} />
      </div>
    </div>
  );
};
