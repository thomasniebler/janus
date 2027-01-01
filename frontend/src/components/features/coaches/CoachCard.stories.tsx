import type { Meta, StoryObj } from '@storybook/react';
import { guitarCoach, offeredCoach, runningCoach, shortenedCoach, watchCoach } from '../../../test/coachFixtures';
import { withQueryData } from '../../../test/storybookQueryClient';
import { CoachCard } from './CoachCard';

const meta = {
  title: 'Features/Coaches/CoachCard',
  component: CoachCard,
  decorators: [withQueryData()],
} satisfies Meta<typeof CoachCard>;

export default meta;

type Story = StoryObj<typeof meta>;

export const Asking: Story = { args: { coach: runningCoach } };

/** A server with Polar asks once whether there is a watch. */
export const OfferingAWatch: Story = { args: { coach: offeredCoach } };

/** The watch brought today's run; only the feeling is asked. */
export const AfterARun: Story = { args: { coach: watchCoach } };

export const AfterAYellowWeek: Story = { args: { coach: shortenedCoach } };

export const WithoutASheet: Story = { args: { coach: guitarCoach } };

/** Complaints hold the plan back between two questions. */
export const HeldBack: Story = { args: { coach: { ...runningCoach, question: null, on_hold_since: '2027-03-02' } } };

export const SheetNotReadable: Story = {
  args: { coach: { ...runningCoach, question: null, sync_error: 'Google Drive access is missing. Allow it again under Settings → Connections.' } },
};

export const Paused: Story = { args: { coach: { ...runningCoach, status: 'paused', question: null } } };
