import { useInView, useReducedMotion } from 'motion/react';
import { useEffect, useRef, useState } from 'react';
import { verifiedNote } from '../botText.js';
import { itemById } from '../chat/chatState.js';
import how from '../data/how.json';
import { RisingHeading } from '../motion/reveal.jsx';

const example = itemById(how.answerId);
const [source] = example.sources;

const STEPS = [
  { title: 'You ask', text: 'In Hindi or English, in your own words.' },
  {
    title: 'It looks in verified data',
    text: 'Each scheme was read on official websites and checked by a person before it was added.',
  },
  {
    title: 'It answers and shows the source',
    text: 'The answer comes only from that data. If nothing fits your question, it says so.',
  },
];
// The scene plays in a loop. Phase 0 is the short empty moment between two rounds; phases 1 to 3 are the steps.
const PHASE_MS = [700, 2600, 4200, 5500];
const LAST = STEPS.length;

/** One question on its way through the bot, again and again. */
export default function How() {
  const still = useReducedMotion();
  const [phase, setPhase] = useState(still ? LAST : 1);
  const [playing, setPlaying] = useState(true);
  const scene = useRef(null);
  const seen = useInView(scene, { amount: 0.4 });

  useEffect(() => {
    if (!playing || still || !seen) return undefined;
    const timer = setTimeout(() => setPhase((phase + 1) % PHASE_MS.length), PHASE_MS[phase]);
    return () => clearTimeout(timer);
  }, [playing, still, seen, phase]);

  return (
    <section className="how">
      <div>
        <RisingHeading>How it finds an answer</RisingHeading>
        <ol className="steps">
          {STEPS.map(({ title, text }, i) => (
            <li key={title}>
              <button type="button" aria-pressed={i + 1 === Math.max(phase, 1)} onClick={() => setPhase(i + 1)}>
                <span className="step-number" aria-hidden="true">{i + 1}</span>
                <span><strong>{title}</strong><span className="step-text">{text}</span></span>
              </button>
            </li>
          ))}
        </ol>
        {!still && (
          <button type="button" className="scene-pause" onClick={() => setPlaying(!playing)}>
            {playing ? 'Pause animation' : 'Play animation'}
          </button>
        )}
      </div>
      <Scene ref={scene} phase={phase} />
    </section>
  );
}

/** The question, the saved scheme data and the answer. styles.css moves them according to `data-phase`. */
function Scene({ ref, phase }) {
  return (
    <div className="scene" data-phase={phase} ref={ref}>
      <p className="scene-question">{example.question}</p>
      <div className="sheet">
        <p className="sheet-label">Saved scheme data{verifiedNote(source.verified, 'en')}</p>
        <p className="sheet-name">{source.name}</p>
        <p><mark>{how.dataLine}</mark></p>
      </div>
      <div className="scene-answer" inert={phase !== LAST}>
        <p>{markAmounts(example.answer)}</p>
        <p className="scene-source">
          [1] <a href={source.url} target="_blank" rel="noreferrer">{new URL(source.url).hostname}</a>
          {verifiedNote(source.verified, 'en')}
        </p>
      </div>
    </div>
  );
}

/** Marks the amounts in the answer like the line in the data sheet, to show where they came from. */
function markAmounts(text) {
  return text.split(/(₹ [\d.]+(?:\/-| Lakh))/).map((part, i) => (i % 2 ? <mark key={i}>{part}</mark> : part));
}
