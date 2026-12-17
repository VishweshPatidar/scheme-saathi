import { motion, useInView, useReducedMotion } from 'motion/react';
import { useEffect, useRef, useState } from 'react';
import { verifiedNote } from '../botText.js';
import { itemById } from '../chat/chatState.js';
import how from '../data/how.json';
import { RisingHeading } from '../motion/reveal.jsx';

const example = itemById(how.answerId);
const [source] = example.sources;

const STEPS = [
  {
    title: 'You ask',
    text: 'In Hindi or English, in your own words.',
    face: <p className="face-big">{example.question}</p>,
  },
  {
    title: 'It looks in verified data',
    text: 'Each scheme was read on official websites and checked by a person before it was added.',
    face: (
      <>
        <p className="face-small">{source.name}</p>
        <p className="face-big">{how.dataLine}</p>
      </>
    ),
  },
  {
    title: 'It answers and shows the source',
    text: 'The answer comes only from that data. If nothing fits your question, it says so.',
    face: (
      <>
        <p className="face-big">{example.answer}</p>
        <p className="face-small">
          [1] <a href={source.url} target="_blank" rel="noreferrer">{new URL(source.url).hostname}</a>
          {verifiedNote(source.verified, 'en')}
        </p>
      </>
    ),
  },
];
const AUTO_MS = 3200;

/** A three-sided block that turns to the side of the chosen step. It turns by itself once, until someone clicks. */
export default function How() {
  const [step, setStep] = useState(0);
  const [auto, setAuto] = useState(true);
  const block = useRef(null);
  const still = useReducedMotion();
  const seen = useInView(block, { amount: 0.7 });

  useEffect(() => {
    if (!auto || still || !seen || step === STEPS.length - 1) return undefined;
    const timer = setTimeout(() => setStep(step + 1), AUTO_MS);
    return () => clearTimeout(timer);
  }, [auto, still, seen, step]);

  function choose(i) {
    setAuto(false);
    setStep(i);
  }

  return (
    <section className="how">
      <div>
        <RisingHeading>How it finds an answer</RisingHeading>
        <ol className="steps">
          {STEPS.map(({ title, text }, i) => (
            <li key={title}>
              <button type="button" aria-pressed={i === step} onClick={() => choose(i)}>
                <span className="step-number" aria-hidden="true">{i + 1}</span>
                <span><strong>{title}</strong><span className="step-text">{text}</span></span>
              </button>
            </li>
          ))}
        </ol>
      </div>
      <div className="block-space" ref={block}>
        <motion.div
          className="block"
          initial={false}
          animate={{ rotateX: step * -120 }}
          transition={still ? { duration: 0 } : { type: 'spring', stiffness: 70, damping: 15 }}
          transformTemplate={(_, turn) => `translateZ(calc(var(--depth) * -1)) ${turn === 'none' ? '' : turn}`}
        >
          {STEPS.map(({ title, face }, i) => (
            <div key={title} className={`face face--${i}`} style={{ '--turn': `${i * 120}deg` }} inert={i !== step}>
              {face}
            </div>
          ))}
        </motion.div>
      </div>
    </section>
  );
}
