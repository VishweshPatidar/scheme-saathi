import { motion } from 'motion/react';
import { NO_MATCH, SOURCES, VERIFY, verifiedNote } from '../botText.js';
import { formatAnswer } from './formatAnswer.js';

export default function Message({ from, item }) {
  return (
    <motion.div
      className={`message message--${from}`}
      lang={item.lang}
      initial={{ opacity: 0, scale: 0.92 }}
      animate={{ opacity: 1, scale: 1 }}
      transition={{ duration: 0.2, ease: 'easeOut' }}
    >
      {from === 'user' ? item.question : <BotReply item={item} />}
    </motion.div>
  );
}

/** Same order as the bot's real reply: answer, sources, "not an official decision". */
export function BotReply({ item }) {
  const { lang } = item;
  if (item.status === 'no_match') return <p>{NO_MATCH[lang]}</p>;
  return (
    <>
      <p>{formatAnswer(item.answer).map(({ text, bold }, i) => (bold ? <b key={i}>{text}</b> : text))}</p>
      <p>
        {SOURCES[lang]}
        {item.sources.map(({ ref, name, url, verified }) => (
          <span className="source" key={ref}>
            [{ref}] {name}: <a href={url} target="_blank" rel="noreferrer">{url}</a>{verifiedNote(verified, lang)}
          </span>
        ))}
      </p>
      <p>{VERIFY[lang]}</p>
    </>
  );
}
