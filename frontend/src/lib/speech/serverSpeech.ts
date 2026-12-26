import { speechApi, type SpeechStatus } from '../../speechApi';
import { createAudioQueue } from './audioQueue';
import { providerLabel } from './providers';
import { canRecord, listenWithRecorder } from './recorder';
import type { SpeechEngine } from './speechEngine';

const privacyNote = (status: SpeechStatus): string => {
  const listening = status.speech_ready
    ? `Your recording and the last lines of this chat go to ${providerLabel(status.speech_provider)} to be recognised; Janus does not keep it.`
    : 'Speech is recognised by your browser, which may send the audio to its maker.';
  const speaking = status.voice_ready
    ? `Replies are read aloud by ${providerLabel(status.voice_provider)}.`
    : 'Replies are read aloud by your device.';
  return `${listening} ${speaking}`;
};

/**
 * Speech through the providers chosen in Settings. Whatever half is left to the browser (or a sentence
 * the provider could not read) goes to `browser`.
 */
export const createServerSpeechEngine = (status: SpeechStatus, browser: SpeechEngine): SpeechEngine => {
  const queue = createAudioQueue();
  return {
    id: 'server',
    get canListen() {
      return status.speech_ready ? canRecord() : browser.canListen;
    },
    get canSpeak() {
      return status.voice_ready || browser.canSpeak;
    },
    privacyNote: privacyNote(status),

    listen(options, handlers) {
      if (!status.speech_ready) return browser.listen(options, handlers);
      if (!canRecord()) return null;
      return listenWithRecorder(
        (audio, signal) => speechApi.transcribe(audio, options.conversationId ?? null, signal),
        options.continuous,
        handlers
      );
    },

    speak(text, lang, onEnd) {
      if (!status.voice_ready) {
        browser.speak(text, lang, onEnd);
        return;
      }
      const limit = status.max_spoken_chars;
      for (let from = 0; from < Math.max(text.length, 1); from += limit) {
        const part = text.slice(from, from + limit);
        queue.add(
          (signal) => speechApi.speak(part, signal),
          (done) => browser.speak(part, lang, done),
          from + limit >= text.length ? onEnd : undefined
        );
      }
    },

    cancelSpeech() {
      queue.clear();
      browser.cancelSpeech();
    },
  };
};
