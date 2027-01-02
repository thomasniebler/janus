import type { Meta, StoryObj } from '@storybook/react';
import { runRetryApi } from '../../../runRetryApi';
import { neverResolving, withApiOverride } from '../../../test/storybookQueryClient';
import { RunRetryButton } from './RunRetryButton';

const meta = {
  title: 'Features/Triggers/RunRetryButton',
  component: RunRetryButton,
  args: { trigger: { trigger_id: 'run-1', status: 'exhausted' } },
} satisfies Meta<typeof RunRetryButton>;

export default meta;
type Story = StoryObj<typeof meta>;

/** A run that was given up on: click to see it wait for the server. */
export const GivenUp: Story = { decorators: [withApiOverride(runRetryApi, 'retry', () => neverResolving())] };

/** The server refuses, for example because the automation is switched off: click to see the reason. */
export const Refused: Story = {
  decorators: [
    withApiOverride(runRetryApi, 'retry', () =>
      Promise.reject({ response: { data: { detail: 'the automation of this run is switched off' } } }),
    ),
  ],
};

/** Any other run shows nothing. */
export const NotGivenUp: Story = { args: { trigger: { trigger_id: 'run-2', status: 'completed' } } };
