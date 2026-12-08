import type { RecognitionErrorKind, SpeechEngine } from './speechEngine';

// The Web Speech API is not in TypeScript's DOM types; only what chat uses is typed here.
interface RecognitionAlternative {
  transcript: string;
}
interface RecognitionResult {
  readonly isFinal: boolean;
  readonly length: number;
  [index: number]: RecognitionAlternative;
}
interface RecognitionResultEvent {
  readonly resultIndex: number;
  readonly results: { readonly length: number; [index: number]: RecognitionResult };
}
interface BrowserRecognition {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  maxAlternatives: number;
  onresult: ((event: RecognitionResultEvent) => void) | null;
  onerror: ((event: { error: string }) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
  abort: () => void;
}
type RecognitionConstructor = new () => BrowserRecognition;

const recognitionConstructor = (): RecognitionConstructor | null => {
  if (typeof window === 'undefined') return null;
  const scope = window as unknown as {
    SpeechRecognition?: RecognitionConstructor;
    webkitSpeechRecognition?: RecognitionConstructor;
  };
  return scope.SpeechRecognition ?? scope.webkitSpeechRecognition ?? null;
};

const synthesis = (): SpeechSynthesis | null =>
  typeof window !== 'undefined' && 'speechSynthesis' in window && typeof SpeechSynthesisUtterance !== 'undefined'
    ? window.speechSynthesis
    : null;

const ERROR_KINDS: Record<string, RecognitionErrorKind> = {
  'not-allowed': 'not-allowed',
  'service-not-allowed': 'not-allowed',
  'audio-capture': 'not-allowed',
  'no-speech': 'no-speech',
  aborted: 'aborted',
  network: 'network',
  'language-not-supported': 'unavailable',
};

// Names of the natural-sounding voices browsers and systems ship, best first.
const PREFERRED_VOICE_HINTS = ['natural', 'neural', 'premium', 'enhanced', 'google'];

/** The best installed voice for `lang`: same language and region first, then a natural-sounding one. */
export const pickVoice = (voices: SpeechSynthesisVoice[], lang: string): SpeechSynthesisVoice | null => {
  const wanted = lang.toLowerCase();
  const base = wanted.split('-')[0];
  const sameLanguage = voices.filter((voice) => voice.lang.toLowerCase().split(/[-_]/)[0] === base);
  if (sameLanguage.length === 0) return null;
  const score = (voice: SpeechSynthesisVoice) => {
    const name = voice.name.toLowerCase();
    const hint = PREFERRED_VOICE_HINTS.findIndex((part) => name.includes(part));
    return (
      (voice.lang.toLowerCase().replace('_', '-') === wanted ? 100 : 0) +
      (hint === -1 ? 0 : 50 - hint * 10) +
      (voice.default ? 5 : 0)
    );
  };
  return [...sameLanguage].sort((a, b) => score(b) - score(a))[0];
};

const PRIVACY_NOTE =
  'Speech is recognised by your browser: Chrome and Edge send the audio to Google or Microsoft for this, ' +
  'Safari may too. Janus only receives the text. Replies are read aloud by your device.';

/** The browser's Web Speech API: recognition where the browser has it, synthesis almost everywhere. */
export const createBrowserSpeechEngine = (): SpeechEngine => {
  // Utterances being read; kept referenced so the browser does not drop their end events.
  const speaking = new Set<SpeechSynthesisUtterance>();

  return {
    id: 'browser',
    get canListen() {
      return recognitionConstructor() !== null;
    },
    get canSpeak() {
      return synthesis() !== null;
    },
    privacyNote: PRIVACY_NOTE,

    listen(options, handlers) {
      const Recognition = recognitionConstructor();
      if (!Recognition) return null;
      const recognition = new Recognition();
      recognition.lang = options.lang;
      recognition.continuous = options.continuous;
      recognition.interimResults = true;
      recognition.maxAlternatives = 1;
      let aborted = false;
      recognition.onresult = (event) => {
        if (aborted) return;
        let interim = '';
        for (let index = event.resultIndex; index < event.results.length; index += 1) {
          const result = event.results[index];
          const text = result[0]?.transcript ?? '';
          if (result.isFinal) handlers.onFinal(text.trim());
          else interim += text;
        }
        handlers.onInterim?.(interim.trim());
      };
      recognition.onerror = (event) => handlers.onError?.(ERROR_KINDS[event.error] ?? 'other');
      recognition.onend = () => handlers.onEnd();
      try {
        recognition.start();
      } catch {
        return null;
      }
      return {
        stop: () => recognition.stop(),
        abort: () => {
          aborted = true;
          recognition.abort();
        },
      };
    },

    speak(text, lang, onEnd) {
      const speech = synthesis();
      if (!speech || !text.trim()) {
        onEnd?.();
        return;
      }
      const utterance = new SpeechSynthesisUtterance(text);
      utterance.lang = lang;
      const voice = pickVoice(speech.getVoices(), lang);
      if (voice) utterance.voice = voice;
      let ended = false;
      const finish = () => {
        if (ended) return;
        ended = true;
        speaking.delete(utterance);
        onEnd?.();
      };
      utterance.onend = finish;
      utterance.onerror = finish;
      speaking.add(utterance);
      speech.speak(utterance);
    },

    cancelSpeech() {
      const pending = [...speaking];
      speaking.clear();
      synthesis()?.cancel();
      // Browsers do not reliably fire end events for cancelled utterances.
      for (const utterance of pending) utterance.onend?.(new Event('end') as SpeechSynthesisEvent);
    },
  };
};
