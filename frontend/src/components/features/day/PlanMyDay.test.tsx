import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { dayPlanApi, type DayPlan } from '../../../lib/dayPlanApi';
import { PlanMyDay } from './PlanMyDay';
import { dayPlanLine } from './dayPlanLine';

vi.mock('../../../lib/dayPlanApi', () => ({ dayPlanApi: { plan: vi.fn() } }));

const block = (id: number) => ({ id, suggestion_type: 'event', status: 'pending', title: `Time for: task ${id}` }) as DayPlan['blocks'][number];
const planOf = (blocks: number, due: number, withoutRoom = 0): DayPlan => ({
  blocks: Array.from({ length: blocks }, (_, index) => block(index + 1)), due, without_room: withoutRoom,
});

const renderButton = () => {
  const client = new QueryClient();
  const invalidated = vi.spyOn(client, 'invalidateQueries');
  render(<QueryClientProvider client={client}><PlanMyDay /></QueryClientProvider>);
  return invalidated;
};

describe('PlanMyDay', () => {
  beforeEach(() => {
    vi.mocked(dayPlanApi.plan).mockReset();
  });

  it('says what the plan came to', () => {
    expect(dayPlanLine(planOf(0, 0))).toBe('Nothing is due today, so there is nothing to plan.');
    expect(dayPlanLine(planOf(1, 1))).toBe('I suggest 1 time block for today. Add or skip each under Suggestions.');
    expect(dayPlanLine(planOf(3, 5, 2))).toBe('I suggest 3 time blocks for today. Add or skip each under Suggestions. 2 tasks find no free time before 18:00.');
    expect(dayPlanLine(planOf(0, 1, 1))).toBe('1 task finds no free time before 18:00.');
    expect(dayPlanLine(planOf(0, 2))).toBe('Everything due today is planned or was skipped.');
  });

  it('asks for the plan, says the result and shows the new suggestions', async () => {
    vi.mocked(dayPlanApi.plan).mockResolvedValue({ data: planOf(2, 2) } as never);
    const invalidated = renderButton();
    await userEvent.setup().click(screen.getByRole('button', { name: 'Plan my day' }));
    expect(await screen.findByRole('status')).toHaveTextContent('I suggest 2 time blocks for today.');
    expect(invalidated).toHaveBeenCalledWith({ queryKey: ['planner'] });
  });

  it('says when the day could not be planned', async () => {
    vi.mocked(dayPlanApi.plan).mockRejectedValue(new Error('offline'));
    renderButton();
    await userEvent.setup().click(screen.getByRole('button', { name: 'Plan my day' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('The day could not be planned.');
  });
});
