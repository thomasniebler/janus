import { useQuery } from '@tanstack/react-query';
import { z } from 'zod';

import { parseResponse } from './apiValidation';
import api from './httpClient';

const taskBackendSchema = z.enum(['local', 'google', 'microsoft']);

const taskBackendsSchema = z.looseObject({
  chosen: taskBackendSchema.nullable(),
  options: z.array(
    z.looseObject({
      id: taskBackendSchema,
      label: z.string(),
      access: z.enum(['none', 'read', 'write']),
      account: z.string().nullable(),
      open_tasks: z.number(),
    })
  ),
  unsent: z.number(),
  error: z.string().nullable(),
  last_sync_at: z.string().nullable(),
});

const reminderSchema = z.looseObject({
  id: z.number(),
  title: z.string(),
  kind: z.string(),
  due_at: z.string(),
  prepare_for_at: z.string().nullable(),
  notes: z.string().nullable(),
  source_email_id: z.number().nullable(),
  source_subject: z.string().nullable(),
  source_sender: z.string().nullable(),
});

export type TaskBackendId = z.infer<typeof taskBackendSchema>;
export type TaskBackends = z.infer<typeof taskBackendsSchema>;
export type TaskBackendOption = TaskBackends['options'][number];
export type Reminder = z.infer<typeof reminderSchema>;

export interface TaskBackendChoice {
  backend: TaskBackendId;
  move: boolean;
  delete_originals: boolean;
}

/** Where the user's tasks live. */
export const taskBackendsApi = {
  get: () => parseResponse(taskBackendsSchema)(api.get('/api/planner/task-backends')),
  choose: (choice: TaskBackendChoice) => parseResponse(taskBackendsSchema)(api.put('/api/planner/task-backend', choice)),
};

/** What Janus took from mail to remind the user of. */
export const remindersApi = {
  list: () => parseResponse(z.array(reminderSchema))(api.get('/api/planner/reminders')),
  complete: (id: number) => api.post<void>(`/api/planner/reminders/${id}/complete`),
  reopen: (id: number) => api.post<void>(`/api/planner/reminders/${id}/reopen`),
};

export const TASK_BACKENDS_KEY = ['planner', 'task-backends'] as const;
export const REMINDERS_KEY = ['planner', 'reminders'] as const;

/** While tasks are still on their way to the service, it is asked again every few seconds. */
export const useTaskBackends = () =>
  useQuery({
    queryKey: TASK_BACKENDS_KEY,
    queryFn: async () => (await taskBackendsApi.get()).data,
    refetchInterval: ({ state }) => (state.data && state.data.unsent > 0 && !state.data.error ? 3000 : false),
  });

export const useReminders = () =>
  useQuery({ queryKey: REMINDERS_KEY, queryFn: async () => (await remindersApi.list()).data });
