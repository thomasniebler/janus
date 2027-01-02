import type { Meta, StoryObj } from '@storybook/react';
import { guitarCoach, practiceCoach, runningCoach } from '../../../test/coachFixtures';
import type { CoachActions } from './coachQuestions';
import { CoachSettings } from './CoachSettings';

const actions: CoachActions = { run: () => {}, running: undefined, done: undefined, error: null };

const meta = {
  title: 'Features/Coaches/CoachSettings',
  component: CoachSettings,
  args: { coach: runningCoach, actions, onDelete: () => {} },
} satisfies Meta<typeof CoachSettings>;

export default meta;

type Story = StoryObj<typeof meta>;

export const WithASheet: Story = {};

export const UnitsPerWeek: Story = { args: { coach: guitarCoach } };

/** A kind of coach without effort and shortening shows only the limit it can reach. */
export const AKindThatAsksLittle: Story = { args: { coach: practiceCoach } };

export const Saved: Story = { args: { actions: { ...actions, done: { kind: 'update', values: {} } } } };
