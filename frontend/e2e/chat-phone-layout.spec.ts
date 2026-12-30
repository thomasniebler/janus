import { expect, test } from './fixtures';
import { resumeStubbedChat } from './helpers';

// On a phone the transcript gets the room: what Janus used for a reply stays behind one button,
// and the composer ends on the screen instead of running into the footer.
test.use({ viewport: { width: 390, height: 760 }, hasTouch: true, isMobile: true });

const TOOLS = ['core', 'mail', 'calendar', 'planner.local', 'reminders', 'dashboard', 'docs', 'ui_blocks', 'threads'];

for (const shell of ['v1', 'v2', 'v3', 'v4', 'v5']) {
  test(`the chat stays readable while Janus replies (${shell})`, async ({ page }) => {
    await page.routeWebSocket(/\/ws\/chat/, (ws) => {
      resumeStubbedChat(ws);
      ws.onMessage(() => {
        ws.send(
          '__TOOL_SELECTION__:' +
            JSON.stringify({
              task_id: 't',
              step_id: 's',
              tools: [],
              denied: TOOLS.map((id) => ({ tool_id: `${id}.write`, reason: 'not_allowlisted' })),
              toolset: { source: 'selected', reason: 'A daily update.', tool_ids: TOOLS, trimmed: [], widened: [], authorized_count: 36, narrowed: true },
            })
        );
        ws.send('__START__');
        ws.send('__PLAN_EVENT__:' + JSON.stringify({ step_id: 'step-1', index: 1, status: 'completed', tool_names: ['search_emails'] }));
        ws.send('Good morning, two things need you.');
      });
    });
    await page.goto(`/chat?ui=${shell}`);
    const chat = page.getByTestId('chat-page');
    const input = chat.getByPlaceholder('Ask a question...');
    await input.fill('Daily update');
    await input.press('Enter');
    await expect(chat.getByText('Good morning, two things need you.')).toBeVisible();
    await expect(chat.getByRole('button', { name: 'Stop reply' })).toBeVisible();

    await expect(page.getByText(/Tools (picked|unavailable)/)).toHaveCount(0);
    const transcript = await chat.getByLabel('Conversation history').boundingBox();
    expect(transcript!.height).toBeGreaterThan(300);
    const composer = await chat.getByRole('form', { name: 'Message Janus' }).boundingBox();
    expect(composer!.y + composer!.height).toBeLessThanOrEqual(760);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
    // Below 16px iOS zooms the page into the field.
    await expect(input).toHaveCSS('font-size', '16px');

    // Opening the details covers the transcript instead of pushing it away.
    await chat.getByRole('button', { name: /This turn/ }).tap();
    const details = chat.getByRole('region', { name: 'About this turn' });
    await expect(details).toContainText('Tools picked for this message (9 of 36)');
    await expect(details).toContainText('Tools unavailable this turn');
    await expect(details).toBeInViewport({ ratio: 1 });
    expect((await chat.getByLabel('Conversation history').boundingBox())!.height).toBe(transcript!.height);
  });
}

test('a long chat opens at its newest message, without scrolling through the older ones', async ({ page }) => {
  // Only the main chat: threads other tests left would stand after its last message.
  await page.route('**/api/conversations/', async (route) => {
    const response = await route.fetch();
    const conversations: Array<{ is_main: boolean }> = await response.json();
    await route.fulfill({ response, json: conversations.filter((conversation) => conversation.is_main) });
  });
  await page.route(/\/api\/conversations\/\d+\?message_limit=/, async (route) => {
    const response = await route.fetch();
    const messages = Array.from({ length: 50 }, (_, index) => ({
      id: index + 1,
      role: index % 2 ? 'assistant' : 'user',
      content: `Message ${index + 1} of a long chat`,
      created_at: new Date(Date.UTC(2026, 0, 1, 0, index)).toISOString(),
    }));
    await route.fulfill({ response, json: { ...(await response.json()), messages, has_earlier: false } });
  });
  // How far from its end the transcript was at every scroll step.
  await page.addInitScript(() => {
    const distances: number[] = [];
    Object.assign(window, { __distances: distances });
    document.addEventListener(
      'scroll',
      ({ target }) => {
        if (target instanceof HTMLElement && target.getAttribute('aria-label') === 'Conversation history')
          distances.push(target.scrollHeight - target.scrollTop - target.clientHeight);
      },
      true
    );
  });
  // The stub's history is shown as loaded: no socket replaces it.
  await page.routeWebSocket(/\/ws\/chat/, resumeStubbedChat);
  await page.goto('/chat');

  await expect(page.getByText('Message 50 of a long chat')).toBeInViewport();
  const distances = await page.evaluate(() => (window as unknown as { __distances: number[] }).__distances);
  expect(distances.length).toBeGreaterThan(0);
  expect(Math.max(...distances)).toBeLessThan(100);
  await page.unrouteAll({ behavior: 'ignoreErrors' });
});
