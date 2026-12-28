import type { Page } from '@playwright/test';
import { expect, test } from './fixtures';

/** Replaces every text the way Safari and Chrome do when they translate a page. */
const translatePage = (page: Page) =>
  page.evaluate(() => {
    const walker = document.createTreeWalker(document.getElementById('root')!, NodeFilter.SHOW_TEXT);
    const texts: Text[] = [];
    while (walker.nextNode()) texts.push(walker.currentNode as Text);
    for (const text of texts) {
      if (!text.data.trim() || text.parentElement?.closest('select, textarea')) continue;
      const font = document.createElement('font');
      font.textContent = text.data;
      text.replaceWith(font);
    }
  });

test.describe('A page the browser translated', () => {
  test.use({ asThrowawayUser: true });

  test('keeps working when the user turns on a suggested automation', async ({ page }) => {
    await page.goto('/settings?tab=runtime');
    const memoryReview = page.getByRole('checkbox', { name: 'Enable Memory review' });
    await expect(memoryReview).toBeVisible();
    await translatePage(page);

    const wasOn = await memoryReview.isChecked();
    await memoryReview.click();

    await expect(memoryReview).toBeChecked({ checked: !wasOn });
    await expect(page.getByText('The application crashed')).toHaveCount(0);
  });
});
