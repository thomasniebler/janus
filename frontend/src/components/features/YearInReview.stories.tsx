import type { Meta, StoryObj } from '@storybook/react';
import { MemoryRouter } from 'react-router-dom';
import { expect, userEvent, within } from 'storybook/test';
import type { YearReview } from '../../lib/yearReviewApi';
import { withQueryData } from '../../test/storybookQueryClient';
import { browserTimezone } from './triggers/triggerDefinitionQueries';
import { YearInReview } from './YearInReview';
import { makeYearReview, manyThemes } from './yearInReviewFixtures';

const seeded = (review: YearReview) =>
  withQueryData((queryClient) => queryClient.setQueryData(['year-review', 'current', browserTimezone()], review));

const meta = {
  title: 'Features/YearInReview',
  component: YearInReview,
  decorators: [
    (Story) => (
      <MemoryRouter>
        <div className="p-4">
          <Story />
        </div>
      </MemoryRouter>
    ),
  ],
} satisfies Meta<typeof YearInReview>;

export default meta;

type Story = StoryObj<typeof meta>;

/** Three themes; the busiest one is open, and selecting another switches the timeline. */
export const FullYear: Story = {
  decorators: [seeded(makeYearReview())],
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.click(canvas.getByRole('button', { name: 'Conference talk' }));
    await expect(canvas.getByText('Your talk was accepted')).toBeVisible();
    await userEvent.click(canvas.getByRole('button', { name: 'House renovation' }));
  },
};

/** More themes than fit: the rest is behind "Show all". */
export const ManyTopics: Story = {
  decorators: [seeded(makeYearReview({ themes: manyThemes(14) }))],
};

/** A year without topics or finished planner items. */
export const EmptyYear: Story = {
  decorators: [seeded(makeYearReview({ themes: [], available_years: [2026] }))],
};
