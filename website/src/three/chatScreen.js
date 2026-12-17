import { SOURCES, VERIFY, verifiedNote } from '../botText.js';

// Draws a Telegram-like chat onto a 2D canvas. The 3D phone uses that canvas as the picture on its screen.
export const SCREEN_W = 720;
export const SCREEN_H = 1500;

const FONT = "'Mukta', sans-serif";
const C = {
  wall: '#e2ebea',
  bar: '#0e4a4f',
  barText: '#ffffff',
  barSoft: '#bcd6d6',
  bot: '#ffffff',
  botText: '#0b2f33',
  user: '#0e4a4f',
  userText: '#ffffff',
  input: '#ffffff',
  inputText: '#587276',
};
const PAD = 26;
const LINE = 45;

/** Canvas text only uses a web font once it is loaded, so wait for both alphabets. */
export function loadScreenFonts() {
  return Promise.all(['400', '600'].map((w) => document.fonts.load(`${w} 31px 'Mukta'`, 'aक')));
}

/** @param step 0 empty chat, 1 question, 2 "typing", 3 answer */
export function drawChat(ctx, chat, step, seconds) {
  const hi = chat.lang === 'hi';
  ctx.fillStyle = C.wall;
  ctx.fillRect(0, 0, SCREEN_W, SCREEN_H);

  let bottom = SCREEN_H - 150;
  ctx.font = `400 31px ${FONT}`;
  if (step === 3) {
    const { name, url, verified } = chat.sources[0];
    const lines = [
      ...wrap(ctx, chat.answer, 560), '',
      SOURCES[chat.lang],
      ...wrap(ctx, `[1] ${name}: ${url}${verifiedNote(verified, chat.lang)}`, 560), '',
      ...wrap(ctx, VERIFY[chat.lang], 560),
    ];
    bottom = bubble(ctx, lines, bottom, false);
  } else if (step === 2) {
    box(ctx, 28, bottom - 78, 150, 78, C.bot);
    for (let i = 0; i < 3; i++) {
      ctx.globalAlpha = 0.35 + 0.65 * Math.max(0, Math.sin(seconds * 7 - i * 0.9));
      ctx.fillStyle = C.botText;
      ctx.beginPath();
      ctx.arc(68 + i * 35, bottom - 39, 9, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.globalAlpha = 1;
    bottom -= 98;
  }
  if (step >= 1) bubble(ctx, wrap(ctx, chat.question, 500), bottom, true);

  // Title bar and message box go on top of the messages.
  ctx.fillStyle = C.bar;
  ctx.fillRect(0, 0, SCREEN_W, 178);
  ctx.fillStyle = C.input;
  ctx.fillRect(0, SCREEN_H - 122, SCREEN_W, 122);
  ctx.fillStyle = '#f5a31a';
  ctx.beginPath();
  ctx.arc(84, 116, 40, 0, Math.PI * 2);
  ctx.fill();
  ctx.fillStyle = '#1c0f03';
  ctx.font = `600 42px ${FONT}`;
  ctx.textAlign = 'center';
  ctx.fillText('स', 84, 131);
  ctx.textAlign = 'left';
  ctx.fillStyle = C.barText;
  ctx.font = `600 35px ${FONT}`;
  ctx.fillText('Scheme Saathi', 146, 112);
  ctx.fillStyle = C.barSoft;
  ctx.font = `400 27px ${FONT}`;
  ctx.fillText(step === 2 ? (hi ? 'टाइप कर रहा है...' : 'typing...') : 'bot', 146, 148);
  ctx.fillStyle = C.inputText;
  ctx.fillText(hi ? 'संदेश' : 'Message', 44, SCREEN_H - 58);
  ctx.fillStyle = '#000';
  ctx.beginPath();
  ctx.arc(SCREEN_W / 2, 38, 15, 0, Math.PI * 2); // front camera
  ctx.fill();
}

/** Draws one message whose lower edge is at `bottom`. Returns where the message above it should end. */
function bubble(ctx, lines, bottom, mine) {
  const width = Math.max(...lines.map((l) => ctx.measureText(l).width)) + PAD * 2;
  const height = lines.reduce((h, l) => h + (l ? LINE : LINE / 2), 0) + 34;
  const x = mine ? SCREEN_W - 28 - width : 28;
  box(ctx, x, bottom - height, width, height, mine ? C.user : C.bot);
  ctx.fillStyle = mine ? C.userText : C.botText;
  let y = bottom - height + 50;
  for (const line of lines) {
    ctx.fillText(line, x + PAD, y);
    y += line ? LINE : LINE / 2;
  }
  return bottom - height - 20;
}

function box(ctx, x, y, w, h, color) {
  ctx.fillStyle = color;
  ctx.beginPath();
  ctx.roundRect(x, y, w, h, 28);
  ctx.fill();
}

function wrap(ctx, text, width) {
  const lines = [];
  let line = '';
  for (const word of text.split(/\s+/)) {
    const next = line ? `${line} ${word}` : word;
    if (line && ctx.measureText(next).width > width) {
      lines.push(line);
      line = word;
    } else line = next;
  }
  return [...lines, line];
}
