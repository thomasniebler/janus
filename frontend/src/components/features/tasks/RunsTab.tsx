import React, { useEffect, useRef } from 'react';
import { useSearchParams } from 'react-router-dom';

import { usePageContextSection } from '../../../hooks/usePageContext';
import { pageItem } from '../../../lib/pageContext';
import { readTaskRef } from '../../../lib/runtimeTasks';
import { Card, CardContent } from '../../ui/Card';
import { ErrorBoundary } from '../../ui/ErrorBoundary';
import { TaskDetail } from './TaskDetail';
import { TaskList } from './TaskList';

/** The Runs tab of the Automations page: every run and background step, and the one named in the URL. */
export const RunsTab: React.FC = () => {
  const [searchParams] = useSearchParams();
  const selected = readTaskRef(searchParams);
  usePageContextSection({
    selection: selected ? pageItem('runtime_task', selected.ref_id, `${selected.kind} run`) : null,
  });
  // Below `lg` the open run stands above the list; a tap far down the list brings it into view.
  const detail = useRef<HTMLDivElement>(null);
  const selectedId = selected?.ref_id;
  useEffect(() => {
    if (selectedId && window.matchMedia?.('(max-width: 1023px)').matches) detail.current?.scrollIntoView?.({ block: 'start' });
  }, [selectedId]);

  return (
    <div className="grid gap-4 md:gap-6 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
      <ErrorBoundary title="The list of runs crashed">
        <TaskList selected={selected} />
      </ErrorBoundary>
      <div ref={detail} className={selected ? 'order-first scroll-mt-4 lg:order-none' : undefined}>
        <ErrorBoundary title="The run crashed">
          {selected ? (
            <TaskDetail key={`${selected.kind}:${selected.ref_id}`} taskRef={selected} />
          ) : (
            <Card>
              <CardContent>
                <p className="text-sm text-gray-500 dark:text-gray-400">Select a run to see its steps and what it used.</p>
              </CardContent>
            </Card>
          )}
        </ErrorBoundary>
      </div>
    </div>
  );
};
