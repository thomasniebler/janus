import { audioContext } from './recorder';

interface Clip {
  audio: Promise<AudioBuffer>;
  controller: AbortController;
  onEnd?: () => void;
  /** Reads the text another way when its audio cannot be had. */
  fallback: (onEnd: () => void) => void;
}

/** Plays clips one after the other; the next ones already load while one plays. */
export const createAudioQueue = () => {
  let clips: Clip[] = [];
  let playing: AudioBufferSourceNode | null = null;
  let busy = false;

  const playNext = async () => {
    const clip = clips[0];
    if (busy || !clip) return;
    busy = true;
    const finish = () => {
      if (clips[0] !== clip) return; // cancelled meanwhile
      playing = null;
      busy = false;
      clips.shift();
      clip.onEnd?.();
      void playNext();
    };
    try {
      const buffer = await clip.audio;
      if (clips[0] !== clip) return;
      const source = audioContext().createBufferSource();
      source.buffer = buffer;
      source.connect(audioContext().destination);
      source.onended = finish;
      playing = source;
      source.start();
    } catch {
      if (clips[0] === clip) clip.fallback(finish);
    }
  };

  return {
    add: (load: (signal: AbortSignal) => Promise<ArrayBuffer>, fallback: Clip['fallback'], onEnd?: () => void) => {
      const controller = new AbortController();
      const audio = load(controller.signal).then((data) => audioContext().decodeAudioData(data));
      audio.catch(() => undefined); // handled when its turn comes
      clips.push({ audio, controller, onEnd, fallback });
      void playNext();
    },
    clear: () => {
      const dropped = clips;
      clips = [];
      busy = false;
      const source = playing;
      playing = null;
      if (source) {
        source.onended = null;
        source.stop();
      }
      for (const clip of dropped) {
        clip.controller.abort();
        clip.onEnd?.();
      }
    },
  };
};
