import { Buffer } from 'node:buffer';
import type { Page } from '@playwright/test';
import { expect, test } from './fixtures';
import { deferred, trackChatSocketOpen, waitForOpenChatSocket } from './helpers';
import { isBriefingRequest, lastUserMessage, LLMStub, type StubRequest } from './llm-stub';

// Images and documents in the chat input: uploaded, sent with the message, read by the model and
// shown in the transcript. Real backend; only the model's HTTP API is the stub.

const NOTES = { name: 'notes.txt', mimeType: 'text/plain', buffer: Buffer.from('The boiler service is on 14 March.') };

/** A photo the browser draws itself, `width` pixels wide. */
const photo = async (page: Page, width: number) => {
  const base64 = await page.evaluate((size) => {
    const canvas = document.createElement('canvas');
    canvas.width = size;
    canvas.height = size / 2;
    const context = canvas.getContext('2d')!;
    context.fillStyle = '#c96';
    context.fillRect(0, 0, size, size / 2);
    return canvas.toDataURL('image/jpeg').split(',')[1];
  }, width);
  return { name: 'boiler.jpeg', mimeType: 'image/jpeg', buffer: Buffer.from(base64, 'base64') };
};

test.describe('Files in the chat', () => {
  const stub = new LLMStub();
  let asked: StubRequest[] = [];
  test.beforeAll(() => stub.start());
  test.afterAll(() => stub.stop());
  test.use({ asThrowawayUser: true });
  test.beforeEach(async ({ page, adminRequest }) => {
    asked = [];
    await stub.useAsBackendModel(adminRequest);
    await trackChatSocketOpen(page);
    await page.goto('/chat');
    await waitForOpenChatSocket(page);
  });
  test.afterEach(async ({ adminRequest }) => {
    await LLMStub.resetBackendModel(adminRequest);
  });

  test('a photo and a document go with the message, and stay in the chat', async ({ page }) => {
    stub.reply((request) => {
      if (!isBriefingRequest(request)) asked.push(request);
      return { chunks: ['It is on 14 March.'] };
    });
    const chat = page.getByTestId('chat-page');
    const uploaded = page.waitForResponse((response) => response.url().endsWith('/api/chat/attachments') && response.request().method() === 'POST');
    await chat.getByLabel('Images or documents').setInputFiles([await photo(page, 4000), NOTES]);
    await uploaded;
    const files = chat.getByRole('list', { name: 'Attached files' });
    await expect(files.getByText('boiler.jpg')).toBeVisible();
    // Drawn anew at a size models use.
    await expect.poll(() => files.locator('img').evaluate((image: HTMLImageElement) => image.naturalWidth)).toBe(2048);

    await chat.getByPlaceholder('Ask a question...').fill('When is the service?');
    await chat.getByRole('button', { name: 'Send message' }).click();
    await expect(chat.getByText('It is on 14 March.')).toBeVisible();

    const request = asked.find((candidate) => lastUserMessage(candidate).includes('When is the service?'))!;
    expect(request.imageCount).toBe(1);
    expect(request.messages.map((message) => message.content).join('\n')).toContain('The boiler service is on 14 March.');

    await page.reload();
    const history = chat.getByLabel('Conversation history');
    await expect(history.getByRole('img', { name: 'boiler.jpg' })).toBeVisible();
    const link = history.getByRole('link', { name: 'notes.txt' });
    const [download] = await Promise.all([page.waitForEvent('download'), link.click()]);
    expect(download.suggestedFilename()).toBe('notes.txt');
    await expect(chat.getByRole('button', { name: 'Remove notes.txt' })).toHaveCount(0);
  });

  test('a file can be sent alone, taken back while it waits, and a wrong one says why', async ({ page }) => {
    const gate = deferred();
    stub.reply((request) => {
      if (!isBriefingRequest(request)) asked.push(request);
      return { chunks: ['Reading', ' done.'], gate: asked.length === 1 ? gate.promise : undefined };
    });
    const chat = page.getByTestId('chat-page');
    const picker = chat.getByLabel('Images or documents');
    await picker.setInputFiles({ name: 'tool.exe', mimeType: 'application/octet-stream', buffer: Buffer.from('MZ\0\0') });
    await expect(chat.getByRole('alert')).toBeVisible();
    await expect(chat.getByRole('button', { name: 'Send message' })).toBeDisabled();
    await chat.getByRole('button', { name: 'Remove tool.exe' }).click();

    await picker.setInputFiles(NOTES);
    await chat.getByRole('button', { name: 'Send message' }).click();
    await expect(chat.getByText('Reading')).toBeVisible();

    // While Janus replies, a message with a file waits; taken back, its file is in the input again.
    await picker.setInputFiles({ ...NOTES, name: 'more.txt' });
    await chat.getByRole('button', { name: 'Queue message' }).click();
    const queue = chat.getByRole('list', { name: 'Queued messages' });
    await expect(queue.getByText('1 file')).toBeVisible();
    await expect(queue.getByRole('button', { name: 'Send now' })).toHaveCount(0);
    await queue.getByRole('button', { name: 'Edit queued message: 1 file' }).click();
    await expect(chat.getByRole('button', { name: 'Remove more.txt' })).toBeVisible();
    gate.release();
    await expect(chat.getByText('Reading done.')).toBeVisible();
  });
});
