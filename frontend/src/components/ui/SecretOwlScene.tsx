import React from 'react';

import type { PageWord } from '../../lib/pageWord';

const BUBBLE_WIDTH = 248;
const SCREEN_MARGIN = 8;

/** What the owl hunts: a mouse, or a copy of a word that stands on the page. */
type Prey = { kind: 'mouse' } | { kind: 'word'; word: PageWord };

interface Point {
  x: number;
  y: number;
}

export type Scene =
  | { act: 'hoot' | 'goodbye' | 'fluff'; beak: Point }
  | {
      act: 'hunt';
      prey: Prey;
      /** Where the prey starts, and the height at which the chase crosses the page. */
      start: Point;
      /** The sitting owl, from which the flying one takes off. */
      owl: { x: number; y: number; width: number };
      wing: string;
    };

const LINES = { hoot: "HOO HOO I'M AN OWL", goodbye: 'Fine. Back to work.' } as const;

const Bubble: React.FC<{ beak: Point; text: string }> = ({ beak, text }) => {
  const half = BUBBLE_WIDTH / 2 + SCREEN_MARGIN;
  const centre = Math.max(half, Math.min(beak.x, window.innerWidth - half));
  return (
    <div
      className="secret-owl-bubble absolute rounded-2xl border-2 border-[#2b1a3d] bg-[#fffdf8] py-2 text-center text-lg font-bold leading-tight text-[#2b1a3d]"
      style={{ left: centre - BUBBLE_WIDTH / 2, top: beak.y + 10, width: BUBBLE_WIDTH }}
    >
      <span
        className="absolute -top-[9px] h-4 w-4 rotate-45 border-l-2 border-t-2 border-[#2b1a3d] bg-[#fffdf8]"
        style={{ left: BUBBLE_WIDTH / 2 + beak.x - centre - 10 }}
      />
      {text}
    </div>
  );
};

const STRANDS = Array.from({ length: 22 }, (_, index) => {
  const angle = (index * 2 * Math.PI) / 22;
  const reach = index % 2 === 0 ? 23 : 19;
  const bend = angle + 0.35;
  return `M${15 * Math.cos(angle)} ${15 * Math.sin(angle)}Q${20 * Math.cos(angle)} ${20 * Math.sin(angle)} ${reach * Math.cos(bend)} ${reach * Math.sin(bend)}`;
}).join('');

const FluffBall: React.FC<{ beak: Point }> = ({ beak }) => (
  <svg viewBox="-25 -25 50 50" className="secret-owl-fluff absolute h-11 w-11" style={{ left: beak.x - 22, top: beak.y - 22 }}>
    <g fill="none" stroke="#7d6a92" strokeWidth={2} strokeLinecap="round">
      <circle r={16} fill="#b9a7c9" />
      <path d={STRANDS} />
      <path d="M-9-4Q0-14 9-3M-10 4Q1-5 8 8M-3 11Q-9 1 2-8" />
    </g>
  </svg>
);

/** One wing, its shoulder at the right edge; the other one is its mirror image. */
const Wing: React.FC<{ fill: string; className: string }> = ({ fill, className }) => (
  <svg viewBox="0 0 100 80" className={`absolute top-[22%] w-[70%] ${className}`}>
    <path className="secret-owl-flap" fill={fill} d="M100 30Q60-8 2 12 14 24 10 34 24 38 24 50 40 50 42 62 58 58 64 70 86 66 100 62Z" />
  </svg>
);

const Mouse: React.FC = () => (
  <svg viewBox="0 0 90 44" className="h-11 w-[90px]">
    <path d="M62 30Q78 38 76 24T88 18" fill="none" stroke="#e59aa6" strokeWidth={3} strokeLinecap="round" />
    <path d="M2 32Q14 14 34 14 66 12 66 36L12 37Q4 37 2 32Z" fill="#8d8796" stroke="#2b1a3d" strokeWidth={2} />
    <circle cx={31} cy={14} r={9} fill="#e59aa6" stroke="#2b1a3d" strokeWidth={2} />
    <circle cx={16} cy={26} r={2.5} fill="#2b1a3d" />
    <circle cx={3} cy={32} r={3} fill="#e59aa6" />
  </svg>
);

const LEGS = 'M30 0 24 14M46 0 52 14M62 0 56 14M78 0 84 14';

/** The word in its own type, on legs. */
const RunningWord: React.FC<{ word: PageWord }> = ({ word }) => (
  <span className="block w-max leading-none" style={{ color: word.color, fontFamily: word.fontFamily, fontSize: `max(26px, ${word.fontSize})`, fontWeight: 700 }}>
    {word.text}
    <svg viewBox="20 0 68 15" preserveAspectRatio="none" className="h-3.5 w-full" fill="none" stroke="currentColor" strokeWidth={3} strokeLinecap="round">
      <path d={LEGS} />
    </svg>
  </span>
);

const FLYING_WIDTH = 120;

const Hunt: React.FC<{ scene: Extract<Scene, { act: 'hunt' }>; flyingOwl: React.ReactNode }> = ({ scene, flyingOwl }) => {
  const { prey, start, owl } = scene;
  const course = {
    '--start-x': `${start.x}px`,
    '--start-y': `${start.y}px`,
    '--owl-x': `${owl.x}px`,
    '--owl-y': `${owl.y}px`,
    '--owl-scale': owl.width / FLYING_WIDTH,
  } as React.CSSProperties;
  return (
    <div style={course}>
      <div className="secret-owl-prey absolute left-0 top-0" data-prey={prey.kind}>
        <div className="secret-owl-scurry">{prey.kind === 'word' ? <RunningWord word={prey.word} /> : <Mouse />}</div>
      </div>
      <div className="secret-owl-flight absolute left-0 top-0" style={{ width: FLYING_WIDTH }}>
        <Wing fill={scene.wing} className="right-[78%]" />
        <Wing fill={scene.wing} className="left-[78%] -scale-x-100" />
        <div className="relative">{flyingOwl}</div>
      </div>
    </div>
  );
};

interface SecretOwlSceneProps {
  scene: Scene;
  /** The owl as it flies. */
  flyingOwl: React.ReactNode;
}

/** What the secret owl is up to, drawn over the page. It takes no clicks and is hidden from screen readers. */
export const SecretOwlScene: React.FC<SecretOwlSceneProps> = ({ scene, flyingOwl }) => (
  <div aria-hidden="true" data-testid="secret-owl" className="pointer-events-none fixed inset-0 z-40 overflow-hidden">
    {scene.act === 'hunt' && <Hunt scene={scene} flyingOwl={flyingOwl} />}
    {scene.act === 'fluff' && <FluffBall beak={scene.beak} />}
    {(scene.act === 'hoot' || scene.act === 'goodbye') && <Bubble beak={scene.beak} text={LINES[scene.act]} />}
  </div>
);
