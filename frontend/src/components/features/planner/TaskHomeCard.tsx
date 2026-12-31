import React, { useEffect, useRef, useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { ListChecks } from 'lucide-react';

import { connectionsApi } from '../../../connectionsApi';
import { requestErrorMessage } from '../../../lib/requestErrors';
import {
  taskBackendsApi,
  useTaskBackends,
  type TaskBackendChoice,
  type TaskBackendId,
  type TaskBackendOption,
  type TaskBackends,
} from '../../../lib/taskBackendsApi';
import { Button } from '../../ui/Button';
import { Card, CardContent, CardHeader } from '../../ui/Card';
import { PLAN_QUERY_KEYS } from '../day/dayQueries';
import { SyncProblem } from '../SyncProblem';
import { MoveTasksDialog } from './MoveTasksDialog';
import { TaskSyncStatus } from './TaskSyncStatus';

const WANTED_KEY = 'janus.wantedTaskBackend';
const count = (tasks: number) => (tasks === 1 ? '1 open task' : `${tasks} open tasks`);

/** The place the user picked before the sign-in took them away; read once. */
const takeWanted = (): string | null => {
  try {
    const wanted = window.sessionStorage.getItem(WANTED_KEY);
    window.sessionStorage.removeItem(WANTED_KEY);
    return wanted;
  } catch {
    return null;
  }
};

/** Asks the service's consent screen for the tasks; the browser comes back to this page. */
const AllowButton: React.FC<{ option: TaskBackendOption }> = ({ option }) => {
  const allow = useMutation({
    mutationFn: async () => (await connectionsApi.getTasksAuthUrl(option.id === 'microsoft' ? 'microsoft' : 'google')).data.url,
    onSuccess: (url) => {
      try {
        window.sessionStorage.setItem(WANTED_KEY, option.id);
      } catch {
        // Ignore: the user then picks the place once more after the sign-in.
      }
      window.location.href = url;
    },
  });
  return (
    <div className="shrink-0">
      <Button size="sm" variant="secondary" isLoading={allow.isPending} onClick={() => allow.mutate()} aria-label={`${option.access === 'none' ? 'Connect and use' : 'Allow changes in'} ${option.label}`}>
        {option.access === 'none' ? 'Connect' : 'Allow changes'}
      </Button>
      {allow.isError && (
        <p role="alert" className="mt-1 text-xs text-red-600 dark:text-red-400">
          {requestErrorMessage(allow.error, 'The sign-in could not be started.')}
        </p>
      )}
    </div>
  );
};

const describe = (option: TaskBackendOption) => {
  if (option.id === 'local') return `Only here · ${count(option.open_tasks)}`;
  if (option.access === 'none') return 'Not connected';
  const account = option.account ? `${option.account} · ` : '';
  return `${account}${option.open_tasks > 0 || option.access === 'write' ? count(option.open_tasks) : 'Janus may not change it yet'}`;
};

const OptionRow: React.FC<{ option: TaskBackendOption; isChosen: boolean; disabled: boolean; onPick: () => void }> = ({
  option,
  isChosen,
  disabled,
  onPick,
}) => {
  const id = `task-home-${option.id}`;
  return (
    <li className="flex min-h-14 items-center gap-3 border-b border-gray-200 py-2 last:border-0 dark:border-gray-700">
      <input
        type="radio"
        name="task-home"
        id={id}
        checked={isChosen}
        disabled={disabled || option.access !== 'write'}
        onChange={onPick}
        className="h-5 w-5 shrink-0 accent-primary"
      />
      <label htmlFor={id} className="min-w-0 flex-1">
        <span className="block font-semibold">{option.label}</span>
        <span className="block break-words text-[13px] text-gray-500 dark:text-gray-400">{describe(option)}</span>
      </label>
      {option.access !== 'write' && <AllowButton option={option} />}
    </li>
  );
};

/** What is still on its way, and what was left behind. */
const State: React.FC<{ backends: TaskBackends; left: TaskBackendOption[]; onMove: () => void }> = ({ backends, left, onMove }) => {
  if (backends.chosen === null) {
    return <p>Not chosen yet: new tasks stay in Janus, and tasks from elsewhere can only be read.</p>;
  }
  const leftCount = left.reduce((total, option) => total + option.open_tasks, 0);
  return (
    <>
      <TaskSyncStatus backends={backends} canSync />
      {backends.error && <SyncProblem message={backends.error} />}
      {backends.unsent > 0 && (
        <p role="status">
          {backends.unsent === 1 ? '1 change is' : `${backends.unsent} changes are`} still on the way.
        </p>
      )}
      {leftCount > 0 && (
        <p className="flex flex-wrap items-center gap-x-3">
          {count(leftCount)} still in {left.map((option) => option.label).join(' and ')}, out of sight.
          <button type="button" onClick={onMove} className="min-h-9 font-semibold underline underline-offset-2">
            Move here
          </button>
        </p>
      )}
    </>
  );
};

/** The one place all tasks live in: Janus, or a to-do service that both sides keep equal. Hidden without a choice to make. */
export const TaskHomeCard: React.FC = () => {
  const queryClient = useQueryClient();
  const frame = useRef<HTMLDivElement>(null);
  const { data: backends } = useTaskBackends();
  const [picked, setPicked] = useState<TaskBackendId | null>(null);
  const [wanted, setWanted] = useState(takeWanted);
  /** The wanted place once the sign-in allowed it, when no open tasks elsewhere raise a question first. */
  const [allowed, setAllowed] = useState<TaskBackendId | null>(null);

  const choose = useMutation({
    mutationFn: async (choice: TaskBackendChoice) => (await taskBackendsApi.choose(choice)).data,
    onSuccess: async () => {
      setPicked(null);
      await Promise.all(
        [...PLAN_QUERY_KEYS, ['planner-accounts']].map((queryKey) => queryClient.invalidateQueries({ queryKey }))
      );
    },
    onError: () => setPicked(null),
  });

  const { mutate: chooseNow } = choose;
  useEffect(() => {
    if (allowed) chooseNow({ backend: allowed, move: false, delete_originals: false });
  }, [allowed, chooseNow]);

  const isOffered = (backends?.options.length ?? 0) > 1;
  useEffect(() => {
    if (isOffered && window.location.hash === '#task-home') frame.current?.scrollIntoView({ block: 'start' });
  }, [isOffered]);

  if (!backends || !isOffered) return null;
  const originsFor = (id: TaskBackendId) => backends.options.filter((option) => option.id !== id && option.open_tasks > 0);
  const pick = (id: TaskBackendId) => {
    choose.reset();
    if (originsFor(id).length > 0) setPicked(id);
    else choose.mutate({ backend: id, move: false, delete_originals: false });
  };
  // Back from the sign-in: the pick goes on right away, with the question about open tasks if there are any.
  if (wanted) {
    setWanted(null);
    const option = backends.options.find(({ id }) => id === wanted);
    if (option?.access === 'write' && backends.chosen !== option.id) {
      if (originsFor(option.id).length > 0) setPicked(option.id);
      else setAllowed(option.id);
    }
  }
  const target = backends.options.find((option) => option.id === picked);

  return (
    <div ref={frame} id="task-home" className="scroll-mt-20">
      <Card>
        <CardHeader>
          <h2 className="flex items-center gap-2 text-lg font-bold">
            <ListChecks size={20} className="text-primary" aria-hidden="true" />
            Where your tasks live
          </h2>
        </CardHeader>
        <CardContent className="space-y-3 text-sm">
          <p>All your tasks go to one place. Janus and that place always show the same.</p>
          <ul role="radiogroup" aria-label="Where your tasks live">
            {backends.options.map((option) => (
              <OptionRow
                key={option.id}
                option={option}
                isChosen={backends.chosen === option.id}
                disabled={choose.isPending}
                onPick={() => pick(option.id)}
              />
            ))}
          </ul>
          <State
            backends={backends}
            left={backends.chosen ? originsFor(backends.chosen) : []}
            onMove={() => setPicked(backends.chosen)}
          />
          {choose.isError && (
            <p role="alert" className="text-red-600 dark:text-red-400">
              {requestErrorMessage(choose.error, 'That could not be saved. Please try again.')}
            </p>
          )}
        </CardContent>
      </Card>
      {target && (
        <MoveTasksDialog
          target={target}
          origins={originsFor(target.id)}
          isChosen={backends.chosen === target.id}
          isPending={choose.isPending}
          onChoose={(choice) => choose.mutate({ backend: target.id, ...choice })}
          onCancel={() => setPicked(null)}
        />
      )}
    </div>
  );
};
