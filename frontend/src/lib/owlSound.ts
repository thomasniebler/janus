/** The sounds of the owl's secret mode, made on the spot, so there is no file to load. */
export type OwlSound = 'hoot' | 'spit' | 'squeak';

interface Tone {
  at: number;
  length: number;
  /** Pitch in hertz at the start, the middle and the end. */
  pitch: [number, number, number];
  volume: number;
}

const playTone = (audio: AudioContext, { at, length, pitch, volume }: Tone) => {
  const start = audio.currentTime + 0.03 + at;
  const end = start + length;
  const loudness = audio.createGain();
  loudness.gain.setValueAtTime(0, start);
  loudness.gain.linearRampToValueAtTime(volume, start + Math.min(0.07, length / 3));
  loudness.gain.setValueAtTime(volume, start + length * 0.6);
  loudness.gain.linearRampToValueAtTime(0, end);
  loudness.connect(audio.destination);
  // A little of the octave and the twelfth, so that small phone speakers carry a low hoot.
  for (const [multiple, share] of [[1, 1], [2, 0.3], [3, 0.12]]) {
    const part = audio.createGain();
    part.gain.value = share;
    const voice = audio.createOscillator();
    voice.frequency.setValueAtTime(pitch[0] * multiple, start);
    voice.frequency.linearRampToValueAtTime(pitch[1] * multiple, start + length * 0.35);
    voice.frequency.linearRampToValueAtTime(pitch[2] * multiple, end);
    voice.connect(part).connect(loudness);
    voice.start(start);
    voice.stop(end);
  }
};

/** "HOO HOO, I'M AN OWL": one hoot a syllable, the last one long. */
const HOOTS: Tone[] = [
  { at: 0, length: 0.34, pitch: [330, 400, 350], volume: 0.3 },
  { at: 0.44, length: 0.42, pitch: [330, 400, 330], volume: 0.3 },
  { at: 1.1, length: 0.16, pitch: [360, 390, 380], volume: 0.24 },
  { at: 1.3, length: 0.16, pitch: [360, 390, 380], volume: 0.24 },
  { at: 1.52, length: 0.85, pitch: [380, 470, 290], volume: 0.34 },
];
const SQUEAKS: Tone[] = [0, 0.16, 0.5, 1.5, 1.66].map((at) => ({ at, length: 0.09, pitch: [2300, 3100, 2500], volume: 0.05 }));
const PLOP: Tone = { at: 0.14, length: 0.13, pitch: [520, 260, 120], volume: 0.3 };
const SPIT_SECONDS = 0.2;

const playSpit = (audio: AudioContext) => {
  const noise = audio.createBuffer(1, Math.ceil(audio.sampleRate * SPIT_SECONDS), audio.sampleRate);
  const samples = noise.getChannelData(0);
  for (let index = 0; index < samples.length; index += 1) samples[index] = (Math.random() * 2 - 1) * (1 - index / samples.length) ** 2;
  const puff = audio.createBufferSource();
  puff.buffer = noise;
  const mouth = audio.createBiquadFilter();
  mouth.type = 'bandpass';
  mouth.frequency.value = 1100;
  const loudness = audio.createGain();
  loudness.gain.value = 0.4;
  puff.connect(mouth).connect(loudness).connect(audio.destination);
  puff.start(audio.currentTime + 0.03);
  playTone(audio, PLOP);
};

/** A mouth for the owl; the page shares `owlSound`. */
export const createOwlSound = () => {
  let context: AudioContext | null = null;
  return {
    /** Browsers allow sound only after a tap or key press on the page; call this in one. */
    allow: (): void => {
      if (typeof AudioContext === 'undefined') return;
      context ??= new AudioContext();
      if (context.state !== 'running') void context.resume().catch(() => undefined);
    },
    /** Plays `sound`; silent in a tab in the background and until the browser allows sound. */
    play: (sound: OwlSound): void => {
      if (!context || context.state === 'closed' || document.hidden) return;
      const audio = context;
      if (sound === 'spit') playSpit(audio);
      else for (const tone of sound === 'hoot' ? HOOTS : SQUEAKS) playTone(audio, tone);
    },
  };
};

export const owlSound = createOwlSound();
