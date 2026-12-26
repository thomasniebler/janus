import type { SpeechStatus } from '../../speechApi';

/** A fresh install: the browser listens and reads aloud. */
export const speechStatus = (overrides: Partial<SpeechStatus> = {}): SpeechStatus => ({
  speech_provider: null,
  speech_model: null,
  speech_language: null,
  speech_ready: false,
  voice_provider: null,
  voice_model: null,
  voice_name: null,
  voice_ready: false,
  speech_base_url: null,
  speech_default_models: { openai: 'gpt-transcribe', gemini: 'gemini-transcribe-1', local: 'whisper-1' },
  voice_default_models: { gemini: 'gemini-3.8-flash-lite-tts', local: 'tts-1' },
  voice_default_names: { gemini: 'Kore', local: 'alloy' },
  max_spoken_chars: 2000,
  ...overrides,
});
