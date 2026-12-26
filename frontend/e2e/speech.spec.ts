import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { startFakeUpstream, type FakeUpstream } from './fake-upstream';
import { expect, test } from './fixtures';
import { api, trackChatSocketOpen, waitForOpenChatSocket } from './helpers';
import { lastUserMessage, LLMStub } from './llm-stub';

// Talking to Janus through a speech provider: Chromium records a WAV file as its microphone, so the
// real recorder, pause detection, upload, playback and the page's content policy all run. Only the
// speech server and the model are fakes.

const RATE = 16_000;

/** A mono WAV of `[loudness, seconds]` pieces. */
const wav = (...pieces: [loudness: number, seconds: number][]): Buffer => {
  const samples = pieces.flatMap(([loudness, seconds]) =>
    Array.from({ length: RATE * seconds }, (_, index) => Math.round(loudness * 32_000 * Math.sin((index * 2 * Math.PI * 300) / RATE)))
  );
  const data = Buffer.alloc(samples.length * 2);
  samples.forEach((sample, index) => data.writeInt16LE(sample, index * 2));
  const header = Buffer.alloc(44);
  header.write('RIFF', 0);
  header.writeUInt32LE(36 + data.length, 4);
  header.write('WAVEfmt ', 8);
  header.writeUInt32LE(16, 16);
  header.writeUInt16LE(1, 20);
  header.writeUInt16LE(1, 22);
  header.writeUInt32LE(RATE, 24);
  header.writeUInt32LE(RATE * 2, 28);
  header.writeUInt16LE(2, 32);
  header.writeUInt16LE(16, 34);
  header.write('data', 36);
  header.writeUInt32LE(data.length, 40);
  return Buffer.concat([header, data]);
};

const microphone = path.join(os.tmpdir(), `janus-e2e-microphone-${process.pid}.wav`);
fs.writeFileSync(microphone, wav([0, 1], [0.6, 2], [0, 30]));

test.use({
  permissions: ['microphone'],
  launchOptions: {
    args: [
      '--use-fake-device-for-media-stream',
      '--use-fake-ui-for-media-stream',
      `--use-file-for-fake-audio-capture=${microphone}`,
      '--autoplay-policy=no-user-gesture-required',
    ],
  },
});

const stub = new LLMStub();
let server: FakeUpstream;

test.beforeAll(async () => {
  await stub.start();
  server = await startFakeUpstream(0, ({ url }) => {
    if (url === '/v1/audio/transcriptions') {
      // Chromium starts the recording again whenever the microphone opens; only the first time are there words.
      const first = server.requests.filter((request) => request.url === url).length === 1;
      return { json: { text: first ? 'Was steht heute an?' : '' } };
    }
    if (url === '/v1/audio/speech') return { bytes: wav([0.3, 0.2]) };
    return undefined;
  });
});
test.afterAll(async () => {
  await stub.stop();
  await server.close();
  fs.rmSync(microphone, { force: true });
});
test.afterEach(async ({ adminRequest }) => {
  await LLMStub.resetBackendModel(adminRequest);
  await api(adminRequest, 'put', '/api/speech', {
    speech_provider: null,
    voice_provider: null,
    speech_language: null,
    speech_base_url: null,
  });
});

test('an own speech server chosen in Settings listens in talk mode and reads the reply aloud', async ({ page }) => {
  await stub.useAsBackendModel(page);
  stub.reply((request) =>
    lastUserMessage(request).includes('Was steht heute an?') ? { chunks: ['Zwei Termine. ', 'Der erste ist um neun.'] } : { chunks: ['?'] }
  );

  await page.goto('/settings?tab=system&sub=capabilities');
  const card = page.getByTestId('speech-config');
  await card.getByLabel('Speech recognition').selectOption('local');
  await card.getByLabel('Voice for spoken replies').selectOption('local');
  await card.getByLabel('Language you speak').selectOption('de-DE');
  await card.getByRole('button', { name: 'Save speech settings' }).click();
  await expect(card.getByRole('alert')).toContainText('needs its address');
  await card.getByLabel('Address of your speech server').fill(`${server.url}/v1`);
  await card.getByRole('button', { name: 'Save speech settings' }).click();
  await expect(card.getByText('Speech settings saved.')).toBeVisible();
  await page.reload();
  await expect(card.getByLabel('Speech recognition')).toHaveValue('local');
  await expect(card.getByLabel('Language you speak')).toHaveValue('de-DE');

  await trackChatSocketOpen(page);
  await page.goto('/chat');
  await waitForOpenChatSocket(page);
  const chat = page.getByTestId('chat-page');
  await chat.getByRole('button', { name: 'New Chat' }).click();
  await chat.getByRole('button', { name: 'Talk to Janus' }).click();
  const panel = chat.getByRole('region', { name: 'Talk mode' });
  await expect(panel).toContainText('your own speech server');

  await expect(chat.getByText('Was steht heute an?', { exact: true })).toBeVisible({ timeout: 20_000 });
  await expect(chat.getByText('Zwei Termine. Der erste ist um neun.')).toBeVisible();
  const spoken = () =>
    server.requests.filter((request) => request.url === '/v1/audio/speech').map((request) => (JSON.parse(request.body) as { input: string }).input);
  // The sentences load side by side, so either may arrive first; `serverSpeech.test.ts` checks that they play in order.
  await expect.poll(() => spoken().sort()).toEqual(['Der erste ist um neun.', 'Zwei Termine.']);
  // Both were played (nothing blocked them), so Janus listens again.
  await expect(panel.getByText('Listening…')).toBeVisible();
  const heard = server.requests.find((request) => request.url === '/v1/audio/transcriptions');
  expect(heard?.body).toMatch(/name="language"\s+de\s/);
  await panel.getByRole('button', { name: 'End talk mode' }).click();
});
