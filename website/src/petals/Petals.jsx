import { useReducedMotion } from 'motion/react';
import { useEffect, useRef } from 'react';
import { movePetal, newPetal } from './petalMotion.js';

const SHAPE = 'M0 19C-7 11-17 2-16-8c1-5 5-4 7-8 3-3 6 1 9-1 3 2 6-2 9 1 2 4 6 3 7 8C17 2 7 11 0 19Z';
const FADE = 120; // petals fade over these last pixels at the top and bottom of the section, so none is cut in half
const FRAME_MS = 1000 / 60 - 2;

/** Marigold petals drifting behind the content of the section this is placed in. The mouse pushes them like wind. */
export default function Petals() {
  const canvas = useRef(null);
  const still = useReducedMotion();
  useEffect(() => (still ? undefined : startPetals(canvas.current)), [still]);
  return <div className="petals" aria-hidden="true"><canvas ref={canvas} /></div>;
}

function startPetals(canvas) {
  const area = canvas.parentElement;
  const ctx = canvas.getContext('2d');
  const shape = new Path2D(SHAPE);
  const colour = ctx.createLinearGradient(0, 19, 0, -17);
  colour.addColorStop(0, '#d9480f');
  colour.addColorStop(0.6, '#f5901a');
  colour.addColorStop(1, '#fcc04a');

  let width = 0;
  let height = 0;
  let petals = [];
  function resize() {
    const ratio = Math.min(devicePixelRatio, 1.5);
    width = canvas.clientWidth;
    height = canvas.clientHeight;
    canvas.width = width * ratio;
    canvas.height = height * ratio;
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    const count = width < 800 ? 9 : 18;
    // Spread evenly from the top to the bottom, so some are in view wherever the visitor is.
    if (petals.length !== count) {
      petals = Array.from({ length: count }, (_, i) =>
        newPetal(Math.random() * width, ((i + Math.random()) / count) * height));
    }
  }

  const mouse = { x: 0, y: 0, vx: 0, vy: 0, at: 0, here: false };
  function onMouse(event) {
    const box = canvas.getBoundingClientRect();
    const x = event.clientX - box.left;
    const y = event.clientY - box.top;
    const seconds = (event.timeStamp - mouse.at) / 1000;
    const known = mouse.here && seconds > 0 && seconds < 0.1;
    mouse.vx = known ? (x - mouse.x) / seconds : 0;
    mouse.vy = known ? (y - mouse.y) / seconds : 0;
    Object.assign(mouse, { x, y, at: event.timeStamp, here: true });
  }
  const onMouseGone = () => { mouse.here = false; };

  let frame = 0;
  let last = 0;
  let time = 0;
  let offset = 0;
  function tick(now) {
    frame = requestAnimationFrame(tick);
    if (now - last < FRAME_MS) return;
    const dt = Math.min((now - last) / 1000, 0.05);
    last = now;
    time += dt;
    // The canvas fills the screen and stays there while the section scrolls past behind it (CSS "sticky").
    // `ceiling` and `floor` are the top and bottom of the section, measured from the top of the canvas.
    const section = area.getBoundingClientRect();
    const top = canvas.getBoundingClientRect().top;
    const ceiling = section.top - top;
    const floor = section.bottom - top;
    const scrolled = offset - ceiling;
    offset = ceiling;
    mouse.vx *= 0.85; // the gust dies down when the mouse stops
    mouse.vy *= 0.85;

    ctx.clearRect(0, 0, width, height);
    for (const petal of petals) {
      movePetal(petal, { dt, time, width, height, scrolled, mouse: mouse.here ? mouse : null });
      draw(petal, Math.min(1, time / 0.6, (petal.y - ceiling) / FADE, (floor - petal.y) / FADE));
    }
  }

  function draw(petal, opacity) {
    if (opacity <= 0) return;
    ctx.save();
    ctx.globalAlpha = opacity;
    ctx.translate(petal.x, petal.y);
    ctx.rotate(petal.angle);
    // Squeezing the shape looks like the petal turning over in 3D.
    ctx.scale((petal.size / 36) * (0.35 + 0.65 * Math.abs(Math.cos(petal.tumble))), petal.size / 36);
    ctx.fillStyle = colour;
    ctx.fill(shape);
    ctx.restore();
  }

  // Runs only while the section is on screen.
  const visibility = new IntersectionObserver(([entry]) => {
    cancelAnimationFrame(frame);
    if (entry.intersectionRatio > 0) {
      last = performance.now();
      frame = requestAnimationFrame(tick);
    }
  }, { threshold: [0, 0.01] });
  const size = new ResizeObserver(resize);
  resize();
  size.observe(canvas);
  visibility.observe(canvas);
  addEventListener('pointermove', onMouse, { passive: true });
  document.documentElement.addEventListener('pointerleave', onMouseGone);

  return () => {
    cancelAnimationFrame(frame);
    visibility.disconnect();
    size.disconnect();
    removeEventListener('pointermove', onMouse);
    document.documentElement.removeEventListener('pointerleave', onMouseGone);
  };
}
