import React from 'react';

/** How the owl looks. Each mood stands for a state Janus is really in (`useOwlStatus`), except `wild` (`SecretOwl`). */
export type OwlMood = 'awake' | 'alert' | 'thinking' | 'ruffled' | 'happy' | 'asleep' | 'sick' | 'wild';

interface OwlProps {
  mood: OwlMood;
  /** What the left eye shows while the owl is awake. */
  time?: Date;
  /** What the right eye shows while the owl is awake. */
  count?: number;
  /** Accessible description; omit when adjacent text already says the same. */
  label?: string;
  /** Leaves out the belly, for an owl that only peeks over an edge. */
  peeking?: boolean;
  className?: string;
}

const LEFT = 120;
const RIGHT = 270;
const EYE_Y = 190;
const EYE_R = 84;
const BELLY_FEATHERS = [330, 362, 394].flatMap((y, row) =>
  [0, 1, 2, 3, 4].map((column) => ({ x: 83 + (row % 2) * 16 + column * 42, y }))
);
const RUFFLED_FEATHERS = [
  'M30 100-4 112 28 140Z', 'M44 168-8 198 44 218Z', 'M360 100 394 112 362 140Z', 'M346 168 398 198 346 218Z',
  'M150 82 160 48 182 78Z', 'M190 78 206 36 222 78Z', 'M228 78 250 52 250 84Z',
];

const onClock = (cx: number, radius: number, degrees: number) => {
  const angle = (degrees * Math.PI) / 180;
  return { x: cx + radius * Math.sin(angle), y: EYE_Y - radius * Math.cos(angle) };
};

const Iris: React.FC<{ cx: number; fill: string; pupil: number }> = ({ cx, fill, pupil }) => (
  <>
    <circle cx={cx} cy={EYE_Y} r={EYE_R} className="fill-v4-sheet" />
    <circle cx={cx} cy={EYE_Y} r={EYE_R * 0.78} className={fill} />
    {pupil > 0 && <circle cx={cx} cy={EYE_Y} r={EYE_R * pupil} className="fill-v4-ink" />}
  </>
);

const ClockEye: React.FC<{ time: Date }> = ({ time }) => {
  const minutes = time.getMinutes();
  const hands = [
    { length: 24, degrees: (time.getHours() % 12) * 30 + minutes / 2 },
    { length: 38, degrees: minutes * 6 },
  ];
  return (
    <>
      <Iris cx={LEFT} fill="fill-v4-orange" pupil={0.56} />
      <g className="stroke-v4-ink" strokeWidth={4} strokeLinecap="round">
        {Array.from({ length: 12 }, (_, hour) => {
          const [from, to] = [onClock(LEFT, 65, hour * 30), onClock(LEFT, 57, hour * 30)];
          return <line key={hour} x1={from.x} y1={from.y} x2={to.x} y2={to.y} />;
        })}
      </g>
      <g className="stroke-v4-sheet" strokeWidth={6} strokeLinecap="round">
        {hands.map(({ length, degrees }) => {
          const tip = onClock(LEFT, length, degrees);
          return <line key={length} x1={LEFT} y1={EYE_Y} x2={tip.x} y2={tip.y} />;
        })}
      </g>
    </>
  );
};

const CountEye: React.FC<{ count: number }> = ({ count }) => (
  <>
    <Iris cx={RIGHT} fill="fill-v4-yellow" pupil={0.56} />
    <text x={RIGHT} y={EYE_Y + 20} textAnchor="middle" fontSize={count > 9 ? 44 : 58} fontWeight={600} className="fill-v4-sheet font-owl">
      {count > 9 ? '9+' : count}
    </text>
  </>
);

/** A plain eye: `pupil` is its size relative to the eye. */
const WideEye: React.FC<{ cx: number; fill: string; pupil?: number }> = ({ cx, fill, pupil = 0.3 }) => (
  <>
    <Iris cx={cx} fill={fill} pupil={pupil} />
    <circle cx={cx + 9} cy={EYE_Y - 11} r={6} className="fill-v4-sheet" />
  </>
);

const LookingEye: React.FC<{ cx: number; fill: string }> = ({ cx, fill }) => (
  <>
    <Iris cx={cx} fill={fill} pupil={0} />
    <g className="uiv4-look">
      <circle cx={cx} cy={EYE_Y} r={EYE_R * 0.46} className="fill-v4-ink" />
      <circle cx={cx + 16} cy={EYE_Y - 18} r={10} className="fill-v4-sheet" />
    </g>
  </>
);

/** A closed eye; `smile` turns its line upwards. */
const ClosedEye: React.FC<{ cx: number; smile?: boolean }> = ({ cx, smile = false }) => {
  const y = EYE_Y + (smile ? 22 : -4);
  return (
    <>
      <circle cx={cx} cy={EYE_Y} r={EYE_R} className="fill-v4-feather" />
      <path
        d={`M${cx - 46} ${y}Q${cx} ${y + (smile ? -73 : 60)} ${cx + 46} ${y}`}
        fill="none"
        strokeWidth={13}
        strokeLinecap="round"
        className="stroke-v4-sheet"
      />
    </>
  );
};

/** The right eye with a heavy lid over its upper half. */
const HeavyEye: React.FC = () => (
  <>
    <WideEye cx={RIGHT} fill="fill-v4-yellow" pupil={0.46} />
    <path
      transform={`rotate(8 ${RIGHT} ${EYE_Y})`}
      d={`M${RIGHT - EYE_R - 1} ${EYE_Y}A${EYE_R + 1} ${EYE_R + 1} 0 0 1 ${RIGHT + EYE_R + 1} ${EYE_Y}Z`}
      strokeWidth={5}
      strokeLinejoin="round"
      className="fill-v4-feather stroke-v4-ink"
    />
  </>
);

const Eyes: React.FC<{ mood: OwlMood; time: Date; count: number }> = ({ mood, time, count }) => {
  switch (mood) {
    case 'alert':
      return (<><WideEye cx={LEFT} fill="fill-v4-orange" /><WideEye cx={RIGHT} fill="fill-v4-yellow" /></>);
    case 'thinking':
      return (<><LookingEye cx={LEFT} fill="fill-v4-orange" /><LookingEye cx={RIGHT} fill="fill-v4-yellow" /></>);
    case 'ruffled':
      return (<><WideEye cx={LEFT} fill="fill-v4-orange" /><HeavyEye /></>);
    case 'happy':
      return (<><ClosedEye cx={LEFT} smile /><ClosedEye cx={RIGHT} smile /></>);
    case 'asleep':
      return (<><ClosedEye cx={LEFT} /><ClosedEye cx={RIGHT} /></>);
    case 'sick':
      return (<><ClosedEye cx={LEFT} /><HeavyEye /></>);
    case 'wild':
      return (
        <>
          <g className="owl-wild-eye"><WideEye cx={LEFT} fill="fill-v4-orange" pupil={0.16} /></g>
          <g className="owl-wild-eye"><WideEye cx={RIGHT} fill="fill-v4-yellow" pupil={0.5} /></g>
        </>
      );
    default:
      return (<><ClockEye time={time} /><CountEye count={count} /></>);
  }
};

const BLINKING: ReadonlySet<OwlMood> = new Set<OwlMood>(['awake', 'alert', 'thinking']);

/** The UIv4 owl. Awake, its left eye is a clock and its right eye counts what waits for the user. */
export const Owl: React.FC<OwlProps> = ({ mood, time = new Date(), count = 0, label, peeking = false, className }) => (
  <svg
    viewBox="-12 30 414 430"
    className={className}
    data-owl-mood={mood}
    {...(label ? { role: 'img', 'aria-label': label } : { 'aria-hidden': true })}
  >
    <path className="fill-v4-plum" d="M28 60Q60 88 105 84Q195 62 285 84Q330 88 362 60Q378 130 356 190Q392 300 366 460L24 460Q-2 300 34 190Q12 130 28 60Z" />
    <path data-owl-wing="" className="fill-v4-wing" d="M34 190Q-2 300 24 460L90 460Q50 330 80 270Z" />
    <path className="fill-v4-wing" d="M356 190Q392 300 366 460L300 460Q340 330 310 270Z" />
    {mood === 'ruffled' && RUFFLED_FEATHERS.map((d) => <path key={d} d={d} className="fill-v4-plum" />)}
    {!peeking &&
      BELLY_FEATHERS.map(({ x, y }) => (
        <path key={`${x}-${y}`} d={`M${x} ${y}q16 22 32 0`} fill="none" strokeWidth={6} strokeLinecap="round" className="stroke-v4-feather" />
      ))}
    <g className={BLINKING.has(mood) ? 'uiv4-blink' : undefined}>
      <Eyes mood={mood} time={time} count={count} />
    </g>
    <path data-owl-beak="" className="fill-v4-orange" d="M195 214 172 246Q195 300 218 246Z" />
    <path className="fill-v4-beak" d="M195 214 218 246Q207 274 195 284Z" />
  </svg>
);
