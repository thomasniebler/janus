import { expect, test } from './fixtures';

// Settings stay short on a phone: help behind a question mark, a folded menu, folded tool categories.
test.use({ asThrowawayUser: true, viewport: { width: 390, height: 844 }, hasTouch: true });

test.describe('Settings on a phone', () => {
  for (const shell of ['v1', 'v2', 'v3', 'v4', 'v5']) {
    test(`opens inside the screen and closes again in shell ${shell}`, async ({ page }) => {
      await page.goto(`/settings?tab=tools&ui=${shell}`);
      const button = page.getByRole('button', { name: 'Help: Built-in Janus tools' });
      const help = page.getByRole('region', { name: 'Help: Built-in Janus tools' });
      await expect(button).toBeVisible();
      await expect(help).toHaveCount(0);

      await button.tap();
      await expect(help).toContainText('with nobody watching');
      await expect(help).toBeInViewport({ ratio: 1 });

      await page.getByRole('heading', { name: 'Tools and Connections' }).tap();
      await expect(help).toHaveCount(0);
    });
  }

  test('leaves no settings page wider than the phone', async ({ page }) => {
    for (const tab of ['character', 'tools', 'runtime', 'skills']) {
      await page.goto(`/settings?tab=${tab}&ui=v2`);
      await expect(page.getByRole('button', { name: /^Help: / }).first()).toBeVisible();
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
    }
  });

  for (const shell of ['v1', 'v2', 'v3', 'v4', 'v5']) {
    test(`keeps the navigation above a settings page short in shell ${shell}`, async ({ page }) => {
      await page.goto(`/settings?tab=connections&ui=${shell}`);
      const subTabs = page.getByRole('tablist', { name: 'Connections sections' });
      await expect(subTabs).toBeVisible();
      // One row of sub-tabs, and the page itself starts in the upper third of the screen.
      const box = await subTabs.boundingBox();
      expect(box!.height).toBeLessThan(50);
      expect(box!.y + box!.height).toBeLessThan(844 / 3);

      const menu = page.getByRole('button', { name: /^Settings sections:/ });
      await menu.tap();
      for (const tab of await page.getByRole('tablist', { name: 'Settings sections' }).getByRole('tab').all()) {
        await expect(tab).toBeInViewport({ ratio: 1 });
      }
    });
  }

  test('shows the settings content without scrolling past the menu', async ({ page }) => {
    await page.goto('/settings?tab=tools&ui=v2');
    const menu = page.getByRole('button', { name: /^Settings sections:/ });
    await expect(menu).toContainText('Tools & Safety');
    await expect(page.getByRole('heading', { name: 'Tools and Connections' })).toBeInViewport();
    // The categories start folded; a tap opens one.
    await expect(page.getByLabel('Messaging general settings')).toBeHidden();
    await page.getByRole('heading', { name: 'Messaging', exact: true }).tap();
    await expect(page.getByLabel('Messaging general settings')).toBeVisible();

    await menu.tap();
    await page.getByRole('tab', { name: 'Security' }).tap();
    await expect(page).toHaveURL(/tab=security/);
    await expect(menu).toContainText('Security');
    await expect(page.getByRole('tab')).toHaveCount(0);
  });
});
