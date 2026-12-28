import { lastJsonLine, runBackendPython } from './backendSeed';
import { expect, test } from './fixtures';
import { answerConfirm, api } from './helpers';

/*
 * The Day page: the next days with events, tasks and Janus's suggestions. Every test runs as its own
 * throwaway user, so the page shows only what the test created.
 */

/** Mid-day UTC, `days` from today; the browser runs in UTC, so both agree on the day. */
const at = (days: number, hour: number): string => {
  const day = new Date();
  day.setUTCDate(day.getUTCDate() + days);
  day.setUTCHours(hour, 0, 0, 0);
  return day.toISOString();
};

/** A pending change of an event, as the mail extractor leaves it. */
const SEED_EVENT_UPDATE = `
import json
from datetime import timedelta

event = db.get(models.PlannerEvent, int(args[0]))
suggestion = models.PlannerSuggestion(
    user_id=user.id,
    suggestion_type=models.PlannerSuggestionType.EVENT_UPDATE,
    source=models.PlannerItemSource.EMAIL_AGENT,
    title=event.title,
    target_event_id=event.id,
    start_time=event.start_time + timedelta(hours=2),
    end_time=event.end_time + timedelta(hours=2),
    reason="The practice asks for a later time",
    dedupe_key="e2e-day",
)
db.add(suggestion)
db.commit()
print(json.dumps(suggestion.id))
`;

/** Google sources of which one failed, as a sync leaves them while the Tasks API is switched off. */
const ENABLE_PAGE = 'https://console.cloud.google.com/apis/api/tasks.googleapis.com/overview?project=123456789012';
const SEED_DISABLED_API = `
import json
from datetime import UTC, datetime

for name, provider, error in (
    ("Google Calendar", models.Provider.GOOGLE_CALENDAR, None),
    ("Google Tasks", models.Provider.GOOGLE_TASKS, "The Google Tasks API is not enabled. Enable it, then try again: " + args[0]),
):
    db.add(models.PlannerAccount(
        name=name, provider=provider, user_id=user.id, token="x", is_active=True, last_sync_error=error,
        last_sync_at=None if error else datetime.now(UTC),
    ))
db.commit()
print(json.dumps(True))
`;

test.describe('Day', () => {
  test.use({ asThrowawayUser: true, timezoneId: 'UTC' });

  // Regression: the Planner page listed today's events only and said "No events yet" for the rest.
  test('shows the coming days, ticks a task off and takes it back', async ({ page }) => {
    await api(page, 'post', '/api/planner/local/events', { title: 'E2E dentist', start_time: at(1, 10), end_time: at(1, 11) });
    await api(page, 'post', '/api/planner/local/tasks', { title: 'E2E slides', due_at: at(1, 14) });
    await api(page, 'post', '/api/planner/local/tasks', { title: 'E2E late bill', due_at: at(-2, 14) });

    // The former address leads to the page.
    await page.goto('/planner');
    await expect(page).toHaveURL(/\/day$/);
    const tomorrow = page.getByRole('region', { name: /^Tomorrow/ });
    await expect(tomorrow.getByText('E2E dentist')).toBeVisible();
    await expect(page.getByRole('region', { name: 'Overdue' }).getByText('E2E late bill')).toBeVisible();

    await tomorrow.getByRole('checkbox', { name: 'Mark E2E slides done' }).click();
    await expect(tomorrow.getByText('E2E slides')).toHaveCount(0);
    await page.getByRole('button', { name: 'Undo' }).click();
    await expect(tomorrow.getByText('E2E slides')).toBeVisible();

    await tomorrow.getByRole('button', { name: 'Delete E2E dentist' }).click();
    await answerConfirm(page, 'Delete event?', 'Delete');
    await expect(page.getByText('E2E dentist')).toHaveCount(0);
  });

  test('adds a task and an event', async ({ page }) => {
    await page.goto('/day');
    await page.getByLabel('Title').fill('E2E buy milk');
    await page.getByRole('button', { name: 'Add task' }).click();
    await expect(page.getByRole('region', { name: 'No date' }).getByText('E2E buy milk')).toBeVisible();

    await page.getByLabel('Title').fill('E2E lunch');
    await page.getByLabel('When').fill(at(2, 12).slice(0, 16));
    await page.getByRole('button', { name: 'Add event' }).click();
    await expect(page.getByText('E2E lunch')).toBeVisible();
    await page.reload();
    await expect(page.getByText('E2E lunch')).toBeVisible();
  });

  test('names a switched-off Google API with a link to enable it, and stays quiet once hidden', async ({ page, account }) => {
    lastJsonLine<boolean>(await runBackendPython(SEED_DISABLED_API, [ENABLE_PAGE], { as: account.username }));
    await page.goto('/day');
    await expect(page.getByText('The Google Tasks API is not enabled. Enable it, then try again.')).toBeVisible();
    await expect(page.getByRole('link', { name: 'Enable at Google' })).toHaveAttribute('href', ENABLE_PAGE);

    await page.getByRole('button', { name: 'Hide the problem with Google Tasks' }).click();
    await page.reload();
    await expect(page.getByRole('button', { name: 'Sync now' })).toBeVisible();
    await expect(page.getByText(/API is not enabled/)).toHaveCount(0);
  });

  test('moves an event when the change suggested under it is accepted', async ({ page, account }) => {
    const event = await (
      await api(page, 'post', '/api/planner/local/events', { title: 'E2E checkup', start_time: at(1, 9), end_time: at(1, 10) })
    ).json();
    lastJsonLine<number>(await runBackendPython(SEED_EVENT_UPDATE, [event.id], { as: account.username }));

    await page.goto('/day');
    const tomorrow = page.getByRole('region', { name: /^Tomorrow/ });
    await tomorrow.getByRole('button', { name: 'Accept: E2E checkup' }).click();
    await expect(tomorrow.getByRole('group', { name: 'Suggestion: E2E checkup' })).toHaveCount(0);
    const [moved] = await (await page.request.get(`/api/planner/local/events?start=${at(1, 0)}&end=${at(2, 0)}`)).json();
    expect(moved.start_time.slice(0, 13)).toBe(at(1, 11).slice(0, 13));
  });
});
