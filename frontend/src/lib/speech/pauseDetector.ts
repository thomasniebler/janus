/** What the microphone level says about the phrase being recorded. */
export type PhraseState =
  /** Nobody spoke yet. */
  | 'waiting'
  | 'speaking'
  /** The user spoke and then paused. */
  | 'finished'
  /** Nobody spoke for a while. */
  | 'silent';

export const PAUSE_MS = 1200;
export const SILENCE_MS = 8000;
export const MAX_PHRASE_MS = 60_000;
/** Sound has to last this long to count as speech, so a click or a cough does not. */
const MIN_SPEECH_MS = 150;
const MIN_LEVEL = 0.012;
/** How far above the room's own noise speech is. */
const OVER_NOISE = 2.5;

/**
 * Finds the end of a phrase from the microphone level (0 to 1): speech is what is clearly louder than
 * the quietest the room has been. Call the returned function with each level and the time in ms.
 */
export const createPauseDetector = () => {
  let startedAt: number | null = null;
  let noise = 1;
  let loudSince: number | null = null;
  let lastLoudAt = 0;
  let spoke = false;

  return (level: number, now: number): PhraseState => {
    startedAt ??= now;
    // Follows a quieter room at once and a louder one slowly, but never the voice itself: a long
    // sentence would otherwise become the noise and be cut off.
    if (level < noise) noise = level;
    else if (level < noise * OVER_NOISE) noise += (level - noise) * 0.005;
    if (level > Math.max(MIN_LEVEL, noise * OVER_NOISE)) {
      loudSince ??= now;
      if (now - loudSince >= MIN_SPEECH_MS) spoke = true;
      lastLoudAt = now;
    } else if (!spoke) {
      loudSince = null;
    }
    if (!spoke) return now - startedAt >= SILENCE_MS ? 'silent' : 'waiting';
    return now - lastLoudAt >= PAUSE_MS || now - startedAt >= MAX_PHRASE_MS ? 'finished' : 'speaking';
  };
};
