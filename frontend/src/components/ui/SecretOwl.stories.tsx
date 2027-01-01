import type { Meta, StoryObj } from '@storybook/react';
import { fireEvent, within } from 'storybook/test';

import { withOwlShell } from '../../test/storybookOwlShell';
import { Owl } from './Owl';
import { SecretOwl } from './SecretOwl';

const meta = {
  title: 'UI/SecretOwl',
  component: SecretOwl,
  args: {
    mood: 'awake',
    className: 'mx-auto block w-64',
    children: (mood) => <Owl mood={mood} time={new Date(2026, 11, 28, 8, 5)} count={2} label="Janus the owl" className="block w-full" />,
  },
  decorators: [withOwlShell('bg-v4-bg')],
  beforeEach: () => localStorage.removeItem('janus.secretOwl'),
} satisfies Meta<typeof SecretOwl>;

export default meta;

type Story = StoryObj<typeof meta>;

/** Until the fifth tap it is an ordinary owl. */
export const Undiscovered: Story = {};

/** Five taps: the secret mode starts with a hoot. */
export const Hooting: Story = {
  play: async ({ canvasElement }) => {
    const owl = within(canvasElement).getByRole('img', { name: 'Janus the owl' });
    for (let tap = 0; tap < 5; tap += 1) await fireEvent.click(owl);
  },
};
