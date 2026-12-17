// How one petal moves. No drawing here, so it can be tested. Distances in pixels, speeds in pixels per second.
export const MARGIN = 60; // petals leave and come back this far outside the screen, so nobody sees the jump
const WIND_RADIUS = 190;
const MAX_SPEED = 750;

export function newPetal(x, y, random = Math.random) {
  const size = 18 + random() * 20;
  return {
    x, y, size,
    vx: 0,
    vy: 0,
    fall: 26 + size * 1.1, // bigger petals look closer, so they fall faster
    sway: 18 + random() * 26,
    rhythm: 0.5 + random() * 0.6,
    phase: random() * Math.PI * 2,
    angle: random() * Math.PI * 2,
    tumble: random() * Math.PI * 2,
    spin: random() < 0.5 ? -1 : 1,
  };
}

/**
 * Moves a petal forward by `dt` seconds. `scrolled` is how far the page moved since the last step.
 * `mouse` is { x, y, vx, vy }, or null when there is no mouse on the page.
 */
export function movePetal(petal, { dt, time, width, height, scrolled, mouse }) {
  // Drift back to the normal falling speed after a push, like air slowing it down.
  const calm = 1 - Math.exp(-dt * 1.6);
  petal.vx += (Math.sin(time * petal.rhythm + petal.phase) * petal.sway - 8 - petal.vx) * calm;
  petal.vy += (petal.fall - petal.vy) * calm;

  if (mouse) {
    const dx = petal.x - mouse.x;
    const dy = petal.y - mouse.y;
    const distance = Math.hypot(dx, dy) || 1;
    if (distance < WIND_RADIUS) {
      const strength = (1 - distance / WIND_RADIUS) ** 2;
      petal.vx += ((dx / distance) * 900 + mouse.vx * 3) * strength * dt;
      petal.vy += ((dy / distance) * 900 + mouse.vy * 3) * strength * dt;
    }
  }
  const speed = Math.hypot(petal.vx, petal.vy);
  if (speed > MAX_SPEED) {
    petal.vx *= MAX_SPEED / speed;
    petal.vy *= MAX_SPEED / speed;
  }

  petal.x = wrap(petal.x + petal.vx * dt, width);
  petal.y = wrap(petal.y + petal.vy * dt - scrolled * 0.75, height);
  petal.angle += petal.spin * (0.35 + speed * 0.004) * dt;
  petal.tumble += (0.8 + speed * 0.01) * dt;
}

/** Leaving on one side means coming back on the other, so the number of petals in view stays the same. */
function wrap(value, length) {
  const range = length + MARGIN * 2;
  return ((((value + MARGIN) % range) + range) % range) - MARGIN;
}
