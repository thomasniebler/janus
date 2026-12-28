import React from 'react';
import { Link, useSearchParams } from 'react-router-dom';

import { TaskDetail } from '../components/features/tasks/TaskDetail';
import { TaskList } from '../components/features/tasks/TaskList';
import { Card, CardContent } from '../components/ui/Card';
import { ErrorBoundary } from '../components/ui/ErrorBoundary';
import { HelpTip } from '../components/ui/HelpTip';
import { usePageContext } from '../hooks/usePageContext';
import { pageItem } from '../lib/pageContext';
import { readTaskRef } from '../lib/runtimeTasks';

/**
 * The Tasks page (JAN-204): what the plan-driven runtime did outside chat --
 * trigger runs, automation (definition) runs and delegated child tasks -- with
 * each task's persisted plan steps and tool trace. Live chat turns stay on the
 * Chat page (turn timeline, JAN-316); definitions stay on Settings -> Triggers.
 * The open task lives in the URL (`?kind=trigger&task=<id>`) so it can be linked.
 */
const TasksPage: React.FC = () => {
  const [searchParams] = useSearchParams();
  const selected = readTaskRef(searchParams);
  usePageContext({
    page: 'Agent tasks',
    title: 'Agent Tasks',
    selection: selected ? pageItem('runtime_task', selected.ref_id, `${selected.kind} task`) : null,
  });

  return (
    <div className="space-y-4 md:space-y-6 animate-in fade-in duration-500">
      <div>
        <div className="flex items-center gap-1">
          <h1 className="text-2xl md:text-3xl font-bold tracking-tight">Agent Tasks</h1>
          <HelpTip label="Agent Tasks">
            What Janus ran without you watching. Steps of live chats are in <Link to="/chat">Chat</Link>; automations are in <Link to="/settings?tab=runtime">Settings → Triggers</Link>.
          </HelpTip>
        </div>
      </div>
      <div className="grid gap-4 md:gap-6 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
        <ErrorBoundary title="The task list crashed">
          <TaskList selected={selected} />
        </ErrorBoundary>
        <ErrorBoundary title="The task detail crashed">
          {selected ? (
            <TaskDetail key={`${selected.kind}:${selected.ref_id}`} taskRef={selected} />
          ) : (
            <Card>
              <CardContent>
                <p className="text-sm text-gray-500 dark:text-gray-400">Select a task to see its plan steps and tool trace.</p>
              </CardContent>
            </Card>
          )}
        </ErrorBoundary>
      </div>
    </div>
  );
};

export default TasksPage;
