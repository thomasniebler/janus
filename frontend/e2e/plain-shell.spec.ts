import { expect, test } from './fixtures';
import { api } from './helpers';

// UIv5 "Plain": pages on the left, the owl over the top edge, the chat as a broad column on a wide
// screen. On a phone the chat is its own page and is not repeated under the others.
test.describe('Plain shell (UIv5)', () => {
  test.use({ asThrowawayUser: true });

  test.beforeEach(async ({ page }) => {
    await api(page, 'patch', '/api/auth/me/ui-preference', { ui_version: 'v5' });
  });

  test.describe('on a wide screen', () => {
    test.use({ viewport: { width: 1600, height: 900 } });

    test('shows the page between the navigation and a broad chat column that folds away', async ({ page }) => {
      await page.goto('/memory');
      await expect(page.locator('html')).toHaveClass(/\bui-v5\b/);
      await expect(page.getByTestId('owl-band')).toHaveCount(1);
      await expect(page.getByTestId('owl-band').locator('[data-owl-mood]')).toBeVisible();

      const nav = page.getByRole('navigation', { name: 'Primary' });
      await expect(nav.getByRole('link', { name: 'Memory' })).toHaveAttribute('aria-current', 'page');

      // Wider than a sidebar, narrower than half the screen.
      const chat = page.getByRole('complementary', { name: 'Chat with Janus' });
      const box = await chat.boundingBox();
      expect(box!.width).toBeGreaterThanOrEqual(480);
      expect(box!.width).toBeLessThan(800);
      await expect(chat.getByRole('textbox')).toBeVisible();

      await page.getByRole('button', { name: 'Hide the chat' }).click();
      await expect(chat).toHaveCount(0);
      await page.getByRole('button', { name: 'Show the chat' }).click();
      await expect(chat).toBeVisible();

      // The Chat page is the chat: no second one beside it.
      await nav.getByRole('link', { name: 'Chat' }).click();
      await expect(page).toHaveURL(/\/chat/);
      await expect(chat).toHaveCount(0);
      await expect(page.getByTestId('chat-page')).toBeVisible();
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(1600);
    });
  });

  test.describe('on a phone', () => {
    test.use({ viewport: { width: 390, height: 844 }, hasTouch: true });

    test('gives the chat the whole screen and keeps it off the other pages', async ({ page }) => {
      await page.goto('/chat');
      await expect(page.getByTestId('owl-band')).toHaveCount(0);
      await page.getByRole('button', { name: 'Menu' }).tap();
      const nav = page.getByRole('navigation', { name: 'Primary' });
      for (const link of await nav.getByRole('link').all()) await expect(link).toBeInViewport({ ratio: 1 });
      const chat = await page.getByTestId('chat-page').boundingBox();
      expect(chat!.width).toBeGreaterThanOrEqual(360);
      expect(chat!.y + chat!.height).toBeLessThanOrEqual(844);

      await nav.getByRole('link', { name: 'Day' }).tap();
      await expect(page).toHaveURL(/\/day/);
      await expect(page.getByTestId('owl-band')).toBeInViewport();
      for (const link of await nav.getByRole('link').all()) await expect(link).toBeInViewport({ ratio: 1 });
      await expect(page.getByRole('complementary', { name: 'Chat with Janus' })).toHaveCount(0);
      await expect(page.locator('[data-janus-chat]')).toHaveCount(0);
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
    });
  });
});
