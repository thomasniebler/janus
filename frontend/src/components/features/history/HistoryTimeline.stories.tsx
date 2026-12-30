import type { Meta, StoryObj } from '@storybook/react';
import { MemoryRouter } from 'react-router-dom';
import { expect, userEvent, within } from 'storybook/test';

import { historyApi } from '../../../lib/historyApi';
import { withApiOverride, withQueryData } from '../../../test/storybookQueryClient';
import { HistoryTimeline } from './HistoryTimeline';
import { TIMELINE_NOW, timelineTopics } from './historyFixtures';

const context = async () =>
  ({
    data: {
      decision: timelineTopics[0].decisions[0],
      conversation_id: 1,
      message_id: 2,
      messages: [
        { id: 1, role: 'assistant', content: 'The train takes 19 hours, the car 16.', created_at: '2026-11-30T08:59:00Z' },
        { id: 2, role: 'user', content: 'Then we go by train.', created_at: '2026-11-30T09:00:00Z' },
      ],
    },
  }) as Awaited<ReturnType<typeof historyApi.context>>;

const meta: Meta<typeof HistoryTimeline> = {
  title: 'Features/HistoryTimeline',
  component: HistoryTimeline,
  args: { topics: timelineTopics, days: 90, filter: { decisions: true, openOnly: false }, now: TIMELINE_NOW },
  decorators: [
    (Story) => (
      <MemoryRouter>
        <Story />
      </MemoryRouter>
    ),
    withApiOverride(historyApi, 'context', context),
    withQueryData(),
  ],
};

export default meta;
type Story = StoryObj<typeof HistoryTimeline>;

/** Bars by state; pressing one shows the topic, and a decision unfolds the messages around it. */
export const TopicsAndDecisions: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    const rows = canvas.getAllByTestId('timeline-row');
    await expect(rows).toHaveLength(3);
    await userEvent.click(rows[1]);
    await expect(rows[1]).toHaveAttribute('aria-pressed', 'true');
    await userEvent.click(rows[0]);
    const decision = canvas.getAllByRole('button', { name: /Go by train, not by car/ })[0];
    await userEvent.click(decision);
    await expect(await canvas.findAllByText('Then we go by train.')).not.toHaveLength(0);
  },
};

/** Without the decisions, and only what is still open. */
export const OpenOnly: Story = {
  args: { filter: { decisions: false, openOnly: true } },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getAllByTestId('timeline-row')).toHaveLength(1);
  },
};

/** Nothing happened in the time shown. */
export const Empty: Story = { args: { topics: [] } };

/** On a phone the topics are a list by month. */
export const OnAPhone: Story = { globals: { viewport: { value: 'mobile1' } } };
