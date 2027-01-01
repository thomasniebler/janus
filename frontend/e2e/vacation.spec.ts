import { expect, test } from './fixtures';
import { answerConfirm } from './helpers';

/** `YYYY-MM-DD` in this machine's (and so the browser's) time zone. */
const day = (offset: number) => {
  const date = new Date();
  date.setDate(date.getDate() + offset);
  return [date.getFullYear(), date.getMonth() + 1, date.getDate()].map((part) => String(part).padStart(2, '0')).join('-');
};

/**
 * Vacation mode (Automations -> Daily briefing, and the Day page's notice). Each test runs as its own
 * throwaway user, so nobody else's notifications are paused.
 */
test.describe('Vacation mode', () => {
  test.use({ asThrowawayUser: true });

  test('starts today, shows on the Day page, can be extended, and ends on request', async ({ page }) => {
    await page.goto('/automations?tab=briefing');
    await expect(page.getByRole('heading', { name: 'Vacation Mode' })).toBeVisible();
    await expect(page.getByText(/Urgent alerts cannot be sent: turn on WhatsApp alerts/)).toBeVisible();

    await page.getByLabel('First day away').fill(day(0));
    await page.getByLabel('Last day away').fill(day(3));
    await page.getByRole('button', { name: 'Plan vacation' }).click();
    await expect(page.getByText(/^You are away:/)).toBeVisible();
    await expect(page.getByLabel('First day away')).toBeDisabled();

    await page.getByLabel('Last day away').fill(day(5));
    // The message of the first save may still be on screen, so wait for this save itself.
    const saved = page.waitForResponse((response) => response.request().method() === 'PATCH' && response.ok());
    await page.getByRole('button', { name: 'Save dates' }).click();
    await saved;
    await expect(page.getByRole('status').filter({ hasText: 'Vacation mode updated.' })).toBeVisible();
    await page.reload();
    await expect(page.getByLabel('Last day away')).toHaveValue(day(5));

    await page.goto('/day');
    const banner = page.getByRole('region', { name: 'Vacation mode' });
    await expect(banner).toContainText('Vacation mode is on until');
    await expect(banner).toContainText('Nothing is held for your digest yet.');
    await banner.getByRole('button', { name: 'End now' }).click();
    await answerConfirm(page, 'End vacation now?', 'End vacation');
    await expect(page.getByText(/Vacation mode is on until/)).toHaveCount(0);
  });

  test('plans and cancels a later vacation, and keeps the VIP senders', async ({ page }) => {
    await page.goto('/automations?tab=briefing');
    await page.getByLabel('First day away').fill(day(10));
    await page.getByLabel('Last day away').fill(day(14));
    await page.getByRole('button', { name: 'Plan vacation' }).click();
    await expect(page.getByText(/^Planned:/)).toBeVisible();

    // A planned vacation does not interrupt the Day page.
    await page.goto('/day');
    await expect(page.getByRole('heading', { name: 'Day', level: 1 })).toBeVisible();
    await expect(page.getByRole('region', { name: 'Vacation mode' })).toHaveCount(0);

    await page.goto('/automations?tab=briefing');
    await page.getByRole('button', { name: 'Cancel vacation' }).click();
    await expect(page.getByRole('button', { name: 'Plan vacation' })).toBeVisible();

    await page.getByLabel('VIP senders').fill('Mum, @school.example');
    await page.getByRole('button', { name: 'Save VIP senders' }).click();
    await expect(page.getByRole('status').filter({ hasText: 'VIP senders saved.' })).toBeVisible();
    await page.reload();
    await expect(page.getByLabel('VIP senders')).toHaveValue('Mum, @school.example');
  });
});
