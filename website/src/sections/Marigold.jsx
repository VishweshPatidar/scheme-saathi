import { motion, useInView, useReducedMotion, useSpring } from 'motion/react';
import { useEffect, useRef } from 'react';

// A marigold for the end of the page, like the 3D one at the top, but drawn flat in three layers. Petals follow the same golden-angle spiral.
const PETAL = 'M0 0C-9-5-13-16-9-24-6-27-4-24 0-28 4-24 6-27 9-24 13-16 9-5 0 0Z';
const COUNT = 210;
// Dark where a petal starts, light at its tip. The middle of the flower is deeper orange than the outside.
const SHADES = [['#c2500a', '#f08a16'], ['#cf5f0c', '#f7a42c'], ['#d9700f', '#fcc158']];

// From the outside in, so the inner petals lie on top.
const petals = Array.from({ length: COUNT }, (_, n) => {
  const i = COUNT - n;
  const out = i / COUNT;
  const base = 12 - 84 * Math.sqrt(out);
  return {
    i,
    transform: `rotate(${(i * 137.508).toFixed(1)}) translate(0 ${base.toFixed(1)}) scale(${(0.55 + 0.45 * out).toFixed(2)})`,
    shade: Math.min(SHADES.length - 1, Math.floor(out * 3.4)),
  };
});

const MAX_TURN = 24; // degrees
const SPRING = { stiffness: 60, damping: 16 };

/** Turns towards the mouse. The inner layers are closer to the visitor, so they move more, which gives depth. */
export default function Marigold() {
  const box = useRef(null);
  const still = useReducedMotion();
  const seen = useInView(box);
  const rotateX = useSpring(0, SPRING);
  const rotateY = useSpring(0, SPRING);

  useEffect(() => {
    if (still || !seen) return undefined;
    function turn(event) {
      if (event.pointerType === 'touch') return; // on phones this would fire while scrolling
      const { left, top, width, height } = box.current.getBoundingClientRect();
      const x = (event.clientX - left - width / 2) / width;
      const y = (event.clientY - top - height / 2) / height;
      // tanh: quick near the flower, gentler far away, and never more than the maximum.
      rotateY.set(Math.tanh(x * 1.4) * MAX_TURN);
      rotateX.set(-Math.tanh(y * 1.4) * MAX_TURN);
    }
    function rest() {
      rotateX.set(0);
      rotateY.set(0);
    }
    const page = document.documentElement;
    addEventListener('pointermove', turn, { passive: true });
    page.addEventListener('pointerleave', rest);
    return () => {
      removeEventListener('pointermove', turn);
      page.removeEventListener('pointerleave', rest);
      rest();
    };
  }, [still, seen, rotateX, rotateY]);

  return (
    <div className="marigold" ref={box} aria-hidden="true">
      <motion.div className="marigold-bloom" style={{ rotateX, rotateY }}>
        {SHADES.map((_, i) => SHADES.length - 1 - i).map((layer) => <Layer key={layer} layer={layer} />)}
      </motion.div>
    </div>
  );
}

/** Each layer is its own picture, so the graphics card can move it without drawing the petals again. */
function Layer({ layer }) {
  const [dark, light] = SHADES[layer];
  return (
    <svg viewBox="-100 -100 200 200" style={{ '--up': SHADES.length - 1 - layer }}>
      <linearGradient id={`marigold-${layer}`} x1="0" y1="1" x2="0" y2="0">
        <stop offset="0.3" stopColor={dark} />
        <stop offset="1" stopColor={light} />
      </linearGradient>
      {/* Fills the hole under the next layer, so no white shows between the layers when the flower turns. */}
      <circle r={layer * 22 + 16} fill={dark} />
      {petals.filter(({ shade }) => shade === layer).map(({ i, transform }) => (
        <path key={i} d={PETAL} transform={transform} fill={`url(#marigold-${layer})`} />
      ))}
    </svg>
  );
}
