import { motion, useReducedMotion, useScroll, useSpring, useTransform } from 'motion/react';
import { useRef } from 'react';

// Petals that come loose from the 3D marigold and drift down to the floor of the demo section.
// left: start, in % of the page width. drift: sideways way, in % of the width. land: final height, in % of both
// sections together. turn: final rotation in degrees. late: how long it holds on to the flower (0..1).
const PETALS = [
  { left: 68, drift: -61, land: 95.2, turn: 200, size: 34, late: 0.05 },
  { left: 74, drift: -50, land: 96.2, turn: -150, size: 28, late: 0.16 },
  { left: 80, drift: -42, land: 94.6, turn: 260, size: 38, late: 0 },
  { left: 71, drift: -27, land: 96.4, turn: -230, size: 30, late: 0.22 },
  { left: 84, drift: -19, land: 96.0, turn: 310, size: 36, late: 0.1 },
  { left: 77, drift: 2, land: 96.6, turn: -190, size: 28, late: 0.26 },
  { left: 88, drift: 6, land: 95.4, turn: 170, size: 34, late: 0.13 },
];

export default function Petals() {
  const box = useRef(null);
  const still = useReducedMotion();
  const { scrollYProgress } = useScroll({ target: box, offset: ['start start', 'end end'] });
  const progress = useSpring(scrollYProgress, { stiffness: 55, damping: 18 }); // a little behind the scroll, like falling
  return (
    <div className="petals" ref={box} aria-hidden="true">
      {!still && PETALS.map((petal, i) => <Petal key={i} progress={progress} {...petal} />)}
    </div>
  );
}

function Petal({ progress, left, drift, land, turn, size, late }) {
  const steps = [late, late + 0.25, late + 0.5, 0.97];
  // The outer box is as tall as both sections, so "y: 50%" means half of that height, on every screen size.
  const y = useTransform(progress, steps, ['24%', `${24 + (land - 24) * 0.3}%`, `${24 + (land - 24) * 0.66}%`, `${land}%`]);
  const x = useTransform(progress, steps, ['0vw', `${drift * 0.15}vw`, `${drift * 0.75}vw`, `${drift}vw`]);
  const opacity = useTransform(progress, [late, late + 0.06], [0, 1]);
  const rotateZ = useTransform(progress, steps, [0, turn * 0.5, turn * 0.6, turn]);
  const rotateX = useTransform(progress, steps, [0, 70, -50, 25]);
  const rotateY = useTransform(progress, steps, [0, -60, 55, 10]);
  return (
    <motion.div className="petal" style={{ left: `${left}%`, x, y, opacity }}>
      <motion.svg width={size} height={size} viewBox="0 0 40 40" style={{ rotateX, rotateY, rotateZ, transformPerspective: 300 }}>
        <path d="M20 39C13 31 3 22 4 12 5 7 9 8 11 4c3-3 6 1 9-1 3 2 6-2 9 1 2 4 6 3 7 8 1 10-9 19-16 27Z" fill="url(#petal)" />
      </motion.svg>
    </motion.div>
  );
}

/** One shared colour blend for all petals. */
export function PetalColours() {
  return (
    <svg width="0" height="0" style={{ position: 'absolute' }} aria-hidden="true">
      <linearGradient id="petal" x1="0" y1="1" x2="0" y2="0">
        <stop offset="0" stopColor="#d9480f" />
        <stop offset="0.6" stopColor="#f5901a" />
        <stop offset="1" stopColor="#fcc04a" />
      </linearGradient>
    </svg>
  );
}
