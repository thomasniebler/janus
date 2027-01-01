import React, { useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';

import { owlSound, type OwlSound } from '../../lib/owlSound';
import { pickPageWord } from '../../lib/pageWord';
import { isSecretOwlOn, rememberSecretOwl } from '../../lib/secretOwl';
import type { OwlMood } from './Owl';
import { SecretOwlScene, type Scene } from './SecretOwlScene';

/** This many taps on the owl within `TAP_WINDOW_MS` switch its secret mode on, and off again. */
const TAPS = 5;
const TAP_WINDOW_MS = 3000;
const SCENE_MS = 3200;
const HUNT_MS = 5500;
const MIN_PAUSE_MS = 15_000;
const MAX_PAUSE_MS = 40_000;

const pickAct = (): Scene['act'] => {
  const chance = Math.random();
  if (chance < 0.45) return 'hoot';
  // A flight across the page is the opposite of reduced motion.
  const mayFly = !window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
  return chance < 0.7 || !mayFly ? 'fluff' : 'hunt';
};

const huntScene = (owl: HTMLElement): Scene => {
  const { left, top, width } = owl.getBoundingClientRect();
  const wing = owl.querySelector('[data-owl-wing]');
  const word = Math.random() < 0.5 ? pickPageWord() : null;
  return {
    act: 'hunt',
    prey: word ? { kind: 'word', word } : { kind: 'mouse' },
    start: word ?? { x: window.innerWidth * 0.6, y: window.innerHeight * (0.45 + Math.random() * 0.25) },
    owl: { x: left, y: top, width },
    wing: wing ? getComputedStyle(wing).fill : 'currentColor',
  };
};

const MOOD_IN_ACT: Partial<Record<Scene['act'], OwlMood>> = { hoot: 'wild', hunt: 'alert' };

const soundOf = (scene: Scene): OwlSound | null => {
  if (scene.act === 'hoot') return 'hoot';
  if (scene.act === 'fluff') return 'spit';
  return scene.act === 'hunt' && scene.prey.kind === 'mouse' ? 'squeak' : null;
};

interface SecretOwlProps {
  /** What the owl shows when it behaves. */
  mood: OwlMood;
  /** Sizes and places the owl; the drawing inside fills it. */
  className: string;
  /** Draws the owl in the mood it is in right now. */
  children: (mood: OwlMood) => React.ReactNode;
}

/**
 * An easter egg around an owl: in its secret mode it hoots, spits out balls of fluff, or leaves
 * its place to chase a mouse or a word across the page, each with its sound. Pure decoration.
 */
export const SecretOwl: React.FC<SecretOwlProps> = ({ mood, className, children }) => {
  const owlRef = useRef<HTMLSpanElement>(null);
  const tapsRef = useRef<number[]>([]);
  const [isOn, setIsOn] = useState(isSecretOwlOn);
  const [scene, setScene] = useState<Scene | null>(null);

  const play = (act: Scene['act']) => {
    const owl = owlRef.current;
    const beak = owl?.querySelector('[data-owl-beak]')?.getBoundingClientRect();
    if (!owl || !beak) return;
    const next: Scene = act === 'hunt' ? huntScene(owl) : { act, beak: { x: beak.left + beak.width / 2, y: beak.bottom } };
    setScene(next);
    const sound = soundOf(next);
    if (sound) owlSound.play(sound);
  };

  useEffect(() => {
    if (scene) {
      const timer = setTimeout(() => setScene(null), scene.act === 'hunt' ? HUNT_MS : SCENE_MS);
      return () => clearTimeout(timer);
    }
    if (!isOn) return undefined;
    const pause = MIN_PAUSE_MS + Math.random() * (MAX_PAUSE_MS - MIN_PAUSE_MS);
    const timer = setTimeout(() => play(pickAct()), pause);
    return () => clearTimeout(timer);
  }, [isOn, scene]);

  // After a reload the browser is mute until the first tap or key press anywhere on the page.
  useEffect(() => {
    if (!isOn) return undefined;
    const gestures = ['pointerup', 'keydown'] as const;
    gestures.forEach((gesture) => document.addEventListener(gesture, owlSound.allow));
    return () => gestures.forEach((gesture) => document.removeEventListener(gesture, owlSound.allow));
  }, [isOn]);

  const handleTap = () => {
    const now = Date.now();
    tapsRef.current = [...tapsRef.current.filter((tap) => now - tap < TAP_WINDOW_MS), now];
    if (tapsRef.current.length < TAPS) return;
    tapsRef.current = [];
    owlSound.allow();
    rememberSecretOwl(!isOn);
    setIsOn(!isOn);
    play(isOn ? 'goodbye' : 'hoot');
  };

  return (
    <span ref={owlRef} onClick={handleTap} className={`touch-manipulation select-none ${className}`}>
      <span className={`block ${scene?.act === 'hunt' ? 'opacity-0' : ''}`}>{children((scene && MOOD_IN_ACT[scene.act]) ?? mood)}</span>
      {scene && createPortal(<SecretOwlScene scene={scene} flyingOwl={children('alert')} />, document.body)}
    </span>
  );
};
