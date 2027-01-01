import { useState } from 'react';
import type { Meta, StoryObj } from '@storybook/react';
import { expect, fn, userEvent, within } from 'storybook/test';

import { NewEntryForm } from './NewEntryForm';
import { EMPTY_DRAFT } from './topicWords';

const meta = {
  title: 'Features/Topics/NewEntryForm',
  component: NewEntryForm,
  args: { draft: EMPTY_DRAFT, onDraft: fn(), onCreated: fn(), onCancel: fn() },
  render: function Render(args) {
    const [draft, setDraft] = useState(args.draft);
    return <NewEntryForm {...args} draft={draft} onDraft={setDraft} />;
  },
} satisfies Meta<typeof NewEntryForm>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Topic: Story = {};

/** A concept needs only a name. */
export const Concept: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.click(canvas.getByRole('radio', { name: 'Concept' }));
    await expect(canvas.getByRole('button', { name: 'Save concept' })).toBeDisabled();
    await userEvent.type(canvas.getByLabelText('Concept name'), 'Heat pump');
    await expect(canvas.getByRole('button', { name: 'Save concept' })).toBeEnabled();
  },
};
