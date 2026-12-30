import type { Meta, StoryObj } from '@storybook/react';
import { userEvent, within } from 'storybook/test';
import { characterSampleApi } from '../../lib/characterSample';
import { neverResolving, withApiOverride, withQueryData } from '../../test/storybookQueryClient';
import { CharacterSampleCard } from './CharacterSampleCard';

const ask: Story['play'] = async ({ canvasElement }) => {
  await userEvent.click(within(canvasElement).getByRole('button', { name: 'Hear a sample' }));
};

const meta = {
  title: 'Features/CharacterSampleCard',
  component: CharacterSampleCard,
  args: {
    getCharacter: () => ({
      name: 'Janus',
      identity: 'A dry-witted owl.',
      core_values: ['Be useful'],
      non_negotiables: ['Be honest'],
      traits: [],
    }),
  },
} satisfies Meta<typeof CharacterSampleCard>;

export default meta;

type Story = StoryObj<typeof meta>;

export const Default: Story = { decorators: [withQueryData()] };

export const WithReply: Story = {
  decorators: [
    withQueryData(),
    withApiOverride(characterSampleApi, 'get', () =>
      Promise.resolve({ data: { reply: 'Morning. Dentist at ten, then the report for Anna, which will not write itself.' } } as never)
    ),
  ],
  play: ask,
};

export const Asking: Story = {
  decorators: [withQueryData(), withApiOverride(characterSampleApi, 'get', () => neverResolving())],
  play: ask,
};

export const ModelUnavailable: Story = {
  decorators: [
    withQueryData(),
    withApiOverride(characterSampleApi, 'get', () =>
      Promise.resolve({ data: { error: 'Janus cannot reach the configured LLM provider.' } } as never)
    ),
  ],
  play: ask,
};
