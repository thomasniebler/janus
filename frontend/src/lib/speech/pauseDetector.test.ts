import { describe, expect, it } from 'vitest';
import { createPauseDetector, MAX_PHRASE_MS, PAUSE_MS, SILENCE_MS } from './pauseDetector';

const STEP = 50;

/** Plays `[level, duration]` pieces; returns when each state was first seen. */
const play = (...pieces: [level: number, ms: number][]) => {
  const detect = createPauseDetector();
  const seen: Record<string, number> = {};
  let now = 1000;
  for (const [level, ms] of pieces) {
    for (let elapsed = 0; elapsed < ms; elapsed += STEP) {
      seen[detect(level, now)] ??= now - 1000;
      if ('finished' in seen || 'silent' in seen) return seen;
      now += STEP;
    }
  }
  return seen;
};

describe('createPauseDetector', () => {
  it('ends a phrase after the pause that follows it', () => {
    const seen = play([0.002, 1000], [0.1, 2000], [0.002, 3000]);
    expect(seen.finished).toBeGreaterThanOrEqual(3000 + PAUSE_MS - STEP);
    expect(seen.finished).toBeLessThanOrEqual(3000 + PAUSE_MS + STEP);
  });

  it('does not end it at a breath', () => {
    expect(play([0.002, 500], [0.1, 1000], [0.002, PAUSE_MS / 2], [0.1, 1000]).finished).toBeUndefined();
  });

  it('gives up when nobody speaks, whatever the room sounds like', () => {
    expect(play([0.002, 20_000]).silent).toBe(SILENCE_MS);
    expect(play([0.05, 20_000]).silent).toBe(SILENCE_MS);
  });

  it('hears speech over a loud room, and its end', () => {
    const seen = play([0.03, 1000], [0.2, 1500], [0.03, 3000]);
    expect(seen.finished).toBeGreaterThan(2500);
  });

  it('ignores a click', () => {
    expect(play([0.002, 500], [0.5, STEP], [0.002, 20_000])).toEqual({ waiting: 0, silent: SILENCE_MS });
  });

  it('ends a phrase that never pauses', () => {
    expect(play([0.002, 100], [0.1, MAX_PHRASE_MS * 2]).finished).toBe(MAX_PHRASE_MS);
  });
});
