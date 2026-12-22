import type { QueryClient } from '@tanstack/react-query';
import type { Meta, StoryObj } from '@storybook/react';
import { vacationApi } from '../../lib/vacationApi';
import type { VacationStatus } from '../../lib/vacationApi';
import { neverResolving, withApiOverride, withQueryData } from '../../test/storybookQueryClient';
import { vacationActive, vacationOff, vacationPeriod, vacationProposed } from '../../test/vacationFixtures';
import { VacationSettings } from './VacationSettings';

const seed = (status: VacationStatus) => (queryClient: QueryClient) => {
  queryClient.setQueryData(['vacation'], status);
};

const meta = {
  title: 'Features/VacationSettings',
  component: VacationSettings,
} satisfies Meta<typeof VacationSettings>;

export default meta;

type Story = StoryObj<typeof meta>;

/** Nothing planned. */
export const Off: Story = {
  decorators: [withQueryData(seed(vacationOff))],
};

/** Away: only the last day can change. */
export const Active: Story = {
  decorators: [withQueryData(seed({ ...vacationActive, vip_senders: 'Mum, @school.example' }))],
};

/** Planned but not begun. */
export const Planned: Story = {
  decorators: [withQueryData(seed({ ...vacationOff, current: { ...vacationPeriod, phase: 'planned' } }))],
};

/** A vacation found in the calendar waits for an answer. */
export const ProposedFromCalendar: Story = {
  decorators: [withQueryData(seed(vacationProposed))],
};

/** Back, the digest is being written. */
export const PreparingDigest: Story = {
  decorators: [withQueryData(seed({ ...vacationActive, current: { ...vacationPeriod, phase: 'preparing_digest' } }))],
};

/** Everything that can keep a source or an alert from working. */
export const Limited: Story = {
  decorators: [withQueryData(seed({
      ...vacationActive,
      alerts_ready: false,
      alerts_problem: 'whatsapp',
      teams_available: false,
      unreadable: ['teams', 'calendar'],
    }))],
};

export const Loading: Story = {
  decorators: [withQueryData(), withApiOverride(vacationApi, 'get', () => neverResolving())],
};

export const LoadFailed: Story = {
  decorators: [withQueryData(), withApiOverride(vacationApi, 'get', () => Promise.reject(new Error('Network error')))],
};
