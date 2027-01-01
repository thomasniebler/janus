import { type Page } from '@playwright/test';
import { expect, test } from './fixtures';
import { answerConfirm, api } from './helpers';

// Topics are what is going on, knowledge (concepts, people, places) is what lasts. Knowledge belongs to any
// number of topics and stays when they end; a topic lies under one other topic at most.

const createTopic = async (page: Page, title: string) =>
  (await (
    await api(page, 'post', '/api/topics/', { title, summary: 'Created by the topic-knowledge e2e test.', marker_keywords: ['e2e-knowledge'] })
  ).json()) as { id: number };

const belongings = (page: Page) => page.getByRole('region', { name: 'Belongs to this topic' });

const linkPicker = async (page: Page, text: string) => {
  await belongings(page).getByRole('button', { name: 'Link something' }).click();
  await belongings(page).getByRole('textbox', { name: 'Link something' }).fill(text);
};

test.describe('Topics and knowledge', () => {
  test.use({ asThrowawayUser: true });

  test('a concept belongs to two topics and outlives both', async ({ page }) => {
    const move = await createTopic(page, 'Office move');
    const trip = await createTopic(page, 'Trip to Lisbon');

    await page.goto(`/memory?tab=topics&topic=${trip.id}`);
    await linkPicker(page, 'Travel insurance');
    await belongings(page).getByRole('button', { name: 'New concept “Travel insurance”' }).click();
    await expect(belongings(page).getByRole('button', { name: 'Take out Travel insurance' })).toBeVisible();

    await page.goto(`/memory?tab=topics&topic=${move.id}`);
    await linkPicker(page, 'insu');
    const found = belongings(page).getByRole('list', { name: 'Matches' }).getByRole('button', { name: /Travel insurance/ });
    await expect(found).toContainText('also in Trip to Lisbon');
    await found.click();
    await expect(belongings(page).getByRole('button', { name: 'Take out Travel insurance' })).toBeVisible();

    await api(page, 'patch', `/api/topics/${trip.id}`, { status: 'resolved' });
    await page.getByRole('button', { name: 'Delete topic "Office move"' }).click();
    await answerConfirm(page, 'Delete topic?', 'Delete');

    // The concept is still there, and names the finished topic.
    await page.getByRole('button', { name: 'Knowledge', exact: true }).click();
    await page.getByRole('list', { name: 'Knowledge' }).getByRole('button', { name: /Travel insurance/ }).click();
    const entry = page.getByTestId('entry-page');
    await expect(entry.getByRole('heading', { name: 'Travel insurance' })).toBeVisible();
    await expect(entry.getByRole('region', { name: 'Came up in' })).toContainText('Trip to Lisbon');
    await expect(entry).not.toContainText('Office move');

    // No source mentions it, so the user can delete it again.
    await entry.getByRole('button', { name: 'Delete Travel insurance' }).click();
    await answerConfirm(page, 'Delete entry?', 'Delete');
    await expect(page.getByText('Nothing yet. Concepts, people and places', { exact: false })).toBeVisible();
  });

  test('a topic is filed under another one and taken out again', async ({ page }) => {
    const house = await createTopic(page, 'House');
    await createTopic(page, 'Solar panels');
    await page.goto(`/memory?tab=topics&topic=${house.id}`);
    await linkPicker(page, 'solar');
    await belongings(page).getByRole('list', { name: 'Matches' }).getByRole('button', { name: /Solar panels/ }).click();
    const chips = belongings(page).getByRole('list', { name: 'Belongs to this topic' });
    await expect(chips).toContainText('Solar panels');
    await chips.getByRole('button', { name: /^Solar panels/ }).click();
    await expect(page.getByText('Filed under')).toContainText('House');

    await page.goBack();
    await chips.getByRole('button', { name: 'Take out Solar panels' }).click();
    await expect(chips).not.toContainText('Solar panels');
  });

  test('on a phone a page takes the place of the list, and Back returns to it', async ({ page }) => {
    await createTopic(page, 'Office move');
    await page.setViewportSize({ width: 390, height: 844 });
    // A link from before the wiki moved here.
    await page.goto('/memory?tab=wiki');
    const list = page.getByRole('list', { name: 'Running topics' });
    await list.getByRole('button', { name: /Office move/ }).click();
    await expect(page.getByRole('heading', { name: 'Office move' })).toBeInViewport();
    await expect(list).toBeHidden();
    await page.getByRole('button', { name: 'All topics' }).click();
    await expect(list).toBeVisible();
  });
});
