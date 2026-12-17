import { motion, useReducedMotion, useScroll, useTransform } from 'motion/react';
import { useRef } from 'react';

// 3D effects that follow the scroll in both directions, so everything in a section rises together.
// Visitors who turned animations off in their system see everything in place, without movement.

/** Leans back like something lying on a table, and stands upright as it is scrolled into view. */
export function StandUp({ as = 'div', end = 0.3, lean = 38, className = '', children }) {
  const Moving = motion[as];
  const box = useRef(null);
  const still = useReducedMotion();
  const { scrollYProgress } = useScroll({ target: box, offset: ['start 1', `start ${end}`] });
  const rotateX = useTransform(scrollYProgress, [0, 1], [lean, 0]);
  const scale = useTransform(scrollYProgress, [0, 1], [0.86, 1]);
  return (
    <div ref={box} className={`stand-up ${className}`}>
      <Moving style={still ? undefined : { rotateX, scale, transformOrigin: '50% 100%' }} transformTemplate={withDepth}>
        {children}
      </Moving>
    </div>
  );
}

/** Heading whose words stand up one after another, like cards hinged at the bottom. `children` must be plain text. */
export function RisingHeading({ children }) {
  const box = useRef(null);
  const { scrollYProgress } = useScroll({ target: box, offset: ['start 1', 'start 0.5'] });
  const words = children.split(' ');
  return (
    <h2 ref={box}>
      {words.flatMap((word, i) => [
        i > 0 && ' ',
        <RisingWord key={i} progress={scrollYProgress} from={(i / words.length) * 0.5}>{word}</RisingWord>,
      ])}
    </h2>
  );
}

function RisingWord({ progress, from, children }) {
  const still = useReducedMotion();
  const rotateX = useTransform(progress, [from, from + 0.5], [-88, 0]);
  const opacity = useTransform(progress, [from, from + 0.3], [0, 1]);
  return (
    <motion.span className="rise-word" style={still ? undefined : { rotateX, opacity }} transformTemplate={withDepth}>
      {children}
    </motion.span>
  );
}

/** Adds perspective, so the rotation looks 3D. At rest there is no transform at all, which keeps text sharp. */
function withDepth({ rotateX }, generated) {
  return parseFloat(rotateX) ? `perspective(900px) ${generated}` : 'none';
}
