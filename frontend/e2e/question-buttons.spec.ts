import type { Page } from '@playwright/test';
import { lastJsonLine, runBackendPython } from './backendSeed';
import { expect, test } from './fixtures';
import { LLMStub, lastUserMessage } from './llm-stub';
import { api, deferred, resumeStubbedChat } from './helpers';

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

  test('the owl’s line leads to the question, which can be skipped there, also on a phone', async ({ page }) => {
    await seed(page, [PARCEL]);
    await api(page, 'patch', '/api/auth/me/ui-preference', { ui_version: 'v4' });
    await page.setViewportSize({ width: 390, height: 664 });
    await page.goto('/day');

    await page.getByRole('banner').getByRole('link', { name: '1 thing needs you' }).click();
    await expect(page).toHaveURL(/\/waiting$/);
    await page.getByRole('listitem', { name: PARCEL[0] }).getByRole('button', { name: 'Skip' }).click();
    await expect(page.getByText(/^Nothing needs you\./)).toBeVisible();
  });
});

// Answering one question must not close or block the others.
test.describe('Several questions', () => {
  const stub = new LLMStub();
  test.use({ asThrowawayUser: true });
  test.beforeAll(() => stub.start());
  test.afterAll(() => stub.stop());
  test.beforeEach(({ adminRequest }) => stub.useAsBackendModel(adminRequest));
  test.afterEach(({ adminRequest }) => LLMStub.resetBackendModel(adminRequest));

  const NOTES = `
from datetime import UTC, datetime
from janus.services import janus_notes
for index, title in enumerate(["Is the bill paid?", "Did the dentist move?"]):
    db.add(models.JanusNote(user_id=user.id, title=title, message="I could not tell.", options=["Yes", "No"], trigger_id=f"n{index}"))
db.commit()
janus_notes._deliver(db, user.id, datetime.now(UTC), models.utcnow())
`;

  test('the day’s notes are answered one by one in the main chat', async ({ page }) => {
    stub.reply((request) => ({ chunks: ['Noted: ', lastUserMessage(request).trim().split('\n').at(-1) ?? ''] }));
    const me = (await (await api(page, 'get', '/api/auth/me')).json()) as { username: string };
    await runBackendPython(NOTES, [], { as: me.username });
    await page.goto('/chat');
    const post = (title: string) => page.getByTestId('chat-page').getByRole('group', { name: title });

    await post('Is the bill paid?').getByRole('button', { name: 'Yes' }).click();
    await expect(post('Is the bill paid?')).toContainText('Noted: Is the bill paid? Yes');
    await post('Did the dentist move?').getByRole('button', { name: 'No' }).click();
    await expect(post('Did the dentist move?')).toContainText('Noted: Did the dentist move? No');
  });

  test('questions of one reply take their answers while Janus still works on the first', async ({ page }) => {
    const gate = deferred();
    const ask = (title: string) => ({ name: 'render_ui', arguments: { block: { type: 'replies', title, options: ['Yes', 'No'] } } });
    stub.reply((request) => {
      if (request.messages.at(-1)?.role === 'tool') return { chunks: ['Two things.'] };
      const said = lastUserMessage(request);
      if (said.includes('What is open')) return { chunks: [], toolCalls: [ask('Bill paid?'), ask('Dentist moved?')] };
      return said.includes('Bill paid? Yes') ? { chunks: ['Bill ', 'noted.'], gate: gate.promise } : { chunks: ['Dentist noted.'] };
    });
    await page.goto('/chat');
    const chat = page.getByTestId('chat-page');
    await chat.getByPlaceholder('Ask a question...').fill('What is open?');
    await chat.getByPlaceholder('Ask a question...').press('Enter');
    const asked = (title: string) => chat.getByRole('region', { name: `Question: ${title}` });

    await asked('Bill paid?').getByRole('button', { name: 'Yes' }).click();
    await asked('Dentist moved?').getByRole('button', { name: 'No' }).click();
    // The question already shows the answer, so what waits cannot be taken back.
    const waiting = chat.getByRole('list', { name: 'Queued messages' });
    await expect(waiting).toContainText('Dentist moved? No');
    await expect(waiting.getByRole('button')).toHaveText(['Send now']);
    gate.release();
    await expect(chat.getByText('Bill noted.')).toBeVisible();
    await expect(chat.getByText('Dentist noted.')).toBeVisible();
    await expect(chat.getByText('The application crashed')).toHaveCount(0);
  });
});
