import { expect, test } from './fixtures';
import { signInAsNewUser } from './helpers';
import { isBriefingRequest, lastUserMessage, LLMStub } from './llm-stub';

// Setting up a coach in chat against the real backend: the page hands over, Janus calls its real tool,
// and the user approves it. Only the model's HTTP API is the stub.

const stub = new LLMStub();
test.beforeAll(() => stub.start());
test.afterAll(() => stub.stop());
// The stub is the shared backend's model; the test talks as a user of its own.
test.use({ asThrowawayUser: false });
test.afterEach(async ({ adminRequest }) => {
  await LLMStub.resetBackendModel(adminRequest);
});

test('the Coaches page hands the setup to Janus, who starts the coach once it is approved', async ({ page: adminPage, browser }) => {
  await stub.useAsBackendModel(adminPage);
  const { context, page } = await signInAsNewUser(browser, adminPage);
  stub.reply((request) => {
    if (isBriefingRequest(request)) return { chunks: ['Stub briefing.'] };
    if (request.messages.at(-1)?.role === 'tool') return { chunks: ['Your guitar coach is ready.'] };
    if (!lastUserMessage(request).includes('Start a coach for me: E2E Guitar')) return { chunks: ['Hello.'] };
    return { chunks: [], toolCalls: [{ name: 'start_coach', arguments: { name: 'E2E Guitar', weekly_units: 3, unit_amount: 20 } }] };
  });

  await page.goto('/coaches');
  await page.getByRole('button', { name: 'New coach' }).click();
  await page.getByLabel('What is the coach for?').fill('E2E Guitar');
  await page.getByRole('button', { name: 'Set it up with Janus' }).click();

  const chat = page.getByTestId('chat-page');
  const card = chat.getByRole('group', { name: 'Janus wants to use Start coaches' });
  await expect(card).toBeVisible({ timeout: 15_000 });
  await card.getByRole('button', { name: 'Approve' }).click();
  await expect(chat.getByText('Your guitar coach is ready.')).toBeVisible();

  await page.goto('/coaches');
  await expect(page.getByRole('region', { name: 'E2E Guitar' }).getByRole('heading', { name: 'This week' })).toBeVisible();
  await context.close();
});
