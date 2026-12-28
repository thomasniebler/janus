import { expect, test } from './fixtures';

// UIv2 on a wide screen: the sidebars sit beside the content, the top bar is icon-only.
test.use({ asThrowawayUser: true, viewport: { width: 3440, height: 1440 } });

const useTerminalShell = async (page: import('@playwright/test').Page, path: string) => {
  await page.goto(`${path}${path.includes('?') ? '&' : '?'}ui=v2`);
  await expect(page.locator('html')).toHaveClass(/\bui-v2\b/);
};

test.describe('UIv2 wide layout', () => {
  test('lists the settings sections in a left sidebar and keeps the chat drawer', async ({ page }) => {
    await useTerminalShell(page, '/settings');

    const rail = page.getByRole('complementary', { name: 'Settings sections' });
    await expect(rail.getByRole('tab', { name: 'Connections' })).toBeVisible();
    await expect(page.getByRole('complementary', { name: 'Chat with Janus' })).toBeVisible();

    await rail.getByRole('tab', { name: 'Security' }).click();
    await expect(page).toHaveURL(/tab=security/);
    // One copy of the list only: the in-page bar is not rendered next to the sidebar.
    await expect(page.getByRole('tablist', { name: 'Settings sections' })).toHaveCount(1);
  });

  test('puts conversations on the left and plan steps on the right of /chat', async ({ page }) => {
    await useTerminalShell(page, '/chat');

    await expect(page.getByRole('complementary', { name: 'Conversations' })).toBeVisible();
    await expect(page.getByRole('complementary', { name: 'Beside the chat' })).toBeVisible();
    await expect(page.getByRole('complementary', { name: 'Chat with Janus' })).toHaveCount(0);
    await expect(page.getByTestId('owl-band')).toHaveCount(1);
  });

  test('keeps the sidebars next to a content column that stops at 1800px', async ({ page }) => {
    await useTerminalShell(page, '/settings');

    const content = await page.locator('main').boundingBox();
    const rail = await page.getByRole('complementary', { name: 'Settings sections' }).boundingBox();
    expect(content && rail).toBeTruthy();
    // The sidebar touches the content instead of sitting at the screen edge: the group is 2500px
    // wide (220 + 1864 + 416) and centred in 3440px, so the left margin is 470px.
    expect(rail!.x).toBeGreaterThan(400);
    expect(rail!.x + rail!.width).toBeCloseTo(content!.x, 0);
    expect(content!.width).toBeLessThanOrEqual(1864);
  });

  test('shows only icons in the top bar, with the name of the current page', async ({ page }) => {
    await useTerminalShell(page, '/day');

    const nav = page.getByRole('navigation', { name: 'Primary' });
    await expect(nav.getByRole('link', { name: 'Day' })).toHaveAttribute('aria-current', 'page');
    await expect(nav.getByText('Day', { exact: true })).toBeVisible();
    // Inactive entries keep their name for screen readers only (Playwright counts 1px clipped text as visible).
    const dashboard = nav.getByRole('link', { name: 'Dashboard' });
    await expect(dashboard.locator('.sr-only')).toHaveText('Dashboard');
    const tooltip = dashboard.locator('span[aria-hidden="true"]');
    await expect(tooltip).toHaveCSS('opacity', '0');
    await dashboard.hover();
    await expect(tooltip).toHaveCSS('opacity', '1');
  });
});

test.describe('UIv2 narrow layout', () => {
  test.use({ viewport: { width: 1100, height: 800 } });

  test('keeps the settings sections inside the page below 1280px', async ({ page }) => {
    await useTerminalShell(page, '/settings');

    await expect(page.getByRole('complementary', { name: 'Settings sections' })).toHaveCount(0);
    await expect(page.getByRole('tablist', { name: 'Settings sections' })).toBeVisible();
  });
});
