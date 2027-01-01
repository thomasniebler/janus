import { expect, test } from './fixtures';
import { api } from './helpers';

/** What matters for one topic only is kept, changed and deleted on the topic's page, and stays out of memory. */
test.describe('Notes on a topic', () => {
  test.use({ asThrowawayUser: true });

  test('a note is written, changed and deleted on the topic page', async ({ page }) => {
    const made = await api(page, 'post', '/api/topics/', {
      title: 'Trip to Ruhpolding', summary: 'A weekend in the mountains.', marker_keywords: ['ruhpolding'],
    });
    const { id } = (await made.json()) as { id: number };
    await page.goto(`/memory?tab=topics&topic=${id}`);
    const notes = page.getByTestId('topic-notes');
    await notes.getByLabel('New note').fill('By bus.');
    await notes.getByRole('button', { name: 'Add' }).click();
    await expect(notes.getByRole('listitem')).toContainText('You');

    await notes.getByRole('button', { name: 'Change note: By bus.' }).click();
    await notes.getByLabel('Change note').fill('By car, not by bus.');
    await notes.getByRole('button', { name: 'Save' }).click();
    // The text in the open editor would match too, so wait for the saved note before leaving the page.
    const remove = notes.getByRole('button', { name: 'Delete note: By car, not by bus.' });
    await expect(remove).toBeVisible();
    await page.reload();
    await expect(notes.getByRole('listitem')).toHaveCount(1);

    await remove.click();
    await expect(notes.getByRole('listitem')).toHaveCount(0);
  });
});
