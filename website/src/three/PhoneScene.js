import * as THREE from 'three';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { SCREEN_H, SCREEN_W, drawChat, loadScreenFonts } from './chatScreen.js';

const PHONE_H = 4.2;
const PHONE_W = 2.06;
const CAMERA_Z = 12;
const STEP_SECONDS = [0.7, 1, 1.5, 10]; // empty chat, question, typing, answer
const BLOOM_SECONDS = 2.6;
const FRAME_MS = 1000 / 60 - 2; // at most about 60 pictures a second, also on 120 or 165 Hz screens
const FLOWER_DEPTH = 2.4;

/**
 * Draws the phone and the marigold behind it. `slot` is an empty HTML box: the phone is always placed over
 * it, so the layout stays in CSS. Throws if the browser has no WebGL. Calls `onLost` if the graphics card gives
 * up later (it can reset on weak devices), because the canvas is blank from then on.
 */
export async function createPhoneScene({ hero, canvas, slot, chats, onLost }) {
  await loadScreenFonts();
  const still = matchMedia('(prefers-reduced-motion: reduce)').matches;

  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 1.5));
  renderer.toneMapping = THREE.ACESFilmicToneMapping;

  const scene = new THREE.Scene();
  const pmrem = new THREE.PMREMGenerator(renderer);
  const room = new RoomEnvironment();
  const environment = pmrem.fromScene(room, 0.04);
  scene.environment = environment.texture; // gives the metal frame something to reflect
  scene.environmentIntensity = 0.3;
  room.dispose();
  pmrem.dispose();

  const camera = new THREE.PerspectiveCamera(30, 1, 0.1, 60);
  camera.position.z = CAMERA_Z;
  const key = new THREE.DirectionalLight('#ffdcb0', 2.5);
  key.position.set(3, 6, 4.5);
  const ember = new THREE.DirectionalLight('#ff6a1a', 1.1);
  ember.position.set(-6, -3, 3);
  const fill = new THREE.AmbientLight('#ff7a30', 1.1); // keeps shadows orange instead of olive
  scene.add(key, ember, fill);

  const screen = document.createElement('canvas');
  screen.width = SCREEN_W;
  screen.height = SCREEN_H;
  const ctx = screen.getContext('2d');
  const texture = new THREE.CanvasTexture(screen);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.anisotropy = renderer.capabilities.getMaxAnisotropy();

  const phone = createPhone(texture);
  const flower = createMarigold();
  flower.mesh.scale.setScalar(0.9);
  const stage = new THREE.Group();
  stage.add(flower.mesh, phone);
  scene.add(stage);

  const pointer = { x: 0, y: 0 };
  // The phone follows the mouse fully over the flower. Further out the effect fades slowly to nothing, so
  // there is no sudden jump. Distances are in flower sizes: 1 = its edge, 1.9 = about the middle of the headline.
  const onPointer = (event) => {
    const spot = slot.getBoundingClientRect();
    const radius = spot.height / 2;
    const x = (event.clientX - spot.left - spot.width / 2) / radius;
    const y = (event.clientY - spot.top - spot.height / 2) / radius;
    const distance = Math.hypot(x, y);
    const strength = 1 - THREE.MathUtils.smoothstep(distance, 1, 1.9);
    pointer.x = (x / Math.max(distance, 1)) * strength;
    pointer.y = (y / Math.max(distance, 1)) * strength;
  };
  const onPointerGone = () => {
    pointer.x = 0;
    pointer.y = 0;
  };

  function layout() {
    const box = hero.getBoundingClientRect();
    const spot = slot.getBoundingClientRect();
    renderer.setSize(box.width, box.height, false);
    camera.aspect = box.width / box.height;
    camera.updateProjectionMatrix();
    const unitsPerPixel = (2 * CAMERA_Z * Math.tan(THREE.MathUtils.degToRad(15))) / box.height;
    stage.position.x = (spot.left + spot.width / 2 - box.left - box.width / 2) * unitsPerPixel;
    stage.position.y = -(spot.top + spot.height / 2 - box.top - box.height / 2) * unitsPerPixel;
    stage.scale.setScalar((spot.height * unitsPerPixel) / (PHONE_H + 0.5));
    // Things further away look closer to the middle of the picture. Shift the flower so it stays behind the phone.
    flower.mesh.position.set(
      (stage.position.x * FLOWER_DEPTH) / CAMERA_Z, (stage.position.y * FLOWER_DEPTH) / CAMERA_Z, -FLOWER_DEPTH,
    );
    if (still) renderer.render(scene, camera);
  }

  let frame = 0;
  let last = 0;
  let seconds = 0;
  let chatIndex = 0;
  let step = 0;
  let stepTime = 0;

  function showChat() {
    drawChat(ctx, chats[chatIndex], step, seconds);
    texture.needsUpdate = true;
  }

  function tick(now) {
    frame = requestAnimationFrame(tick);
    if (now - last < FRAME_MS) return;
    const delta = Math.min((now - last) / 1000, 0.5); // real time, so slow devices skip frames instead of playing in slow motion
    last = now;
    seconds += delta;
    stepTime += delta;

    if (stepTime > STEP_SECONDS[step]) {
      stepTime = 0;
      step = (step + 1) % STEP_SECONDS.length;
      if (step === 0) chatIndex = (chatIndex + 1) % chats.length;
      showChat();
    } else if (step === 2) showChat(); // moving dots

    if (!flower.open) flower.bloom(Math.min(seconds / BLOOM_SECONDS, 1));
    flower.mesh.rotation.z = seconds * 0.025;
    const ease = 1 - Math.exp(-delta * 4);
    phone.rotation.y += (pointer.x * 0.5 - phone.rotation.y) * ease;
    phone.rotation.x += (pointer.y * 0.28 - phone.rotation.x) * ease;
    renderer.render(scene, camera);
  }

  // Draw only while the top section is visible, to save battery.
  const visibility = new IntersectionObserver(([entry]) => {
    cancelAnimationFrame(frame);
    // Not `isIntersecting`: that is also true when the section only touches the edge of the screen.
    if (entry.intersectionRatio > 0.01) {
      last = performance.now();
      frame = requestAnimationFrame(tick);
    }
  }, { threshold: [0, 0.01, 0.02] });

  if (still) step = 3;
  flower.bloom(still ? 1 : 0);
  showChat();
  const resize = new ResizeObserver(layout);
  resize.observe(hero);
  resize.observe(slot);
  layout();
  canvas.addEventListener('webglcontextlost', onLost);
  if (!still) {
    addEventListener('pointermove', onPointer);
    document.documentElement.addEventListener('pointerleave', onPointerGone);
    visibility.observe(hero);
  }

  return {
    dispose() {
      cancelAnimationFrame(frame);
      visibility.disconnect();
      resize.disconnect();
      canvas.removeEventListener('webglcontextlost', onLost);
      removeEventListener('pointermove', onPointer);
      document.documentElement.removeEventListener('pointerleave', onPointerGone);
      scene.traverse((object) => {
        object.geometry?.dispose();
        object.material?.dispose();
      });
      flower.mesh.dispose();
      texture.dispose();
      environment.dispose();
      renderer.dispose();
    },
  };
}

function roundedRect(w, h, r) {
  const shape = new THREE.Shape();
  const x = -w / 2;
  const y = -h / 2;
  shape.moveTo(x + r, y);
  shape.lineTo(x + w - r, y);
  shape.absarc(x + w - r, y + r, r, -Math.PI / 2, 0);
  shape.lineTo(x + w, y + h - r);
  shape.absarc(x + w - r, y + h - r, r, 0, Math.PI / 2);
  shape.lineTo(x + r, y + h);
  shape.absarc(x + r, y + h - r, r, Math.PI / 2, Math.PI);
  shape.lineTo(x, y + r);
  shape.absarc(x + r, y + r, r, Math.PI, Math.PI * 1.5);
  return shape;
}

function createPhone(texture) {
  const bevel = 0.045;
  const body = new THREE.Mesh(
    new THREE.ExtrudeGeometry(roundedRect(PHONE_W - bevel * 2, PHONE_H - bevel * 2, 0.27), {
      depth: 0.14, bevelSize: bevel, bevelThickness: bevel, bevelSegments: 6, curveSegments: 24,
    }),
    new THREE.MeshStandardMaterial({ color: '#2c6065', metalness: 0.8, roughness: 0.28 }),
  );
  body.position.z = -0.14 - bevel;

  const w = PHONE_W - 0.12;
  const h = PHONE_H - 0.12;
  const glass = new THREE.ShapeGeometry(roundedRect(w, h, 0.25), 24);
  // ShapeGeometry uses positions as texture coordinates; stretch them to 0..1 so the picture fits.
  const { position, uv } = glass.attributes;
  for (let i = 0; i < uv.count; i++) uv.setXY(i, position.getX(i) / w + 0.5, position.getY(i) / h + 0.5);
  const screen = new THREE.Mesh(glass, new THREE.MeshBasicMaterial({ map: texture, toneMapped: false }));
  screen.position.z = 0.004;

  const phone = new THREE.Group();
  phone.add(body, screen);
  return phone;
}

/** A marigold: many copies of one petal, placed in the same spiral that real flower heads use. */
function createMarigold() {
  const count = 190;
  const petal = new THREE.PlaneGeometry(1, 1, 12, 7);
  petal.translate(0, 0.5, 0);
  const p = petal.attributes.position;
  const shade = [];
  for (let i = 0; i < p.count; i++) {
    const side = p.getX(i) * 2; // -1..1 across
    const along = p.getY(i); // 0 base .. 1 tip
    const ruffle = Math.sin(side * 9) * 0.06 * along * along;
    p.setXYZ(
      i,
      side * (0.1 + 0.36 * Math.sin(along * 2.1)),
      along * (1 - 0.3 * side * side) + ruffle * 0.8,
      0.22 * along * along - 0.14 * side * side * along + ruffle,
    );
    const light = 0.06 + 0.94 * along ** 1.7; // dark at the base, bright at the tip
    const gold = 0.3 + 0.9 * along ** 5; // orange petal with a golden edge
    shade.push(light, light * gold, light * gold * 0.5);
  }
  petal.setAttribute('color', new THREE.Float32BufferAttribute(shade, 3));
  petal.computeVertexNormals();

  const mesh = new THREE.InstancedMesh(
    petal,
    new THREE.MeshStandardMaterial({ vertexColors: true, side: THREE.DoubleSide, roughness: 0.62 }),
    count,
  );
  mesh.frustumCulled = false;
  const color = new THREE.Color();
  const variation = Array.from({ length: count }, (_, i) => Math.abs(Math.sin(i * 127.1) * 43758.5) % 1);
  for (let i = 0; i < count; i++) {
    const out = Math.sqrt(i / count);
    color.setHSL(0.085 + 0.02 * variation[i], 1, 0.5 + 0.08 * variation[i]);
    mesh.setColorAt(i, color.multiplyScalar(1 - 0.12 * out ** 4));
  }

  const dummy = new THREE.Object3D();
  const flower = {
    mesh,
    open: false,
    /** @param t 0 = bud, 1 = fully open */
    bloom(t) {
      const eased = 1 - (1 - t) ** 3;
      for (let i = 0; i < count; i++) {
        const out = Math.sqrt(i / count);
        dummy.rotation.set(0, 0, i * 2.39996); // the golden angle, in radians
        dummy.position.set(0, 0, (1 - out) * 0.9);
        dummy.translateY(out * (1.75 + 0.3 * variation[i]) * (0.35 + 0.65 * eased));
        const tilt = 1.4 - out * 1.05 * eased + (variation[i] - 0.5) * 0.4;
        dummy.rotateX(tilt);
        dummy.scale.setScalar((0.55 + 0.75 * out + 0.15 * variation[i]) * (0.45 + 0.55 * eased));
        dummy.updateMatrix();
        mesh.setMatrixAt(i, dummy.matrix);
      }
      mesh.instanceMatrix.needsUpdate = true;
      flower.open = t === 1;
    },
  };
  return flower;
}
