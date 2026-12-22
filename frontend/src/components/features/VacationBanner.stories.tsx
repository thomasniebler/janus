import type { QueryClient } from '@tanstack/react-query';
import type { Meta, StoryObj } from '@storybook/react';
import { MemoryRouter } from 'react-router-dom';
import type { VacationStatus } from '../../lib/vacationApi';
import { withQueryData } from '../../test/storybookQueryClient';
import { vacationActive, vacationOff, vacationPeriod, vacationProposed } from '../../test/vacationFixtures';
import { VacationBanner } from './VacationBanner';

const seed = (status: VacationStatus) => (queryClient: QueryClient) => {
  queryClient.setQueryData(['vacation'], status);
};

const meta = {
  title: 'Features/VacationBanner',
  component: VacationBanner,
  decorators: [
    (Story) => (
      <MemoryRouter>
        <Story />
      </MemoryRouter>
    ),
  ],
} satisfies Meta<typeof VacationBanner>;

export default meta;

type Story = StoryObj<typeof meta>;

/** Away, with items held for the digest. */
export const Active: Story = {
  decorators: [withQueryData(seed(vacationActive))],
};

/** Away, but WhatsApp alerts are not set up. */
export const ActiveWithoutAlerts: Story = {
  decorators: [withQueryData(seed({ ...vacationActive, alerts_ready: false, alerts_problem: 'whatsapp' }))],
};

/** A vacation found in the calendar. */
export const Proposed: Story = {
  decorators: [withQueryData(seed(vacationProposed))],
};

/** Back, the digest is being written. */
export const PreparingDigest: Story = {
  decorators: [withQueryData(seed({ ...vacationActive, current: { ...vacationPeriod, phase: 'preparing_digest' } }))],
};

/** No vacation: the banner renders nothing. */
export const Off: Story = {
  decorators: [withQueryData(seed(vacationOff))],
};
