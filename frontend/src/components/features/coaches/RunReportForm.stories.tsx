import type { Meta, StoryObj } from '@storybook/react';
import { idleActions, measuredSleep, watchCoach } from '../../../test/coachFixtures';
import { RunReportForm } from './RunReportForm';

const meta = {
  title: 'Features/Coaches/RunReportForm',
  component: RunReportForm,
  args: {
    coach: watchCoach, day: '2027-03-04', planned: 45, watch: { minutes: 47, km: 6.8, pulse: 148, time: '18:12' }, isWeek: false, sleep: null,
    actions: idleActions, onCancel: () => {}, cancelLabel: 'Skip',
  },
} satisfies Meta<typeof RunReportForm>;

export default meta;

type Story = StoryObj<typeof meta>;

export const Evening: Story = {};

export const RestDay: Story = { args: { planned: null } };

/** The last day of the week, with enough nights to answer the sleep question. */
export const LastDay: Story = { args: { isWeek: true, sleep: measuredSleep } };
