import { readFileSync, readdirSync } from 'node:fs';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { ENROLMENT, NO_MATCH, VERIFY, verifiedNote } from './botText.js';
import { BotReply } from './chat/Message.jsx';
import { chatReducer, itemById, newChat, questionsLeft } from './chat/chatState.js';
import { formatAnswer } from './chat/formatAnswer.js';
import items from './data/demo.json';
import how from './data/how.json';
import { MARGIN, movePetal, newPetal } from './petals/petalMotion.js';
import groups from './data/schemes.json';
import { splitName } from './sections/schemeName.js';
import TelegramLink from './TelegramLink.jsx';
import Closing from './sections/Closing.jsx';
import Trust from './sections/Trust.jsx';

const ROOT = new URL('../../', import.meta.url);
const read = (path) => readFileSync(new URL(path, ROOT), 'utf8');

describe('demo data matches the project', () => {
  const schemeIds = readdirSync(new URL('data/schemes/', ROOT))
    .filter((file) => /^[^_].*\.json$/.test(file))
    .map((file) => file.replace('.json', ''));
  const schemeFile = (id) => JSON.parse(read(`data/schemes/${id}.json`));

  it.each(items.filter((i) => i.sources).map((i) => [i.id, i]))('%s: name, link and date come from data/schemes', (_, item) => {
    for (const source of item.sources) {
      expect(schemeIds).toContain(source.schemeId);
      const scheme = schemeFile(source.schemeId);
      expect(source).toMatchObject({
        name: scheme.name[item.lang], url: scheme.sources[0].url, verified: scheme.last_verified,
      });
    }
  });

  it('every answer cites only the sources it shows', () => {
    for (const item of items.filter((i) => i.status === 'answered')) {
      const cited = new Set([...item.answer.matchAll(/\[(\d+)\]/g)].map((m) => Number(m[1])));
      expect([...cited]).toEqual(item.sources.map((s) => s.ref));
    }
  });

  it('each language has three answers and one "no verified information"', () => {
    for (const lang of ['hi', 'en']) {
      expect(items.filter((i) => i.lang === lang).map((i) => i.status))
        .toEqual(['answered', 'answered', 'answered', 'no_match']);
    }
  });

  it('fixed lines are the same as in AnswerFormatter.java', () => {
    const java = read('backend/src/main/java/com/schemesaathi/backend/bot/AnswerFormatter.java');
    const constant = (name) => {
      const code = java.match(new RegExp(`String ${name} = ([^;]+);`))[1];
      return [...code.matchAll(/"([^"]*)"/g)].map((m) => m[1]).join('');
    };
    expect(VERIFY).toEqual({ hi: constant('VERIFY_HI'), en: constant('VERIFY_EN') });
    expect(NO_MATCH).toEqual({ hi: constant('NO_MATCH_HI'), en: constant('NO_MATCH_EN') });
    expect(ENROLMENT.en).toBe(constant('ENROLMENT_EN'));
  });

  it('the scheme list shows every verified scheme once, with its current name, link, date and notice', () => {
    const shown = groups.flatMap((g) => g.schemes);
    expect(shown.map((s) => s.id).sort()).toEqual([...schemeIds].sort());
    for (const scheme of shown) {
      const file = schemeFile(scheme.id);
      expect(scheme).toEqual({
        id: file.id, name: file.name, url: file.sources[0].url, verified: file.last_verified,
        enrolmentNotice: Boolean(file.enrolment),
      });
    }
  });

  it('"How it works" quotes the scheme data word for word', () => {
    const { schemeId } = itemById(how.answerId).sources[0];
    expect(schemeFile(schemeId).sections.benefits.split('\n')).toContain(how.dataLine);
  });

  it('the website promises the same number of days as the bot', () => {
    const days = read('backend/src/main/resources/application.yaml').match(/QUERY_LOG_RETENTION_DAYS:(\d+)/)[1];
    expect(renderToStaticMarkup(<Trust />)).toContain(`after ${days} days`);
  });
});

describe('page', () => {
  it('the Telegram button opens the bot', () => {
    expect(renderToStaticMarkup(<TelegramLink />)).toContain('href="https://t.me/SchemeSaathiBot"');
  });

  it('the footer links to the code and the feedback page', () => {
    const html = renderToStaticMarkup(<Closing />);
    expect(html).toContain('href="https://github.com/VishweshPatidar/scheme-saathi"');
    expect(html).toContain('href="https://github.com/VishweshPatidar/scheme-saathi/issues/new"');
  });

  it.each([
    ['Pradhan Mantri Kisan Samman Nidhi (PM-KISAN)', 'PM-KISAN', 'Pradhan Mantri Kisan Samman Nidhi'],
    ['Kisan Credit Card (KCC) Scheme', 'KCC', 'Kisan Credit Card Scheme'],
    ['Guarantee Mission (Gramin): VB—G RAM G', 'VB—G RAM G', 'Guarantee Mission (Gramin)'],
    ['PM Vishwakarma', 'PM Vishwakarma', null],
  ])('splits the scheme name "%s"', (name, short, full) => {
    expect(splitName(name)).toEqual({ short, full });
  });
});

describe('formatAnswer', () => {
  it('turns list stars into bullets and double stars into bold', () => {
    expect(formatAnswer('Rules:\n* Pay **Rs. 20** [1]\n- Age 18')).toEqual([
      { text: 'Rules:\n• Pay ', bold: false },
      { text: 'Rs. 20', bold: true },
      { text: ' [1]\n• Age 18', bold: false },
    ]);
  });

  it('writes dates like the bot does', () => {
    expect(verifiedNote('2026-12-05', 'en')).toBe(' (verified: 05-12-2026)');
  });
});

describe('petals', () => {
  const step = { dt: 1 / 60, time: 0, width: 1000, height: 800, scrolled: 0, mouse: null };

  it('stay on the screen however far the visitor scrolls', () => {
    const petal = newPetal(500, 400);
    for (const scrolled of [860, 5000, -3000, 33]) {
      movePetal(petal, { ...step, scrolled });
      expect(petal.y).toBeGreaterThanOrEqual(-MARGIN);
      expect(petal.y).toBeLessThanOrEqual(step.height + MARGIN);
    }
  });

  it('are pushed away by a near mouse, not by a far one, and calm down afterwards', () => {
    const push = (mouseX) => {
      const petal = newPetal(500, 400, () => 0.5);
      for (let i = 0; i < 20; i++) movePetal(petal, { ...step, mouse: { x: mouseX, y: 400, vx: 0, vy: 0 } });
      return petal;
    };
    const near = push(450);
    expect(near.vx).toBeGreaterThan(push(50).vx + 50);
    for (let i = 0; i < 300; i++) movePetal(near, step);
    expect(Math.abs(near.vx)).toBeLessThan(60);
  });
});

describe('chat', () => {
  const run = (state, ...actions) => actions.reduce(chatReducer, state);

  it('a tapped question is answered with its own reply', () => {
    const asked = run(newChat('en'), { type: 'ask', id: 'g046' });
    expect(asked.typing).toBe('g046');
    const answered = run(asked, { type: 'answer' });
    expect(answered.messages).toEqual([{ from: 'user', id: 'g046' }, { from: 'bot', id: 'g046' }]);
    expect(answered.typing).toBeNull();
    expect(questionsLeft(answered).map((q) => q.id)).toEqual(['g002', 'g015', 'g060']);
  });

  it('ignores taps while typing, repeated questions and the other language', () => {
    const typing = run(newChat('en'), { type: 'ask', id: 'g002' });
    expect(run(typing, { type: 'ask', id: 'g015' })).toBe(typing);
    const answered = run(typing, { type: 'answer' });
    expect(run(answered, { type: 'ask', id: 'g002' })).toBe(answered);
    expect(run(answered, { type: 'ask', id: 'g001' })).toBe(answered);
  });

  it('changing language while typing starts a clean chat', () => {
    const state = run(newChat('hi'), { type: 'ask', id: 'g001' }, { type: 'restart', lang: 'en' }, { type: 'answer' });
    expect(state).toEqual(newChat('en'));
  });

  it('shows the answer, official link and warning', () => {
    const html = renderToStaticMarkup(<BotReply item={itemById('g001')} />);
    expect(html).toContain('6000/-');
    expect(html).toContain('href="https://pmkisan.gov.in/"');
    expect(html).toContain(VERIFY.hi);
  });

  it('shows no link when the bot has no verified information', () => {
    const html = renderToStaticMarkup(<BotReply item={itemById('g060')} />);
    expect(html).toBe(`<p>${NO_MATCH.en.replaceAll("'", '&#x27;')}</p>`);
  });
});
