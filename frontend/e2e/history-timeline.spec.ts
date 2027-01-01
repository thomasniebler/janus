import { runBackendPython } from './backendSeed';
import { expect, test } from './fixtures';

// The History page against the real backend: off until switched on in Settings, then topics as bars
// with their decisions. The seed writes what threads and the decision pass leave behind.

/** An open thread with two decisions, a done one, and a thread done long ago. */
const SEED = `
from datetime import timedelta
from janus.services.chat_threads import ChatThreadService
from janus.time_utils import utcnow

now = utcnow().replace(tzinfo=None)
Message, Role = models.ConversationMessage, models.MessageRole
main = ChatThreadService(db).main_chat(user.id)

def thread(title, started, done=None):
    row = models.Conversation(user_id=user.id, parent_id=main.id, title=title, created_at=now - timedelta(days=started),
                              done_at=None if done is None else now - timedelta(days=done))
    row.messages.append(Message(role=Role.ASSISTANT, content="The train takes 19 hours.", created_at=row.created_at))
    row.messages.append(Message(role=Role.USER, content=f"Fine: {title}", created_at=row.created_at))
    db.add(row)
    db.flush()
    return row

def decided(row, text, days):
    db.add(models.HistoryDecision(user_id=user.id, conversation_id=row.id, message_id=row.messages[1].id, text=text,
                                  decided_at=now - timedelta(days=days)))

trip = thread("Summer trip to Norway", 30)
decided(trip, "Go by train, not by car", 20)
decided(trip, "Two weeks from 14 July", 5)
decided(thread("Winter tyres", 12, 6), "Keep the old rims", 9)
thread("Plumber invoice", 50, 45)
db.commit()
`;

test.describe('the history timeline', () => {
  test.use({ asThrowawayUser: true });

  test('is switched on in Settings and shows topics with their decisions', async ({ page, account }) => {
    await runBackendPython(SEED, [], { as: account.username });

    // Off: no entry in the navigation, and the page says where the switch is.
    await page.goto('/history');
    await expect(page.getByText('The History page is switched off.')).toBeVisible();
    await expect(page.getByRole('link', { name: 'History', exact: true })).toHaveCount(0);
    await page.getByRole('link', { name: 'Settings → Appearance' }).click();
    await page.getByRole('checkbox', { name: /Show the History page/ }).check();
    await page.getByRole('link', { name: 'History', exact: true }).first().click();

    // Open topics first, then finished ones, then what has faded from Janus's memory.
    const rows = page.getByTestId('timeline-row');
    await expect(rows).toHaveText([/Summer trip to Norway/, /Winter tyres/, /Plumber invoice/]);
    await expect(page.getByRole('region', { name: 'Faded, searchable' }).getByTestId('timeline-row')).toHaveText(/Plumber invoice/);

    // The selected topic lists its decisions; one unfolds the messages around it.
    const detail = page.getByTestId('timeline-topic').filter({ visible: true });
    await expect(detail.getByRole('listitem')).toHaveText([/Go by train, not by car/, /Two weeks from 14 July/]);
    await detail.getByRole('button', { name: /Go by train, not by car/ }).click();
    await expect(detail.getByRole('group', { name: 'Messages around: Go by train, not by car' }).getByText('Fine: Summer trip to Norway')).toBeVisible();

    // Another topic, the filters, and the way to the thread.
    await rows.nth(1).click();
    await expect(detail.getByRole('listitem')).toHaveText([/Keep the old rims/]);
    await page.getByRole('button', { name: 'Open only' }).click();
    await expect(rows).toHaveCount(1);
    await page.getByRole('button', { name: 'Open only' }).click();
    await page.getByRole('button', { name: '30 days' }).click();
    await expect(rows).toHaveText([/Summer trip to Norway/, /Winter tyres/]);
    await rows.nth(1).click();
    await detail.getByRole('link', { name: 'Open the thread' }).click();
    await expect(page.getByText('Fine: Winter tyres')).toBeVisible();

    // On a phone the same topics are a list, without the bars.
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto('/history');
    await expect(rows.first()).toBeHidden();
    await expect(detail).toHaveCount(3);
    await expect(detail.first().getByText('Go by train, not by car')).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);

    // Switched off again, the page is gone.
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.goto('/settings?tab=appearance');
    const saved = page.waitForResponse(
      (response) => response.url().endsWith('/api/history/settings') && response.request().method() === 'PUT',
    );
    await page.getByRole('checkbox', { name: /Show the History page/ }).uncheck();
    expect((await saved).ok()).toBeTruthy();
    await expect(page.getByRole('link', { name: 'History', exact: true })).toHaveCount(0);
    await page.goto('/history');
    await expect(page.getByText('The History page is switched off.')).toBeVisible();
  });
});
