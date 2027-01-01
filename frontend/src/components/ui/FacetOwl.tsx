import React from 'react';

import type { OwlMood } from './Owl';

/** The shells whose mark is the faceted owl; UIv4 has its own character (`Owl`). */
export type FacetShell = 'v1' | 'v2' | 'v3' | 'v5';

interface Palette {
  leftBrow: string;
  rightBrow: string;
  face: string;
  wing: string;
  body: string;
  /** Outline of the wings; only the hard-edged shells draw one. */
  edge: string;
  ring: string;
  countEye: string;
  countText: string;
  beak: string;
  beakShade: string;
  font: string;
}

/** The colours of `public/assets/janus-v1.svg` to `janus-v3.svg`, plus what the eyes need. */
const PALETTES: Record<FacetShell, Palette> = {
  v1: {
    leftBrow: '#dbe9ff', rightBrow: '#4d93ff', face: '#0b1e4a', wing: '#1f55b8', body: '#123577', edge: 'none',
    ring: '#8ec1ff', countEye: '#ffc65c', countText: '#0b1e4a', beak: '#ffb347', beakShade: '#ec8a1c', font: 'Inter, system-ui, sans-serif',
  },
  v2: {
    leftBrow: '#dde8e2', rightBrow: '#c6f24a', face: '#04070a', wing: '#1a2a18', body: '#101b1f', edge: '#c6f24a',
    ring: '#c6f24a', countEye: '#3ee0d4', countText: '#04070a', beak: '#c6f24a', beakShade: '#8fb42c', font: 'ui-monospace, monospace',
  },
  v3: {
    leftBrow: '#e6d7ce', rightBrow: '#c1451f', face: '#0d0605', wing: '#5a2618', body: '#3a1810', edge: '#8c3a24',
    ring: '#e35c33', countEye: '#d9873f', countText: '#1a0b07', beak: '#c1451f', beakShade: '#e35c33', font: 'ui-monospace, monospace',
  },
  v5: {
    leftBrow: '#d7e2dc', rightBrow: '#4ade80', face: '#0d1210', wing: '#1b2621', body: '#131a17', edge: 'none',
    ring: '#4ade80', countEye: '#fbbf24', countText: '#0d1210', beak: '#4ade80', beakShade: '#2f9e5b', font: 'ui-monospace, monospace',
  },
};

const LEFT = 82;
const RIGHT = 158;
const EYE_Y = 82;
const EYE_R = 31;
const RIVETS = [[40, 20], [200, 20], [50, 104], [190, 104], [30, 140], [210, 140]];

const onClock = (degrees: number, radius: number) => {
  const angle = (degrees * Math.PI) / 180;
  return { x: LEFT + radius * Math.sin(angle), y: EYE_Y - radius * Math.cos(angle) };
};

const ClockEye: React.FC<{ time: Date; colours: Palette }> = ({ time, colours }) => {
  const minutes = time.getMinutes();
  const hour = onClock((time.getHours() % 12) * 30 + minutes / 2, 12);
  const minute = onClock(minutes * 6, 19);
  return (
    <>
      <circle cx={LEFT} cy={EYE_Y} r={EYE_R} fill={colours.face} stroke={colours.ring} strokeWidth={6} />
      <g stroke={colours.ring} strokeWidth={2}>
        {Array.from({ length: 12 }, (_, index) => {
          const [from, to] = [onClock(index * 30, 25), onClock(index * 30, index % 3 === 0 ? 20 : 22.5)];
          return <line key={index} x1={from.x} y1={from.y} x2={to.x} y2={to.y} />;
        })}
      </g>
      <g stroke={colours.leftBrow} strokeLinecap="round" data-owl-hands="">
        <line x1={LEFT} y1={EYE_Y} x2={hour.x} y2={hour.y} strokeWidth={4.5} />
        <line x1={LEFT} y1={EYE_Y} x2={minute.x} y2={minute.y} strokeWidth={3} />
      </g>
    </>
  );
};

const CountEye: React.FC<{ count: number; colours: Palette }> = ({ count, colours }) => (
  <>
    <circle cx={RIGHT} cy={EYE_Y} r={EYE_R} fill={colours.countEye} stroke={colours.ring} strokeWidth={6} />
    <text
      x={RIGHT} y={EYE_Y + (count > 9 ? 10 : 13)} textAnchor="middle" fontSize={count > 9 ? 28 : 37} fontWeight={700}
      fill={colours.countText} fontFamily={colours.font}
    >
      {count > 9 ? '9+' : count}
    </text>
  </>
);

/** An open eye without a reading: `pupil` is its radius, `looks` lets it wander. */
const OpenEye: React.FC<{ cx: number; fill: string; colours: Palette; pupil?: number; looks?: boolean }> = ({
  cx, fill, colours, pupil = 10, looks = false,
}) => (
  <>
    <circle cx={cx} cy={EYE_Y} r={EYE_R} fill={fill} stroke={colours.ring} strokeWidth={6} />
    <circle cx={cx} cy={EYE_Y} r={pupil} fill={colours.countText} className={looks ? 'facet-owl-look' : undefined} />
  </>
);

/** A closed eye; `smile` turns its line upwards. */
const ClosedEye: React.FC<{ cx: number; colours: Palette; smile?: boolean }> = ({ cx, colours, smile = false }) => (
  <>
    <circle cx={cx} cy={EYE_Y} r={EYE_R} fill={colours.wing} />
    <path
      d={smile ? `M${cx - 17} ${EYE_Y + 7}Q${cx} ${EYE_Y - 19} ${cx + 17} ${EYE_Y + 7}` : `M${cx - 17} ${EYE_Y - 2}Q${cx} ${EYE_Y + 21} ${cx + 17} ${EYE_Y - 2}`}
      fill="none" stroke={colours.leftBrow} strokeWidth={5} strokeLinecap="round"
    />
  </>
);

/** The right eye with a heavy lid over its upper half. */
const HeavyEye: React.FC<{ colours: Palette }> = ({ colours }) => (
  <>
    <OpenEye cx={RIGHT} fill={colours.countEye} colours={colours} pupil={13} />
    <path d={`M${RIGHT - EYE_R - 3} ${EYE_Y}A${EYE_R + 3} ${EYE_R + 3} 0 0 1 ${RIGHT + EYE_R + 3} ${EYE_Y}Z`} fill={colours.wing} />
  </>
);

const Eyes: React.FC<{ mood: OwlMood; time: Date; count: number; colours: Palette }> = ({ mood, time, count, colours }) => {
  const both = (eye: (cx: number) => React.ReactNode) => (<>{eye(LEFT)}{eye(RIGHT)}</>);
  const fill = (cx: number) => (cx === LEFT ? colours.leftBrow : colours.countEye);
  switch (mood) {
    case 'alert':
      return both((cx) => <OpenEye cx={cx} fill={fill(cx)} colours={colours} />);
    case 'thinking':
      return both((cx) => <OpenEye cx={cx} fill={fill(cx)} colours={colours} pupil={13} looks />);
    case 'happy':
      return both((cx) => <ClosedEye cx={cx} colours={colours} smile />);
    case 'asleep':
      return both((cx) => <ClosedEye cx={cx} colours={colours} />);
    case 'ruffled':
      return (<><OpenEye cx={LEFT} fill={colours.leftBrow} colours={colours} /><HeavyEye colours={colours} /></>);
    case 'sick':
      return (<><ClosedEye cx={LEFT} colours={colours} /><HeavyEye colours={colours} /></>);
    case 'wild':
      return both((cx) => (
        <g className="owl-wild-eye">
          <OpenEye cx={cx} fill={fill(cx)} colours={colours} pupil={cx === LEFT ? 6 : 17} />
        </g>
      ));
    default:
      return (<><ClockEye time={time} colours={colours} /><CountEye count={count} colours={colours} /></>);
  }
};

interface FacetOwlProps {
  shell: FacetShell;
  mood: OwlMood;
  /** What the left eye shows while the owl is awake. */
  time?: Date;
  /** What the right eye shows while the owl is awake. */
  count?: number;
  /** Accessible description; omit when adjacent text already says the same. */
  label?: string;
  className?: string;
}

/** The owl of UIv1 to UIv3: their faceted mark, looking over an edge, with the moods and eyes of the UIv4 owl. */
export const FacetOwl: React.FC<FacetOwlProps> = ({ shell, mood, time = new Date(), count = 0, label, className }) => {
  const colours = PALETTES[shell];
  const isRound = shell === 'v1';
  // UIv1's facets are rounded with a stroke in their own colour.
  const rounded = (colour: string, width: number) => (isRound ? { stroke: colour, strokeWidth: width } : {});
  return (
    <svg
      viewBox="0 0 240 150"
      className={className}
      strokeLinejoin={isRound ? 'round' : 'miter'}
      data-owl-mood={mood}
      {...(label ? { role: 'img', 'aria-label': label } : { 'aria-hidden': true })}
    >
      <g fill={colours.body} stroke={isRound ? colours.body : colours.edge} strokeWidth={isRound ? 6 : 1.5}>
        <path d="M32 74 18 150H120V96Z" />
        <path d="M208 74 222 150H120V96Z" />
      </g>
      <g fill={colours.wing} {...rounded(colours.wing, 6)}>
        <path data-owl-wing="" d="M34 88 24 150H58Z" />
        <path d="M206 88 216 150H182Z" />
      </g>
      <path d="M36 60 82 40 120 62 158 40 204 60 196 112 146 128 120 146 94 128 44 112Z" fill={colours.face} {...rounded(colours.face, 8)} />
      <path d="M22 6 114 52V78L96 58 60 44 40 62Z" fill={colours.leftBrow} {...rounded(colours.leftBrow, 5)} />
      <path d="M218 6 126 52V78L144 58 180 44 200 62Z" fill={colours.rightBrow} {...rounded(colours.rightBrow, 5)} />
      <Eyes mood={mood} time={time} count={count} colours={colours} />
      <path data-owl-beak="" d="M120 92 133 108 120 138 107 108Z" fill={colours.beak} />
      <path d="M120 92 133 108 120 138Z" fill={colours.beakShade} />
      {shell === 'v3' && RIVETS.map(([x, y]) => <circle key={`${x}-${y}`} cx={x} cy={y} r={3} fill={colours.face} stroke={colours.countEye} strokeWidth={1} />)}
    </svg>
  );
};
