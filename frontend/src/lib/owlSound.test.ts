import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { createOwlSound } from './owlSound';

const started = vi.fn();

const param = () => ({ value: 0, setValueAtTime: vi.fn(), linearRampToValueAtTime: vi.fn() });
const node = (extra: object = {}) => {
  const self = { connect: vi.fn((next: unknown) => next), start: started, stop: vi.fn(), gain: param(), frequency: param(), ...extra };
  return self;
};

class FakeAudioContext {
  state = 'suspended';
  currentTime = 0;
  sampleRate = 100;
  destination = {};
  resume = vi.fn(async () => {
    this.state = 'running';
  });
  createGain = () => node();
  createOscillator = () => node();
  createBiquadFilter = () => node({ type: '' });
  createBufferSource = () => node({ buffer: null });
  createBuffer = (_channels: number, length: number) => ({ getChannelData: () => new Float32Array(length) });
}

describe('owlSound', () => {
  beforeEach(() => started.mockClear());
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it('stays silent until a tap allowed sound', () => {
    vi.stubGlobal('AudioContext', FakeAudioContext);
    const mouth = createOwlSound();
    mouth.play('hoot');
    expect(started).not.toHaveBeenCalled();
    mouth.allow();
    for (const sound of ['hoot', 'spit', 'squeak'] as const) {
      started.mockClear();
      mouth.play(sound);
      expect(started).toHaveBeenCalled();
    }
  });

  it('stays silent in a tab in the background', () => {
    vi.stubGlobal('AudioContext', FakeAudioContext);
    const mouth = createOwlSound();
    mouth.allow();
    vi.spyOn(document, 'hidden', 'get').mockReturnValue(true);
    mouth.play('hoot');
    expect(started).not.toHaveBeenCalled();
  });

  it('does without Web Audio', () => {
    vi.stubGlobal('AudioContext', undefined);
    const mouth = createOwlSound();
    mouth.allow();
    expect(() => mouth.play('hoot')).not.toThrow();
  });
});
