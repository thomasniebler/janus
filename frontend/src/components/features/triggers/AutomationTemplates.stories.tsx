import type { QueryClient } from '@tanstack/react-query';
import type { Meta, StoryObj } from '@storybook/react';
import { expect, userEvent, within } from 'storybook/test';
import { automationTemplatesApi, automationTemplatesQueryKey, type AutomationTemplate } from '../../../automationTemplatesApi';
import { neverResolving, withApiOverride, withQueryData } from '../../../test/storybookQueryClient';
import { AutomationTemplates } from './AutomationTemplates';

const mail: AutomationTemplate = {
  id: 'unanswered-mail',
  name: 'Follow up on unanswered mail',
  summary:
    'Every weekday morning Janus looks for important mail you still owe an answer and for your own questions nobody answered, and opens one chat with what to do next. It never sends mail itself.',
  objective: 'Call list_waiting_mail.',
  kind: 'schedule',
  schedule: { type: 'daily', time: '08:00', days: [0, 1, 2, 3, 4] },
  event_type: null,
  tools: [
    { id: 'core', name: 'Core', allowed: true },
    { id: 'mail', name: 'Read mail', allowed: true },
    { id: 'memory', name: 'Memory', allowed: false },
  ],
  definition_id: null,
  status: null,
};
const clash: AutomationTemplate = {
  ...mail,
  id: 'calendar-clash',
  name: 'Warn me about calendar clashes',
  summary: 'When a new event appears in your calendar, Janus checks whether it overlaps another one. It never changes the calendar.',
  kind: 'event',
  schedule: null,
  event_type: 'planner.calendar_event_created',
  tools: [{ id: 'calendar', name: 'Calendar', allowed: true }],
};

const seed = (templates: AutomationTemplate[]) => (queryClient: QueryClient) => queryClient.setQueryData(automationTemplatesQueryKey, templates);

const meta = { title: 'Features/Triggers/AutomationTemplates', component: AutomationTemplates } satisfies Meta<typeof AutomationTemplates>;

export default meta;

type Story = StoryObj<typeof meta>;

/** Closed: one line that says how many templates there are. */
export const Closed: Story = { decorators: [withQueryData(seed([mail, clash]))] };

/** Open: each template with when it runs, its tools, and the tool the user switched off for automations. */
export const Open: Story = {
  decorators: [withQueryData(seed([mail, clash])), withApiOverride(automationTemplatesApi, 'use', () => neverResolving())],
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.click(canvas.getByRole('button', { name: 'Show 2' }));
    await expect(canvas.getByText('Warn me about calendar clashes')).toBeInTheDocument();
  },
};

/** One template waits for review, one is approved: neither can be added again. */
export const InUse: Story = {
  decorators: [withQueryData(seed([{ ...mail, definition_id: 7, status: 'proposed' }, { ...clash, definition_id: 8, status: 'approved' }]))],
  play: async ({ canvasElement }) => {
    await userEvent.click(within(canvasElement).getByRole('button', { name: 'Show 2' }));
  },
};
