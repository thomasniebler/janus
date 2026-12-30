import React from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Trash2 } from 'lucide-react';

import { errorDetail } from '../../../lib/errorDetail';
import { runtimeTaskApi, taskRef, type RuntimeTaskSummary } from '../../../lib/runtimeTasks';
import { Button } from '../../ui/Button';

/** Takes a run that has not started out of the queue; nothing for one that runs or is over. */
export const DeleteTaskButton: React.FC<{ task: RuntimeTaskSummary }> = ({ task }) => {
  const queryClient = useQueryClient();
  const remove = useMutation({
    mutationFn: () => runtimeTaskApi.remove(taskRef(task)),
    onSettled: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: ['runtime-tasks'] }),
        queryClient.invalidateQueries({ queryKey: ['runtime-task'] }),
      ]),
  });
  if (!task.can_delete && !remove.isError) return null;
  return (
    <span className="flex items-center gap-2">
      {remove.isError && (
        <span role="alert" className="text-xs text-red-500">
          {errorDetail(remove.error, 'Could not delete this run.')}
        </span>
      )}
      {task.can_delete && (
        <Button
          type="button"
          size="sm"
          variant="ghost"
          className="shrink-0"
          icon={<Trash2 size={13} />}
          aria-label={`Delete ${task.title}`}
          title="Take it out of the queue; it will not run"
          isLoading={remove.isPending}
          onClick={() => remove.mutate()}
        >
          Delete
        </Button>
      )}
    </span>
  );
};
