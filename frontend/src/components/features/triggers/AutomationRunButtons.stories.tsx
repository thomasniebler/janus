import type { Meta, StoryObj } from '@storybook/react';
import { fn } from 'storybook/test';
import { AutomationRunButtons } from './AutomationRunButtons';

const meta = {
  title: 'Features/Triggers/AutomationRunButtons',
  component: AutomationRunButtons,
  args: { isBuiltin: false, running: false, trying: false, onRun: fn(), onTry: fn() },
} satisfies Meta<typeof AutomationRunButtons>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Ready: Story = {};

export const Trying: Story = { args: { trying: true } };

/** A built-in automation cannot be tried: only Run now is shown. */
export const BuiltIn: Story = { args: { isBuiltin: true } };
