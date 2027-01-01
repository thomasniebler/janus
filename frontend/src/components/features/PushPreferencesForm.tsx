import React from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { pushApi, type PushPreferences } from '../../lib/pushApi';
import { Select } from '../ui/Input';

const preferencesQueryKey = ['push', 'preferences'] as const;
const HOURS = Array.from({ length: 24 }, (_, hour) => hour);
/** The day's limits on offer; 0 means none. */
const LIMITS = [0, 10, 20, 30, 50, 100];
const formatHour = (hour: number): string => `${String(hour).padStart(2, '0')}:00`;

const SWITCHES = [
  ['replies', 'Answers', 'Janus finished an answer while you were not looking at the chat.'],
  ['questions', 'Open questions', 'A question in a thread that you have not answered.'],
  ['tasks', 'Due tasks', 'At the due time, or in the morning for a task with only a date.'],
  ['mail', 'Important mail', 'New mail that Janus rated as important.'],
  ['remind', 'Keep reminding me', 'Repeats approvals, questions and due tasks after 1 hour, 3 more hours, and then daily for 3 days.'],
] as const;

/** What the devices are notified about besides the action inbox, and when they stay quiet. Saves each change at once. */
export const PushPreferencesForm: React.FC = () => {
  const queryClient = useQueryClient();
  const { data: saved, isError } = useQuery({
    queryKey: preferencesQueryKey,
    queryFn: async () => (await pushApi.preferences()).data,
  });
  const save = useMutation({
    mutationFn: async (next: PushPreferences) => (await pushApi.updatePreferences(next)).data,
    onSuccess: (next) => queryClient.setQueryData(preferencesQueryKey, next),
  });

  if (isError) {
    return (
      <p role="alert" className="text-sm text-red-600 dark:text-red-400">
        Could not load what you are notified about.
      </p>
    );
  }
  if (!saved) return null;
  const shown = save.isPending ? save.variables : saved;
  const change = (patch: Partial<PushPreferences>) => save.mutate({ ...saved, ...patch });

  return (
    <fieldset className="space-y-4 border-t border-gray-200 pt-4 dark:border-gray-700" disabled={save.isPending}>
      <legend className="sr-only">What you are notified about</legend>
      <p className="text-sm text-gray-500 dark:text-gray-400">
        Approvals and everything else in the action inbox always arrive. Also notify me about:
      </p>
      <div className="space-y-3">
        {SWITCHES.map(([key, label, hint]) => (
          <label key={key} className="flex items-start gap-3 text-sm">
            <input
              type="checkbox"
              aria-label={label}
              checked={shown[key]}
              onChange={(event) => change({ [key]: event.target.checked })}
              className="mt-0.5 h-4 w-4 shrink-0 rounded border-gray-300 text-primary focus:ring-primary"
            />
            <span>
              <span className="font-medium">{label}</span>
              <span className="block text-xs text-gray-500 dark:text-gray-400">{hint}</span>
            </span>
          </label>
        ))}
      </div>
      <div className="grid grid-cols-2 gap-4">
        <Select
          label="Quiet from"
          value={shown.quiet_start_hour}
          onChange={(event) => change({ quiet_start_hour: Number(event.target.value) })}
        >
          {HOURS.map((hour) => (
            <option key={hour} value={hour}>
              {formatHour(hour)}
            </option>
          ))}
        </Select>
        <Select
          label="Quiet until"
          value={shown.quiet_end_hour}
          onChange={(event) => change({ quiet_end_hour: Number(event.target.value) })}
        >
          {HOURS.map((hour) => (
            <option key={hour} value={hour}>
              {formatHour(hour)}
            </option>
          ))}
        </Select>
      </div>
      <p className="text-xs text-gray-500 dark:text-gray-400">
        {shown.quiet_start_hour === shown.quiet_end_hour
          ? 'No quiet time: notifications arrive day and night.'
          : `Nothing arrives in the quiet hours (${shown.timezone} time); Janus catches up afterwards.`}
      </p>
      <Select
        label="At most per day"
        value={LIMITS.includes(shown.daily_limit) ? shown.daily_limit : 30}
        onChange={(event) => change({ daily_limit: Number(event.target.value) })}
      >
        {LIMITS.map((limit) => (
          <option key={limit} value={limit}>
            {limit === 0 ? 'No limit' : `${limit} notifications`}
          </option>
        ))}
      </Select>
      <p className="text-xs text-gray-500 dark:text-gray-400">
        Quiet hours and the limit also hold for Telegram and WhatsApp messages from your automations. What is held
        back waits in Waiting for you; Telegram gets it in one message afterwards. Urgent messages and answers to
        your own messages always arrive.
      </p>
      {save.isError && (
        <p role="alert" className="text-sm text-red-600 dark:text-red-400">
          Could not save the change.
        </p>
      )}
    </fieldset>
  );
};
