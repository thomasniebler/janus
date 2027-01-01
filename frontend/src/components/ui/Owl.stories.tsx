import type { Meta, StoryObj } from '@storybook/react';

import { withOwlShell } from '../../test/storybookOwlShell';
import { Owl } from './Owl';

const meta = {
  title: 'UI/Owl',
  component: Owl,
  args: { mood: 'awake', time: new Date(2026, 11, 28, 8, 5), count: 2, label: 'Janus the owl', className: 'w-64' },
  decorators: [withOwlShell('bg-v4-bg')],
} satisfies Meta<typeof Owl>;

export default meta;

type Story = StoryObj<typeof meta>;

/** The left eye is a clock, the right eye counts what waits for the user. */
export const Awake: Story = {};
export const ManyQuestions: Story = { args: { count: 12 } };
export const Alert: Story = { args: { mood: 'alert' } };
export const Thinking: Story = { args: { mood: 'thinking' } };
export const Ruffled: Story = { args: { mood: 'ruffled' } };
export const Happy: Story = { args: { mood: 'happy' } };
export const Asleep: Story = { args: { mood: 'asleep' } };
export const Sick: Story = { args: { mood: 'sick' } };
/** In the secret mode (`SecretOwl`). */
export const Wild: Story = { args: { mood: 'wild' } };
/** Without its belly, as it looks over the edge of a page. */
export const Peeking: Story = { args: { peeking: true, className: 'w-32' } };
