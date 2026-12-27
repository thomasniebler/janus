import { expect, test } from './fixtures';

// Every shell offers its navigation at phone width, and in Classic it all fits without scrolling.
test.use({ asThrowawayUser: true, viewport: { width: 390, height: 844 }, hasTouch: true });

test.describe('Phone navigation', () => {
  test('Classic shows every page at once and leads from the chat to another page', async ({ page }) => {
    await page.goto('/chat?ui=v1');

    const nav = page.getByRole('navigation', { name: 'Primary (compact)' });
    await expect(nav.getByRole('link')).toHaveCount(8);
    for (const link of await nav.getByRole('link').all()) await expect(link).toBeInViewport({ ratio: 1 });
    await expect(nav.getByRole('link', { name: 'Chat' })).toHaveAttribute('aria-current', 'page');

    // The chat page still ends above the bottom of the screen with the extra row on top.
    const chat = await page.getByTestId('chat-page').boundingBox();
    expect(chat!.y + chat!.height).toBeLessThanOrEqual(844);

    await nav.getByRole('link', { name: 'Day' }).tap();
    await expect(page).toHaveURL(/\/day/);
    await expect(nav.getByRole('link', { name: 'Day' })).toHaveAttribute('aria-current', 'page');
  });

  for (const shell of ['v2', 'v3']) {
    test(`shell ${shell} keeps its compact navigation`, async ({ page }) => {
      await page.goto(`/now?ui=${shell}`);
      const nav = page.getByRole('navigation', { name: 'Primary (compact)' });
      // The owl looks over the edge of every page, once.
      await expect(page.getByTestId('owl-band')).toHaveCount(1);
      await expect(page.getByTestId('owl-band')).toBeInViewport();
      await nav.getByRole('link', { name: 'Day' }).tap();
      await expect(page).toHaveURL(/\/day/);
    });
  }
});

test.describe('Classic on a tablet', () => {
  test.use({ viewport: { width: 820, height: 1180 } });

  test('uses the same row and does not overflow the page', async ({ page }) => {
    await page.goto('/now?ui=v1');
    await expect(page.getByRole('navigation', { name: 'Primary (compact)' })).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(820);
  });
});
