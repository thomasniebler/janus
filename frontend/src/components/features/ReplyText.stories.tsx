import type { Meta, StoryObj } from '@storybook/react';
import { expect, within } from 'storybook/test';

import { ReplyText } from './ReplyText';

const NOTES = [
  'I will check your mail about the trip first, then your calendar.',
  'Found three mails, the hotel is confirmed for 14 to 16 January. Next: the calendar.',
];
const ANSWER = 'The trip works if you take the **11:03** train.\n\nYour 9:00 meeting can stay.\n\n- Leaves 11:03, arrives 14:21\n- Hotel from 15:00';
const CONTENT = [...NOTES, ANSWER].join('\n\n');
const STEP_ENDS = [NOTES[0].length, NOTES[0].length + 2 + NOTES[1].length];

const meta: Meta<typeof ReplyText> = { title: 'Features/ReplyText', component: ReplyText };

export default meta;
type Story = StoryObj<typeof ReplyText>;

/** The notes between the tool calls on their rail, the answer below. */
export const WithSteps: Story = {
  args: { content: CONTENT, stepEnds: STEP_ENDS },
  play: async ({ canvasElement }) => {
    const rail = within(canvasElement).getByRole('list', { name: 'Steps on the way' });
    await expect(within(rail).getAllByRole('listitem')).toHaveLength(2);
    await expect(rail).not.toHaveTextContent('11:03');
  },
};

/** While Janus works, its newest note reads in full strength. */
export const Working: Story = { args: { content: NOTES.join('\n\n'), stepEnds: STEP_ENDS } };

/** A direct answer, or a reply from before steps were kept. */
export const WithoutSteps: Story = {
  args: { content: CONTENT },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).queryByRole('list', { name: 'Steps on the way' })).toBeNull();
  },
};
