import type { Page } from '@playwright/test';
import { runBackendPython } from './backendSeed';
import { expect, test } from './fixtures';
import { api } from './helpers';

/* The search field of the whole app: the keyboard opens it, it finds pages and stored things, and a line leads there. */

const SEED = `
from datetime import timedelta
from janus.time_utils import utcnow

account = models.EmailAccount(name="E2E search " + user.username, email=user.username + "@example.org", password="x",
                              imap_server="imap.127.0.0.1.invalid", user_id=user.id, is_active=True)
db.add(account)
db.commit()
db.add(models.EmailRecord(account_id=account.id, message_id=f"<e2e-search-{user.id}@example.org>", subject="E2E closing days in February",
                          sender="Kita <office@kita.example>", snippet="The daycare is closed on 12 and 13 February.",
                          body="Dear parents, the daycare is closed on 12 and 13 February.", priority=models.Priority.IMPORTANT,
                          received_at=utcnow() - timedelta(hours=3)))
db.add(models.PlannerTask(user_id=user.id, title="E2E ask the daycare about summer"))
db.commit()
`;

const username = async (page: Page) => ((await (await api(page, 'get', '/api/auth/me')).json()) as { username: string }).username;

test.describe('Search field', () => {
  test.use({ asThrowawayUser: true, timezoneId: 'UTC', viewport: { width: 1360, height: 860 } });

  test('Ctrl+K finds a stored mail and Enter opens it', async ({ page }) => {
    await runBackendPython(SEED, [], { as: await username(page) });
    await page.goto('/day');
    await expect(page.getByRole('region', { name: 'Mail that matters' })).toBeVisible();

    await page.keyboard.press('Control+k');
    const field = page.getByRole('combobox', { name: 'Search Janus' });
    await expect(field).toBeFocused();
    await field.fill('daycare closed');

    const results = page.getByRole('listbox', { name: 'Results' });
    await expect(results.getByRole('option')).toHaveCount(2);
    await expect(results.getByRole('option').first()).toContainText('E2E closing days in February');
    await expect(results.getByRole('option').first()).toContainText('Mail');
    await expect(results.getByRole('option').nth(1)).toContainText('E2E ask the daycare about summer');

    await page.keyboard.press('Enter');

    await expect(page).toHaveURL(/\/emails\?email=\d+/);
    await expect(page.getByRole('dialog', { name: 'Search' })).toBeHidden();
    await expect(page.getByRole('heading', { name: 'E2E closing days in February', level: 2 })).toBeVisible();
    await expect(page.getByRole('heading', { name: 'Message Content' })).toBeVisible();
  });

  test('the button opens it, a page is found by its name, and Escape closes it', async ({ page }) => {
    await page.goto('/day');
    await page.getByRole('button', { name: 'Search everything' }).first().click();
    const field = page.getByRole('combobox', { name: 'Search Janus' });

    await field.fill('appear');
    await page.getByRole('option', { name: /Appearance/ }).click();
    await expect(page).toHaveURL(/\/settings\?tab=appearance/);

    await page.keyboard.press('Control+k');
    await expect(page.getByRole('combobox', { name: 'Search Janus' })).toHaveValue('');
    await page.keyboard.press('Escape');
    await expect(page.getByRole('dialog', { name: 'Search' })).toBeHidden();
  });
});
