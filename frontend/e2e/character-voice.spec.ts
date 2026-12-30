import { expect, test } from './fixtures';
import { isBriefingRequest, LLMStub, type StubRequest } from './llm-stub';

/**
 * The owner hears an unsaved character on Settings -> Character. Only the model's HTTP API is
 * replaced, so the prompt the model gets is the real one.
 */
test.describe('Character voice', () => {
  const stub = new LLMStub();
  test.use({ asThrowawayUser: true });
  test.beforeAll(() => stub.start());
  test.afterAll(() => stub.stop());
  test.beforeEach(({ adminRequest }) => stub.useAsBackendModel(adminRequest));
  test.afterEach(({ adminRequest }) => LLMStub.resetBackendModel(adminRequest));

  test('plays a sample of the unsaved text, without a forced neutral tone', async ({ page }) => {
    let asked: StubRequest | undefined;
    stub.reply((request) => {
      if (isBriefingRequest(request)) return { chunks: ['Nothing today.'] };
      asked = request;
      return { chunks: ['Dentist at ten. Bite carefully.'] };
    });
    await page.goto('/settings?tab=character');
    await page.getByLabel('Additional instructions', { exact: true }).fill('Dry humour, two sentences at most.');
    await page.getByLabel('Your message').fill('What is on today?');
    await page.getByLabel('Your message').press('Enter');

    await expect(page.getByTestId('character-sample-reply')).toHaveText('Dentist at ten. Bite carefully.');
    const system = asked!.messages.find((message) => message.role === 'system')!.content;
    expect(system.split('# How you talk')[1]).toContain('Dry humour, two sentences at most.');
    expect(system).not.toContain('tone: neutral');

    // Trying it saved nothing.
    await page.reload();
    await expect(page.getByLabel('Additional instructions', { exact: true })).toHaveValue('');
  });
});
