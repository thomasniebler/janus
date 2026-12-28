import { expect, test } from './fixtures';
import { resumeStubbedChat } from './helpers';

// On a phone the transcript gets the room: what Janus used for a reply stays behind one button,
// and the composer ends on the screen instead of running into the footer.
test.use({ viewport: { width: 390, height: 760 }, hasTouch: true, isMobile: true });

const TOOLS = ['core', 'mail', 'calendar', 'planner.local', 'reminders', 'dashboard', 'docs', 'ui_blocks', 'threads'];

for (const shell of ['v1', 'v2', 'v3', 'v4']) {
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
