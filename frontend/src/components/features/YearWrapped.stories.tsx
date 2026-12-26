import type { Meta, StoryObj } from '@storybook/react';
import { MemoryRouter } from 'react-router-dom';
import { expect, userEvent, within } from 'storybook/test';
import type { YearWrappedStory } from '../../lib/yearReviewApi';
import { withQueryData } from '../../test/storybookQueryClient';
import { makeYearWrapped } from './yearInReviewFixtures';
import { YearWrapped } from './YearWrapped';

const seeded = (story: YearWrappedStory) =>
  withQueryData((queryClient) => queryClient.setQueryData(['year-wrapped', 2026, 'UTC'], story));

const meta = {
  title: 'Features/YearWrapped',
  component: YearWrapped,
  args: { year: 2026, timezone: 'UTC' },
  decorators: [
    (Story) => (
      <MemoryRouter>
        <div className="p-4">
          <Story />
        </div>
      </MemoryRouter>
    ),
  ],
} satisfies Meta<typeof YearWrapped>;

export default meta;

type Story = StoryObj<typeof meta>;

/** Nothing written yet: the card says what the model gets before anything is sent. */
export const NotWritten: Story = {
  decorators: [withQueryData(() => undefined)],
};

/** The story is open on its second slide. */
export const Open: Story = {
  decorators: [seeded(makeYearWrapped())],
  play: async ({ canvasElement }) => {
    await userEvent.click(within(canvasElement).getByRole('button', { name: 'Open story' }));
    const dialog = within(await within(document.body).findByRole('dialog'));
    await expect(dialog.getByText('The year of the roof')).toBeInTheDocument();
    await userEvent.click(dialog.getByRole('button', { name: 'Next' }));
    await expect(dialog.getByText('emails sorted')).toBeInTheDocument();
  },
};

/** The model failed: the numbers stay, the words are missing. */
export const NumbersOnly: Story = {
  decorators: [
    seeded(
      makeYearWrapped({
        headline: null,
        opening: null,
        closing: null,
        topics: makeYearWrapped().topics.map((topic) => ({ ...topic, line: null })),
        error: 'Janus cannot reach the configured LLM provider. Check the provider URL and service availability.',
      })
    ),
  ],
  play: async ({ canvasElement }) => {
    await userEvent.click(within(canvasElement).getByRole('button', { name: 'Open story' }));
    await expect(await within(document.body).findByText(/Only the numbers this time/)).toBeInTheDocument();
  },
};
