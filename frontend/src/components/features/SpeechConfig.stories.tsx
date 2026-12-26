import type { Meta, StoryObj } from '@storybook/react';
import { withQueryData } from '../../test/storybookQueryClient';
import { speechQueryKey, type SpeechStatus } from '../../speechApi';
import { SpeechConfig } from './SpeechConfig';
import { speechStatus } from './speechFixtures';

const seeded = (status: Partial<SpeechStatus>) => [
  withQueryData((queryClient) => queryClient.setQueryData(speechQueryKey, speechStatus(status))),
];

const meta = {
  title: 'Features/SpeechConfig',
  component: SpeechConfig,
  args: { isAdmin: true },
} satisfies Meta<typeof SpeechConfig>;

export default meta;

type Story = StoryObj<typeof meta>;

/** The browser listens and reads aloud. */
export const Browser: Story = { decorators: seeded({}) };

/** OpenAI listens to German, Gemini answers. */
export const CloudProviders: Story = {
  decorators: seeded({
    speech_provider: 'openai',
    speech_language: 'de-DE',
    speech_ready: true,
    voice_provider: 'gemini',
    voice_ready: true,
  }),
};

/** The provider's key is not stored yet. */
export const KeyMissing: Story = { decorators: seeded({ speech_provider: 'gemini' }) };

/** Everything on the user's own machine. */
export const OwnServer: Story = {
  decorators: seeded({
    speech_provider: 'local',
    speech_ready: true,
    voice_provider: 'local',
    voice_ready: true,
    speech_base_url: 'http://localhost:8000/v1',
  }),
};

/** Somebody without administrator rights sees the choice but cannot change it. */
export const ReadOnly: Story = {
  args: { isAdmin: false },
  decorators: seeded({ speech_provider: 'openai', speech_ready: true }),
};
