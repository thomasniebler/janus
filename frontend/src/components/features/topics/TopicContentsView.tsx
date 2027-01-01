import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { CalendarDays, Mail, MessageSquare, Plus, RefreshCw, Zap, type LucideIcon } from 'lucide-react';
import { Link } from 'react-router-dom';

import { plannerApi } from '../../../api';
import { taskChatPath } from '../../../lib/runtimeTasks';
import { formatServerDate, formatServerDateTime } from '../../../lib/serverTime';
import { topicLinksApi, type TopicContents } from '../../../lib/topicLinksApi';
import { Badge } from '../../ui/Badge';
import { Button } from '../../ui/Button';
import { Input } from '../../ui/Input';
import { ArtifactRows } from '../artifacts/ArtifactRows';
import { topicContentsQueryKey, useSetTopic } from './topicLinks';

type Thread = TopicContents['threads'][number];
type Task = TopicContents['tasks'][number];
type Automation = TopicContents['automations'][number];
type Mention = TopicContents['mentions'][number];

/** Rows shown of each list before "more". */
const FIRST_ROWS = 4;

const ROW = 'flex items-center gap-3 rounded-2xl border border-gray-100 bg-white/60 px-3 py-2 dark:border-gray-800 dark:bg-gray-900/40';

const Section: React.FC<{ title: string; count: number; children: React.ReactNode }> = ({ title, count, children }) => (
  <section aria-label={title} className="space-y-2 pt-3">
    <h3 className="text-sm font-semibold">
      {title} <span className="ml-1 font-normal text-gray-500 dark:text-gray-400">{count}</span>
    </h3>
    {children}
  </section>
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
    <Section title="Your tasks" count={tasks.length}>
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

/** The first rows of a list, and a way to see the rest. */
const Rows: React.FC<{ label: string; children: React.ReactElement[] }> = ({ label, children }) => {
  const [all, setAll] = useState(false);
  return (
    <>
      <ul aria-label={label} className="space-y-2">
        {all ? children : children.slice(0, FIRST_ROWS)}
      </ul>
      {!all && children.length > FIRST_ROWS && (
        <button type="button" className="text-sm text-primary hover:underline" onClick={() => setAll(true)}>
          {children.length - FIRST_ROWS} more
        </button>
      )}
    </>
  );
};

const Mentions: React.FC<{ mentions: Mention[]; count: number }> = ({ mentions, count }) =>
  count === 0 ? null : (
    <Section title="Mentioned in" count={count}>
      <Rows label="Mentioned in">
        {mentions.map((mention) => (
          <Row key={`${mention.kind}-${mention.id}`} icon={mention.kind === 'email' ? Mail : CalendarDays} title={mention.title} detail={mentionDetail(mention)} />
        ))}
      </Rows>
      {count > mentions.length && <p className="text-xs text-gray-500 dark:text-gray-400">The newest {mentions.length} are shown.</p>}
    </Section>
  );

const Work: React.FC<{ contents: TopicContents }> = ({ contents: { threads, automations, artifacts } }) => (
  <>
    {threads.length > 0 && (
      <Section title="Threads" count={threads.length}>
        <Rows label="Threads">
          {threads.map((thread) => (
            <Row key={thread.id} icon={MessageSquare} title={thread.title ?? 'New thread'} detail={threadDetail(thread)} to={taskChatPath(thread.id)} badge={threadBadge(thread.state)} />
          ))}
        </Rows>
      </Section>
    )}
    {automations.length > 0 && (
      <Section title="Automations" count={automations.length}>
        <Rows label="Automations">
          {automations.map((automation) => (
            <Row key={automation.id} icon={Zap} title={automation.name} detail={automationDetail(automation)} to="/automations" />
          ))}
        </Rows>
      </Section>
    )}
    {artifacts.length > 0 && (
      <Section title="Artifacts" count={artifacts.length}>
        <ArtifactRows artifacts={artifacts} />
      </Section>
    )}
  </>
);

const isBare = ({ threads, automations, artifacts, mention_count }: TopicContents) =>
  threads.length + automations.length + artifacts.length + mention_count === 0;

/** What happens about a topic: tasks, threads, automations, artifacts, and the mail and events. A group holds only mail. */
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
  return (
    <div className="space-y-3 divide-y divide-gray-200 dark:divide-gray-700" data-testid="topic-contents">
      {!isGroup && <Tasks topicId={topicId} tasks={data.tasks} />}
      {!isGroup && <Work contents={data} />}
      <Mentions mentions={data.mentions} count={data.mention_count} />
      {isBare(data) && (
        <p className="pt-3 text-sm text-gray-500 dark:text-gray-400">
          {isGroup ? 'No mail about this yet.' : 'No thread, automation, artifact or mail about this yet.'}
        </p>
      )}
    </div>
  );
};
