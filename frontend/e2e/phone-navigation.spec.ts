import { expect, test } from './fixtures';

// Every shell offers its navigation at phone width without scrolling, and the chat has the whole screen.
test.use({ asThrowawayUser: true, viewport: { width: 390, height: 844 }, hasTouch: true });

test.describe('Phone navigation', () => {
  for (const shell of ['v1', 'v2', 'v3', 'v4', 'v5']) {
    test(`the chat has the whole screen and its menu leads to the other pages (${shell})`, async ({ page }) => {
      await page.route('**/api/suggestions/counts', (route) =>
        route.fulfill({ json: { planner: 2, skills: 0, character: 1, wiki: 0, knowledge: 0 } })
      );
      await page.goto(`/chat?ui=${shell}`);

      expect(await page.getByTestId('phone-chat').boundingBox()).toEqual({ x: 0, y: 0, width: 390, height: 844 });
      const composer = await page.getByRole('form', { name: 'Message Janus' }).boundingBox();
      expect(composer!.y + composer!.height).toBeCloseTo(844, 0);
      expect(composer!.width).toBeCloseTo(390, 0);
      await expect(page.getByRole('navigation')).toHaveCount(0);

      const menu = page.getByRole('button', { name: 'Menu' });
      await expect(menu.getByTestId('nav-badge')).toHaveText('3');
      await menu.tap();
      const nav = page.getByRole('navigation', { name: 'Primary' });
      await expect(nav.getByRole('link')).toHaveCount(8);
      await expect(nav.getByRole('link', { name: 'Day' })).toContainText('2');
      await expect(nav.getByRole('button', { name: 'Logout' })).toBeInViewport({ ratio: 1 });
      await nav.getByRole('link', { name: 'Day' }).tap();
      await expect(page).toHaveURL(/\/day/);
      // Other pages have the screen to themselves too.
      await expect(page.getByPlaceholder('Ask a question...')).toHaveCount(0);
      await expect(page.getByTestId('phone-chat')).toHaveCount(0);
    });
  }

  for (const shell of ['v1', 'v2', 'v3']) {
    test(`shell ${shell} shows every page at once`, async ({ page }) => {
      // The optional history page is on: the longest row there is.
      await page.route('**/api/history/settings', (route) => route.fulfill({ json: { enabled: true } }));
      await page.goto(`/now?ui=${shell}`);
      const nav = page.getByRole('navigation', { name: 'Primary (compact)' });
      await expect(nav.getByRole('link')).toHaveCount(9);
      const names = await nav.locator('a > span[aria-hidden]').evaluateAll((spans) =>
        spans.map((span) => span.getBoundingClientRect()).map(({ left, right }) => ({ left, right }))
      );
      for (const [index, name] of names.slice(1).entries()) expect(name.left).toBeGreaterThanOrEqual(names[index].right);
      for (const link of await nav.getByRole('link').all()) await expect(link).toBeInViewport({ ratio: 1 });
      // The owl looks over the edge of every page, once.
      await expect(page.getByTestId('owl-band')).toHaveCount(1);
      await expect(page.getByTestId('owl-band')).toBeInViewport();
      await nav.getByRole('link', { name: 'Day' }).tap();
      await expect(page).toHaveURL(/\/day/);
      await expect(nav.getByRole('link', { name: 'Day' })).toHaveAttribute('aria-current', 'page');
    });
  }

  test('the owl home page leads to the full-screen chat', async ({ page }) => {
    await page.goto('/now?ui=v4');
    await page.getByRole('button', { name: 'Talk to Janus' }).tap();
    await expect(page).toHaveURL(/\/chat/);
    await expect(page.getByTestId('phone-chat')).toBeVisible();
  });
});

test.describe('Classic on a tablet', () => {
  test.use({ viewport: { width: 820, height: 1180 } });

  test('uses the same row and does not overflow the page', async ({ page }) => {
    await page.goto('/now?ui=v1');
    await expect(page.getByRole('navigation', { name: 'Primary (compact)' })).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(820);
  });
});
