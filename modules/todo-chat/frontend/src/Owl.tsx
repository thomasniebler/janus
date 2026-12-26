import { useEffect, useState } from 'react';

export type Eye =
  | { kind: 'number'; value: number }
  | { kind: 'look'; x: number; y: number }
  /** Looks where the pointer is. */
  | { kind: 'follow' }
  | { kind: 'wide' }
  | { kind: 'happy' }
  | { kind: 'sleep' };

type OwlProps = { left: Eye; right: Eye; ruffled?: boolean };

const RADIUS = 84;
const CENTER_Y = 190;
const REACH = 22;

const FEATHERS = ['M30 100-4 112 28 140Z', 'M44 168-8 198 44 218Z', 'M360 100 394 112 362 140Z', 'M346 168 398 198 346 218Z', 'M150 82 160 48 182 78Z', 'M190 78 206 36 222 78Z', 'M228 78 250 52 250 84Z'];

export function Owl({ left, right, ruffled = false }: OwlProps) {
  const pointer = usePointer(left.kind === 'follow' || right.kind === 'follow');
  return (
    <svg className="owl" viewBox="-12 30 414 430" aria-hidden="true">
      <path className="owl-body" d="M28 60Q60 88 105 84Q195 62 285 84Q330 88 362 60Q378 130 356 190Q392 300 366 460L24 460Q-2 300 34 190Q12 130 28 60Z" />
      <path className="owl-wing" d="M34 190Q-2 300 24 460L90 460Q50 330 80 270Z" />
      <path className="owl-wing" d="M356 190Q392 300 366 460L300 460Q340 330 310 270Z" />
      {ruffled && FEATHERS.map((path) => <path key={path} className="owl-body" d={path} />)}
      <EyeShape eye={left} x={120} side="left" pointer={pointer} />
      <EyeShape eye={right} x={270} side="right" pointer={pointer} />
      <path className="owl-beak" d="M195 214 172 246Q195 300 218 246Z" />
      <path className="owl-beak-shade" d="M195 214 218 246Q207 274 195 284Z" />
    </svg>
  );
}

type Point = { x: number; y: number };

function EyeShape({ eye, x, side, pointer }: { eye: Eye; x: number; side: 'left' | 'right'; pointer: Point }) {
  const iris = `owl-iris-${side}`;
  if (eye.kind === 'happy' || eye.kind === 'sleep') {
    const bend = eye.kind === 'happy' ? -73 : 60;
    const y = CENTER_Y + (eye.kind === 'happy' ? 22 : -4);
    return (
      <>
        <circle className="owl-lid" cx={x} cy={CENTER_Y} r={RADIUS} />
        <path className="owl-lash" d={`M${x - 46} ${y}Q${x} ${y + bend} ${x + 46} ${y}`} />
      </>
    );
  }
  const { x: dx, y: dy } = eye.kind === 'look' ? eye : eye.kind === 'follow' ? pointer : { x: 0, y: 0 };
  const pupil = { number: 0.56, look: 0.46, follow: 0.46, wide: 0.3 }[eye.kind];
  const glint = eye.kind === 'wide' ? { x: 8, y: -12, r: 6 } : { x: dx + 18, y: dy - 20, r: 11 };
  return (
    <>
      <circle className="owl-white" cx={x} cy={CENTER_Y} r={RADIUS} />
      <circle className={iris} cx={x + dx / 2} cy={CENTER_Y + dy / 2} r={RADIUS * 0.78} />
      <circle className="owl-pupil" cx={x + dx} cy={CENTER_Y + dy} r={RADIUS * pupil} />
      {eye.kind === 'number'
        ? <text className="owl-number" x={x} y={CENTER_Y + (eye.value > 99 ? 14 : 20)} fontSize={eye.value > 99 ? 40 : 58}>{eye.value}</text>
        : <circle className="owl-white" cx={x + glint.x} cy={CENTER_Y + glint.y} r={glint.r} />}
    </>
  );
}

/** Where the pupils go, from the pointer's place in the window. */
function usePointer(active: boolean): Point {
  const [point, setPoint] = useState<Point>({ x: -8, y: 14 });
  useEffect(() => {
    if (!active || window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) return;
    const follow = (event: PointerEvent) => {
      const next = {
        x: Math.round((event.clientX / window.innerWidth - 0.75) * 1.4 * REACH),
        y: Math.round(Math.min(1, event.clientY / window.innerHeight * 2) * REACH),
      };
      setPoint((current) => (current.x === next.x && current.y === next.y ? current : next));
    };
    window.addEventListener('pointermove', follow);
    return () => window.removeEventListener('pointermove', follow);
  }, [active]);
  return point;
}
