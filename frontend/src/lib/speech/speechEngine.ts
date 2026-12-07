/**
 * Speech in and out for chat (dictation and talk mode), behind one small interface so
 * the engine can change without touching the UI. Today the only engine is the browser's
 * own (`browserSpeech.ts`); a Janus-hosted engine (local transcription) can implement the
 * same interface later and be returned by `getSpeechEngine()`.
 */
import { createBrowserSpeechEngine } from './browserSpeech';

/** Why listening failed; `no-speech` and `aborted` are routine, the rest need the user. */
export type RecognitionErrorKind = 'not-allowed' | 'no-speech' | 'aborted' | 'network' | 'unavailable' | 'other';

export interface RecognitionHandlers {
  /** The words heard so far in the current phrase (not final yet). */
  onInterim?: (text: string) => void;
  /** A finished phrase. */
  onFinal: (text: string) => void;
  /** Listening ended: after the user paused (single phrase), `stop()`, or an error. */
  onEnd: () => void;
  onError?: (kind: RecognitionErrorKind) => void;
}

interface ListenOptions {
  /** BCP 47 language tag, e.g. `de-DE`. */
  lang: string;
  /** Keep listening across pauses (dictation) instead of ending after one phrase (talk mode). */
  continuous: boolean;
}

export interface RecognitionSession {
  /** Stop listening and deliver what was heard. */
  stop: () => void;
  /** Stop listening and drop what was heard. */
  abort: () => void;
}

export interface SpeechEngine {
  readonly id: string;
  /** Whether this browser can listen (speech to text). */
  readonly canListen: boolean;
  /** Whether this browser can speak (text to speech). */
  readonly canSpeak: boolean;
  /** Where the user's audio goes, shown before they talk. */
  readonly privacyNote: string;
  /** Starts listening; `null` when this browser cannot. */
  listen: (options: ListenOptions, handlers: RecognitionHandlers) => RecognitionSession | null;
  /** Queues `text` to be read aloud after anything already queued; `onEnd` runs when it was read or cancelled. */
  speak: (text: string, lang: string, onEnd?: () => void) => void;
  /** Stops reading and drops everything queued. */
  cancelSpeech: () => void;
}

let engineOverride: SpeechEngine | null = null;

/** Replaces the engine (tests and stories); `null` restores the default. */
export const setSpeechEngine = (engine: SpeechEngine | null) => {
  engineOverride = engine;
};

let defaultEngine: SpeechEngine | null = null;

/** The engine chat uses: the browser's speech APIs. */
export const getSpeechEngine = (): SpeechEngine => {
  if (engineOverride) return engineOverride;
  defaultEngine ??= createBrowserSpeechEngine();
  return defaultEngine;
};

/** The language to listen and speak in: the browser's. */
export const speechLanguage = (): string =>
  (typeof navigator !== 'undefined' && navigator.language) || 'en-US';
