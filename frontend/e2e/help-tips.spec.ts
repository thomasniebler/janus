import { expect, test } from './fixtures';

// The long explanations sit behind a question mark, and the popup fits a phone in every shell.
test.use({ asThrowawayUser: true, viewport: { width: 390, height: 844 }, hasTouch: true });

test.describe('Help behind a question mark', () => {
  for (const shell of ['v1', 'v2', 'v3', 'v4']) {
    test(`opens inside the screen and closes again in shell ${shell}`, async ({ page }) => {
      await page.goto(`/settings?tab=tools&ui=${shell}`);
      const button = page.getByRole('button', { name: 'Help: Built-in Janus tools' });
      const help = page.getByRole('region', { name: 'Help: Built-in Janus tools' });
      await expect(button).toBeVisible();
      await expect(help).toHaveCount(0);

      await button.tap();
      await expect(help).toContainText('with nobody watching');
      await expect(help).toBeInViewport({ ratio: 1 });

      await page.getByText('All tools at once', { exact: true }).tap();
      await expect(help).toHaveCount(0);
    });
  }

  test('leaves no settings page wider than the phone', async ({ page }) => {
    for (const tab of ['character', 'skills', 'tools', 'runtime']) {
      await page.goto(`/settings?tab=${tab}&ui=v2`);
      await expect(page.getByRole('button', { name: /^Help: / }).first()).toBeVisible();
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
    }
  });
});
