import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { speechStatus } from '../../components/features/speechFixtures';
import { speechApi } from '../../speechApi';
import { PAUSE_MS, SILENCE_MS } from './pauseDetector';
import { createServerSpeechEngine } from './serverSpeech';
import type { SpeechEngine } from './speechEngine';

/** The loudness the fake microphone hears. */
let level = 0;
let stopTrack: ReturnType<typeof vi.fn>;
let sources: FakeSource[] = [];

class FakeSource {
  buffer: unknown = null;
  onended: (() => void) | null = null;
  connect = vi.fn();
  start = vi.fn();
  stop = vi.fn();
  constructor() {
    sources.push(this);
  }
}

class FakeAudioContext {
  state = 'running';
  destination = {};
  resume = async () => undefined;
  createMediaStreamSource = () => ({ connect: vi.fn(), disconnect: vi.fn() });
  createAnalyser = () => ({ fftSize: 0, getFloatTimeDomainData: (samples: Float32Array) => samples.fill(level) });
  createBufferSource = () => new FakeSource();
  decodeAudioData = async (data: ArrayBuffer) => ({ text: new TextDecoder().decode(data) });
}

class FakeRecorder {
  static isTypeSupported = (type: string) => type === 'audio/mp4';
  state = 'inactive';
  ondataavailable: ((event: { data: Blob }) => void) | null = null;
  onstop: (() => void) | null = null;
  mimeType: string;
  constructor(_stream: unknown, options?: { mimeType?: string }) {
    this.mimeType = options?.mimeType ?? '';
  }
  start() {
    this.state = 'recording';
  }
  stop() {
    this.state = 'inactive';
    this.ondataavailable?.({ data: new Blob(['sound']) });
    this.onstop?.();
  }
}

const browser = () =>
  ({
    id: 'browser',
    canListen: false,
    canSpeak: true,
    privacyNote: '',
    listen: vi.fn(() => null),
    speak: vi.fn((_text: string, _lang: string, onEnd?: () => void) => onEnd?.()),
    cancelSpeech: vi.fn(),
  }) satisfies SpeechEngine;

const handlers = () => ({ onInterim: vi.fn(), onFinal: vi.fn(), onEnd: vi.fn(), onError: vi.fn() });
const hear = async (loudness: number, ms: number) => {
  level = loudness;
  await vi.advanceTimersByTimeAsync(ms);
};
const phrase = async () => {
  await hear(0.001, 200);
  await hear(0.2, 1000);
  await hear(0.001, PAUSE_MS + 200);
};
const spoken = (text: string) => new TextEncoder().encode(text).buffer as ArrayBuffer;

beforeEach(() => {
  vi.useFakeTimers();
  level = 0;
  sources = [];
  stopTrack = vi.fn();
  vi.stubGlobal('AudioContext', FakeAudioContext);
  vi.stubGlobal('MediaRecorder', FakeRecorder);
  Object.defineProperty(navigator, 'mediaDevices', {
    configurable: true,
    value: { getUserMedia: vi.fn(async () => ({ getTracks: () => [{ stop: stopTrack }] })) },
  });
  vi.spyOn(speechApi, 'transcribe').mockResolvedValue('Wie wird das Wetter?');
  vi.spyOn(speechApi, 'speak').mockImplementation(async (text) => spoken(text));
});
afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  Reflect.deleteProperty(navigator, 'mediaDevices');
});

const listening = speechStatus({ speech_provider: 'openai', speech_ready: true });

describe('listening through the server', () => {
  it('sends one phrase with its conversation after the pause, and closes the microphone', async () => {
    const engine = createServerSpeechEngine(listening, browser());
    const on = handlers();
    expect(engine.canListen).toBe(true);
    engine.listen({ lang: 'de-DE', continuous: false, conversationId: 7 }, on);
    await phrase();

    const [audio, conversationId] = vi.mocked(speechApi.transcribe).mock.calls[0];
    expect([audio.type, conversationId]).toEqual(['audio/mp4', 7]);
    expect(on.onFinal.mock.calls).toEqual([['Wie wird das Wetter?']]);
    expect(on.onEnd).toHaveBeenCalledTimes(1);
    expect(stopTrack).toHaveBeenCalled();
  });

  it('uploads nothing when nobody speaks', async () => {
    const on = handlers();
    createServerSpeechEngine(listening, browser()).listen({ lang: 'de-DE', continuous: false }, on);
    await hear(0.001, SILENCE_MS + 200);
    expect(on.onEnd).toHaveBeenCalledTimes(1);
    expect(speechApi.transcribe).not.toHaveBeenCalled();
  });

  it('dictates phrase by phrase, in order, until it is stopped', async () => {
    let finishFirst = (text: string) => void text;
    vi.mocked(speechApi.transcribe)
      .mockImplementationOnce(() => new Promise((resolve) => (finishFirst = resolve)))
      .mockResolvedValueOnce('zwei');
    const on = handlers();
    const session = createServerSpeechEngine(listening, browser()).listen({ lang: 'de-DE', continuous: true }, on);
    await phrase();
    await hear(0.2, 1000);
    session?.stop();
    await vi.advanceTimersByTimeAsync(0);
    expect(on.onFinal).not.toHaveBeenCalled();
    finishFirst('eins');
    await vi.advanceTimersByTimeAsync(0);
    expect(on.onFinal.mock.calls).toEqual([['eins'], ['zwei']]);
    expect(on.onEnd).toHaveBeenCalledTimes(1);
  });

  it('drops everything when aborted', async () => {
    const on = handlers();
    const session = createServerSpeechEngine(listening, browser()).listen({ lang: 'de-DE', continuous: false }, on);
    await hear(0.001, 200);
    await hear(0.2, 1000);
    session?.abort();
    await vi.advanceTimersByTimeAsync(5000);
    expect(on.onFinal).not.toHaveBeenCalled();
    expect(on.onEnd).not.toHaveBeenCalled();
    expect(stopTrack).toHaveBeenCalled();
  });

  it('reports a refused microphone and a failed recognition', async () => {
    vi.mocked(navigator.mediaDevices.getUserMedia).mockRejectedValueOnce(new DOMException('no', 'NotAllowedError'));
    const refused = handlers();
    const engine = createServerSpeechEngine(listening, browser());
    engine.listen({ lang: 'de-DE', continuous: false }, refused);
    await vi.advanceTimersByTimeAsync(0);
    expect(refused.onError.mock.calls[0][0]).toBe('not-allowed');
    expect(refused.onEnd).toHaveBeenCalledTimes(1);

    vi.mocked(speechApi.transcribe).mockRejectedValueOnce(new Error('502'));
    const failed = handlers();
    engine.listen({ lang: 'de-DE', continuous: true }, failed);
    await phrase();
    expect(failed.onError.mock.calls[0][0]).toBe('network');
    expect(failed.onEnd).toHaveBeenCalledTimes(1);
  });

  it('leaves listening to the browser while no provider is ready', () => {
    const own = browser();
    const engine = createServerSpeechEngine(speechStatus({ voice_provider: 'gemini', voice_ready: true }), own);
    engine.listen({ lang: 'de-DE', continuous: false }, handlers());
    expect(own.listen).toHaveBeenCalled();
    expect(engine.canListen).toBe(false);
    expect(engine.privacyNote).toContain('Google Gemini');
  });
});

describe('reading aloud through the server', () => {
  const speaking = speechStatus({ voice_provider: 'gemini', voice_ready: true });

  it('plays sentences one after the other', async () => {
    const engine = createServerSpeechEngine(speaking, browser());
    const ended = vi.fn();
    engine.speak('Eins.', 'de-DE', () => ended('eins'));
    engine.speak('Zwei.', 'de-DE', () => ended('zwei'));
    await vi.advanceTimersByTimeAsync(0);
    expect(speechApi.speak).toHaveBeenCalledTimes(2); // the second already loads
    expect(sources.map((source) => source.buffer)).toEqual([{ text: 'Eins.' }]);
    sources[0].onended?.();
    await vi.advanceTimersByTimeAsync(0);
    expect(sources[1].buffer).toEqual({ text: 'Zwei.' });
    sources[1].onended?.();
    expect(ended.mock.calls).toEqual([['eins'], ['zwei']]);
  });

  it('lets the device read a sentence the provider could not', async () => {
    vi.mocked(speechApi.speak).mockRejectedValueOnce(new Error('502'));
    const own = browser();
    const engine = createServerSpeechEngine(speaking, own);
    const ended = vi.fn();
    engine.speak('Eins.', 'de-DE', ended);
    await vi.advanceTimersByTimeAsync(0);
    expect(own.speak.mock.calls[0][0]).toBe('Eins.');
    expect(ended).toHaveBeenCalledTimes(1);
  });

  it('goes silent at once when cancelled, and speaks again afterwards', async () => {
    const engine = createServerSpeechEngine(speaking, browser());
    const ended = vi.fn();
    engine.speak('Eins.', 'de-DE', ended);
    engine.speak('Zwei.', 'de-DE', ended);
    await vi.advanceTimersByTimeAsync(0);
    engine.cancelSpeech();
    expect(sources[0].stop).toHaveBeenCalled();
    expect(ended).toHaveBeenCalledTimes(2);
    engine.speak('Drei.', 'de-DE');
    await vi.advanceTimersByTimeAsync(0);
    expect(sources[1].buffer).toEqual({ text: 'Drei.' });
  });

  it('splits a text longer than the server takes', async () => {
    const ended = vi.fn();
    createServerSpeechEngine({ ...speaking, max_spoken_chars: 4 }, browser()).speak('abcdefg', 'de-DE', ended);
    await vi.advanceTimersByTimeAsync(0);
    expect(vi.mocked(speechApi.speak).mock.calls.map(([text]) => text)).toEqual(['abcd', 'efg']);
    sources[0].onended?.();
    expect(ended).not.toHaveBeenCalled();
    await vi.advanceTimersByTimeAsync(0);
    sources[1].onended?.();
    expect(ended).toHaveBeenCalledTimes(1);
  });
});
