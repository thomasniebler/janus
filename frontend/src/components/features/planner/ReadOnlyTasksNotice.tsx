import React, { useState } from 'react';
import { Link } from 'react-router-dom';

import { useTaskBackends } from '../../../lib/taskBackendsApi';

const STORAGE_KEY = 'janus.readOnlyTasksNotice';
export const TASK_HOME_PATH = '/settings?tab=connections&sub=calendar#task-home';

const isHidden = () => {
  try {
    return window.localStorage.getItem(STORAGE_KEY) === 'hidden';
  } catch {
    return false;
  }
};

/** Until the user chose where the tasks live, those of a connected service cannot be ticked off: says so once. */
export const ReadOnlyTasksNotice: React.FC<{ className?: string }> = ({ className = '' }) => {
  const [hidden, setHidden] = useState(isHidden);
  const { data } = useTaskBackends();
  const service = data?.options.find((option) => option.id !== 'local' && option.open_tasks > 0);
  if (hidden || !data || data.chosen || !service) return null;
  const hide = () => {
    setHidden(true);
    try {
      window.localStorage.setItem(STORAGE_KEY, 'hidden');
    } catch {
      // Ignore: it then shows again after a reload.
    }
  };
  return (
    <section
      aria-label="Tick off your tasks"
      className={`rounded-xl bg-primary/10 px-4 py-3 text-sm uiv2:rounded-none uiv2:bg-v2-accent-soft uiv3:rounded-md uiv3:bg-v3-accent-soft uiv4:rounded-2xl uiv4:bg-[#ffe7b5] uiv4:text-v4-ink ${className}`}
    >
      <p>
        Tasks from {service.label} can only be read here so far. Keep all your tasks there, or move them to Janus, to tick
        them off.
      </p>
      <p className="mt-1 flex flex-wrap items-center gap-x-4">
        <Link to={TASK_HOME_PATH} className="inline-flex min-h-9 items-center font-semibold underline underline-offset-2">
          Choose where they live
        </Link>
        <button type="button" onClick={hide} className="min-h-9 hover:underline">
          Not now
        </button>
      </p>
    </section>
  );
};
