import { type Page } from '@playwright/test';
import { expect, test } from './fixtures';
import { api } from './helpers';

// Wiki pages nest: a group page ("ETO Explorer") gathers related pages, any page can be filed under another,
// and each page shows its breadcrumb, subpages, and the pages linking to it. Pages are created through the
// API (synthesis needs a model).

/** Creates a manual topic with a wiki page and returns the page. */
const createWikiPage = async (page: Page, title: string, body?: string) => {
  const topic = await (
    await api(page, 'post', '/api/topics/', {
      title,
      summary: 'Created by the wiki-hierarchy e2e test.',
      marker_keywords: ['e2e-wiki-hierarchy'],
    })
  ).json();
  const wikiPage = await (await api(page, 'post', '/api/wiki/pages', { subject_type: 'topic', subject_id: topic.id })).json();
  if (body) await api(page, 'put', `/api/wiki/pages/${wikiPage.id}`, { body });
  return wikiPage as { id: number; title: string };
};

test.describe('Wiki hierarchy', () => {
  // Topics and wiki pages (which cannot be deleted) stay with a throwaway user.
  test.use({ asThrowawayUser: true });

  test('groups pages under a new parent, files a page by hand, and shows backlinks', async ({ page }) => {
    const stamp = Date.now();
    const api_ = await createWikiPage(page, `E2E ETO API ${stamp}`, 'The API page.');
    const ui = await createWikiPage(page, `E2E ETO UI ${stamp}`, `Talks to [[${api_.title}]].`);
    const auth = await createWikiPage(page, `E2E ETO Auth ${stamp}`, 'The auth page.');

    await page.goto('/memory?tab=wiki');
    await page.getByRole('button', { name: 'New group' }).click();
    const form = page.getByRole('form', { name: 'New group' });
    await form.getByLabel('Group title').fill(`E2E ETO Explorer ${stamp}`);
    await form.getByLabel('Find pages to add').fill(`${stamp}`);
    await form.getByRole('checkbox', { name: api_.title }).check();
    await form.getByRole('checkbox', { name: ui.title }).check();
    await form.getByRole('button', { name: 'Create group with 2 pages' }).click();

    const wikiPage = page.getByLabel('Wiki page');
    await expect(wikiPage.getByRole('heading', { name: `E2E ETO Explorer ${stamp}` })).toBeVisible();
    await expect(wikiPage.getByRole('list', { name: 'Subpages' })).toContainText(api_.title);
    await expect(wikiPage.getByRole('list', { name: 'Subpages' })).toContainText(ui.title);

    // File the auth page under the API page by hand.
    await page.goto(`/memory?tab=wiki&wiki=${encodeURIComponent(auth.title)}`);
    await expect(page.getByLabel('Wiki page').getByRole('heading', { name: auth.title })).toBeVisible();
    await page.getByLabel('Wiki page').getByRole('combobox', { name: 'Filed under' }).selectOption({ label: api_.title });
    const breadcrumb = page.getByLabel('Wiki page').getByRole('navigation', { name: 'Parent pages' });
    await expect(breadcrumb).toContainText(`E2E ETO Explorer ${stamp}`);
    await expect(breadcrumb).toContainText(api_.title);

    // The API page lists the auth page below it and the UI page that links to it.
    await breadcrumb.getByRole('button', { name: api_.title }).click();
    const apiPage = page.getByLabel('Wiki page');
    await expect(apiPage.getByRole('heading', { name: api_.title })).toBeVisible();
    await expect(apiPage.getByRole('list', { name: 'Subpages' })).toContainText(auth.title);
    await expect(apiPage.getByRole('list', { name: 'Linked from' })).toContainText(ui.title);

    // The tree shows the branch of the open page.
    const tree = page.getByRole('list', { name: 'Wiki pages' });
    await expect(tree.getByRole('list', { name: `Under E2E ETO Explorer ${stamp}` })).toContainText(api_.title);

    // A page cannot be filed under its own subpage.
    const options = await apiPage.getByRole('combobox', { name: 'Filed under' }).locator('option').allTextContents();
    expect(options).not.toContain(auth.title);
  });
});
