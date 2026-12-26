import type { RecognitionErrorKind, RecognitionHandlers, RecognitionSession } from './speechEngine';
import { createPauseDetector } from './pauseDetector';

const LEVEL_INTERVAL_MS = 50;
const RECOGNISING = 'Recognising…';
/** What browsers can record, best first: Chrome and Firefox, then Safari. */
const RECORDING_TYPES = ['audio/webm;codecs=opus', 'audio/mp4', 'audio/ogg;codecs=opus'];

export const canRecord = (): boolean =>
  typeof navigator !== 'undefined' &&
  typeof navigator.mediaDevices?.getUserMedia === 'function' &&
  typeof MediaRecorder !== 'undefined' &&
  typeof AudioContext !== 'undefined';

let sharedContext: AudioContext | null = null;

/**
 * The page's audio context. Browsers only let one make sound that was resumed after a tap, so
 * starting to listen (a tap) also unlocks Janus's voice.
 */
export const audioContext = (): AudioContext => {
  if (!sharedContext || sharedContext.state === 'closed') sharedContext = new AudioContext();
  if (sharedContext.state === 'suspended') void sharedContext.resume().catch(() => undefined);
  return sharedContext;
};

/** Records one phrase from `stream`; `finish` ends it and resolves with the recording. */
const recordPhrase = (stream: MediaStream) => {
  const mimeType = RECORDING_TYPES.find((type) => MediaRecorder.isTypeSupported(type));
  const recorder = new MediaRecorder(stream, mimeType ? { mimeType } : undefined);
  const chunks: Blob[] = [];
  recorder.ondataavailable = (event) => {
    if (event.data.size > 0) chunks.push(event.data);
  };
  recorder.start();
  return {
    detect: createPauseDetector(),
    spoke: false,
    finish: () =>
      new Promise<Blob>((resolve) => {
        const deliver = () => resolve(new Blob(chunks, { type: recorder.mimeType || mimeType || 'audio/webm' }));
        recorder.onstop = deliver;
        if (recorder.state === 'inactive') deliver();
        else recorder.stop();
      }),
  };
};

/** Reads the loudness of `stream` (root mean square, 0 to 1). */
const levelMeter = (stream: MediaStream) => {
  const context = audioContext();
  const source = context.createMediaStreamSource(stream);
  const analyser = context.createAnalyser();
  analyser.fftSize = 1024;
  source.connect(analyser);
  const samples = new Float32Array(analyser.fftSize);
  return {
    read: () => {
      analyser.getFloatTimeDomainData(samples);
      return Math.sqrt(samples.reduce((sum, sample) => sum + sample * sample, 0) / samples.length);
    },
    close: () => source.disconnect(),
  };
};

const errorKind = (error: unknown): RecognitionErrorKind =>
  error instanceof DOMException && ['NotAllowedError', 'NotFoundError', 'SecurityError'].includes(error.name)
    ? 'not-allowed'
    : 'other';

type Transcribe = (audio: Blob, signal: AbortSignal) => Promise<string>;

/**
 * Listens with the microphone and turns each phrase (speech up to a pause) into text with
 * `transcribe`. A single phrase ends the session; a continuous one goes on until `stop()`.
 */
export const listenWithRecorder = (
  transcribe: Transcribe,
  continuous: boolean,
  handlers: RecognitionHandlers
): RecognitionSession => {
  const abortion = new AbortController();
  let phrase: ReturnType<typeof recordPhrase> | null = null;
  let release = () => {};
  let stopping = false;
  // Phrases are delivered in the order they were spoken.
  let delivered: Promise<void> = Promise.resolve();

  const deliver = (recording: Promise<Blob>) => {
    handlers.onInterim?.(RECOGNISING);
    delivered = delivered.then(async () => {
      const text = await transcribe(await recording, abortion.signal);
      if (abortion.signal.aborted) return;
      handlers.onInterim?.('');
      if (text) handlers.onFinal(text);
    });
    // Reported by `end`, which waits for all of them.
    delivered.catch(() => undefined);
  };

  const end = async () => {
    if (stopping) return;
    stopping = true;
    const last = phrase;
    phrase = null;
    if (last?.spoke) deliver(last.finish());
    else await last?.finish();
    release();
    try {
      await delivered;
    } catch (error) {
      if (!abortion.signal.aborted) handlers.onError?.('network', error);
    }
    if (!abortion.signal.aborted) handlers.onEnd();
  };

  const watch = (stream: MediaStream) => {
    const meter = levelMeter(stream);
    phrase = recordPhrase(stream);
    const timer = window.setInterval(() => {
      if (!phrase) return;
      const state = phrase.detect(meter.read(), performance.now());
      phrase.spoke ||= state === 'speaking' || state === 'finished';
      if (state !== 'finished' && state !== 'silent') return;
      if (!continuous) {
        void end();
        return;
      }
      const done = phrase;
      phrase = recordPhrase(stream);
      if (state === 'finished') {
        deliver(done.finish());
        delivered.catch(() => void end());
      } else void done.finish();
    }, LEVEL_INTERVAL_MS);
    release = () => {
      window.clearInterval(timer);
      meter.close();
      stream.getTracks().forEach((track) => track.stop());
    };
  };

  audioContext(); // still inside the tap that started this
  navigator.mediaDevices
    .getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } })
    .then((stream) => {
      if (stopping || abortion.signal.aborted) stream.getTracks().forEach((track) => track.stop());
      else watch(stream);
    })
    .catch((error: unknown) => {
      if (abortion.signal.aborted || stopping) return;
      stopping = true;
      release();
      handlers.onError?.(errorKind(error), error);
      handlers.onEnd();
    });

  return {
    stop: () => void end(),
    abort: () => {
      abortion.abort();
      void end();
    },
  };
};
