import type { Meta, StoryObj } from '@storybook/react';

import { wikiApi } from '../../../api';
import type { WikiSynthesisStatus } from '../../../types';
import { withApiOverride, withQueryData } from '../../../test/storybookQueryClient';
import { TextSettings } from './TextSettings';

const status: WikiSynthesisStatus = {
  enabled: true,
  model: 'ollama/llama3',
  is_cloud: false,
  monthly_token_budget: 2_000_000,
  period: '2026-12',
  tokens_used: 120_000,
};

const meta = { title: 'Features/Topics/TextSettings', component: TextSettings } satisfies Meta<typeof TextSettings>;

export default meta;
type Story = StoryObj<typeof meta>;

export const On: Story = { decorators: [withQueryData((client) => client.setQueryData(['wiki-synthesis'], status))] };

/** A cloud model gets a warning before it is turned on. */
export const CloudModelOff: Story = {
  decorators: [withQueryData((client) => client.setQueryData(['wiki-synthesis'], { ...status, enabled: false, is_cloud: true, model: 'openai/gpt-4o-mini' }))],
};

export const Failed: Story = { decorators: [withApiOverride(wikiApi, 'getSynthesis', () => Promise.reject(new Error('down')))] };
