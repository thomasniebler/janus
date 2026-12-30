import type { Meta, StoryObj } from '@storybook/react';
import { expect, fn, userEvent, within } from 'storybook/test';

import type { Episode } from '../../lib/episodeApi';
import { chatThread, questionRow, threadReport, withStillChat } from '../../test/chatFixtures';
import { withQueryData } from '../../test/storybookQueryClient';
import { FinishedLine, FinishedWork, NewDivider } from './FinishedWork';

const episode = (overrides: Partial<Episode>): Episode => ({
  id: 1,
  kind: 'thread',
  title: 'Compare winter tyres',
  result: 'Contact 7, 412 € with fitting',
  happened_at: '2026-12-23T10:00:00Z',
  thread_id: 2,
  first_message_id: null,
  last_message_id: null,
  fade: 0.2,
  fades_at: '2027-01-22T10:00:00Z',
  ...overrides,
});

const tyres = chatThread({ id: 2, title: 'Compare winter tyres', state: 'done', done_at: '2026-12-23T10:00:00Z' });
const library = chatThread({
  id: 3,
  title: 'Renew the library card?',
  origin: 'janus',
  report: threadReport({ created_at: '2026-12-20T09:00:00Z', ui_blocks: [questionRow()] }),
});
const episodes = [
  episode({ id: 4, kind: 'section', thread_id: null, first_message_id: 3, last_message_id: 8, title: 'Renew the passport', result: 'new one valid until 2036', happened_at: '2026-12-04T10:00:00Z', fade: 0.85 }),
  episode({ id: 1 }),
  episode({ id: 5, kind: 'section', thread_id: null, first_message_id: 30, last_message_id: 34, title: 'Sort the receipts', result: '38 sorted, two without a date', happened_at: '2026-12-27T10:00:00Z', fade: 0.05 }),
];

const meta: Meta<typeof FinishedWork> = {
  title: 'Features/FinishedWork',
  component: FinishedWork,
  args: { episodes, questions: [library], threads: [tyres, library], onOpenThread: fn() },
  decorators: [
    (Story) => (
      <div className="max-w-xl">
        <Story />
      </div>
    ),
    withStillChat(),
    withQueryData(),
  ],
};

export default meta;
type Story = StoryObj<typeof FinishedWork>;

/** Finished work dims with its age; a question that still waits does not. */
export const FadingLinesAndAnOpenQuestion: Story = {
  play: async ({ args, canvasElement }) => {
    const canvas = within(canvasElement);
    const [oldest, , newest] = canvas.getAllByTestId('finished-line');
    await expect(Number(oldest.style.opacity)).toBeLessThan(Number(newest.style.opacity));
    await userEvent.click(canvas.getByRole('button', { name: 'Open thread: Compare winter tyres' }));
    await expect(args.onOpenThread).toHaveBeenCalledWith(tyres);
    await userEvent.click(canvas.getByText(/Still open from/));
    await expect(args.onOpenThread).toHaveBeenCalledWith(library);
  },
};

/** Only the newest few show at first. */
export const ManyLines: Story = {
  args: {
    questions: [],
    episodes: Array.from({ length: 9 }, (_, index) =>
      episode({ id: 10 + index, kind: 'section', thread_id: null, title: `Finished subject ${index + 1}`, fade: 1 - index / 9 })
    ),
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getAllByTestId('finished-line')).toHaveLength(5);
    await userEvent.click(canvas.getByRole('button', { name: '4 more finished things' }));
    await expect(canvas.getAllByTestId('finished-line')).toHaveLength(9);
  },
};

export const OnlyAnOpenQuestion: Story = { args: { episodes: [] } };

/** Nothing finished lately and nothing open: nothing is shown. */
export const Nothing: Story = { args: { episodes: [], questions: [] } };

export const OneLineAlmostGone: StoryObj<typeof FinishedLine> = {
  render: () => <FinishedLine title="Renew the passport" result="new one valid until 2036" date="2026-12-04T10:00:00Z" fade={1} action="Open thread" onPress={fn()} />,
};

export const WhereTheNewPartBegins: StoryObj<typeof NewDivider> = {
  render: () => <NewDivider count={3} since="since yesterday" />,
};
