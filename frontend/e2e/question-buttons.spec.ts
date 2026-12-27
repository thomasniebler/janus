import type { Page } from '@playwright/test';
import { lastJsonLine, runBackendPython } from './backendSeed';
import { expect, test } from './fixtures';
import { api, resumeStubbedChat } from './helpers';

// Janus asks with buttons: the likely answers and always Skip. The questions are seeded through the
// real service, as a run's `start_conversation` stores them.
const SEED = `
import json
from janus.services.conversation_service import ConversationService

service = ConversationService(db)
print(json.dumps([
    service.start_janus_conversation(
        user.id, title=title, message=message, options=options, trigger_id=f"e2e-question-{index}"
    ).id
    for index, (title, message, options) in enumerate(json.loads(args[0]))
]))
`;

const BILL = ['Is the electricity bill paid?', 'I found no payment for the bill of 84 EUR, due Friday.', ['Paid', 'Remind me on Friday']] as const;
const PARCEL = ['Parcel at customs', 'Customs needs an invoice for the parcel.', []] as const;

const seed = async (page: Page, questions: readonly (readonly unknown[])[]): Promise<number[]> => {
  const me = (await (await api(page, 'get', '/api/auth/me')).json()) as { username: string };
  return lastJsonLine<number[]>(await runBackendPython(SEED, [JSON.stringify(questions)], { as: me.username }));
};

const question = (page: Page, title: string) => page.getByRole('region', { name: 'Thread', exact: true }).getByRole('region', { name: `Question: ${title}` });

test.describe('Buttons under a question', () => {
  test.use({ asThrowawayUser: true });

  test('Skip closes the question without a message, and stays closed after a reload', async ({ page }) => {
    const [id] = await seed(page, [BILL]);
    const sent: string[] = [];
    page.on('websocket', (ws) => ws.on('framesent', (frame) => sent.push(String(frame.payload))));
    await page.goto(`/chat?conversation=${id}`);

    const bill = question(page, BILL[0]);
    await expect(bill.getByRole('button')).toHaveText([...BILL[2], 'Skip']);
    await bill.getByRole('button', { name: 'Skip' }).click();
    await expect(bill.getByText('Skipped')).toBeVisible();
    await expect(bill.getByRole('button')).toHaveCount(0);
    // The main chat beside it shows the same.
    const post = page.getByRole('region', { name: 'Conversation', exact: true }).getByRole('group', { name: BILL[0] });
    await expect(post).toContainText('Skipped');
    expect(sent.filter((frame) => frame.includes('"type":"message"'))).toEqual([]);

    await page.reload();
    await expect(question(page, BILL[0]).getByText('Skipped')).toBeVisible();
  });

  test('an answer is sent as the user’s message at one press', async ({ page }) => {
    const [id] = await seed(page, [BILL]);
    await page.routeWebSocket(/\/ws\/chat/, (ws) => {
      resumeStubbedChat(ws);
      ws.onMessage((raw) => {
        if (!raw.toString().includes('Paid')) return;
        for (const frame of ['__START__', 'Good, I closed the reminder.', '__END__']) ws.send(frame);
      });
    });
    await page.goto(`/chat?conversation=${id}`);
    await question(page, BILL[0]).getByRole('button', { name: 'Paid' }).click();

    const chat = page.getByTestId('chat-page');
    await expect(chat.getByText(`${BILL[0]} Paid`)).toBeVisible();
    await expect(chat.getByText('Good, I closed the reminder.')).toBeVisible();
    await expect(question(page, BILL[0]).getByRole('button')).toHaveCount(0);
  });

  test('the owl’s home page can skip what Janus wrote, also on a phone', async ({ page }) => {
    await seed(page, [PARCEL]);
    await api(page, 'patch', '/api/auth/me/ui-preference', { ui_version: 'v4' });
    await page.setViewportSize({ width: 390, height: 664 });
    await page.goto('/now');

    const next = page.getByRole('region', { name: 'Next question' });
    await expect(next.getByText(PARCEL[0])).toBeVisible();
    await next.getByRole('button', { name: 'Skip' }).click();
    await expect(next.getByRole('heading')).toHaveText('Nothing needs you.');
  });
});
