import { MotionConfig } from 'motion/react';
import { useEffect, useReducer, useRef } from 'react';
import TelegramLink from '../TelegramLink.jsx';
import Message from './Message.jsx';
import { chatReducer, itemById, newChat, questionsLeft } from './chatState.js';

const TYPING_MS = 2800; // the real bot also needs a few seconds

export default function ChatDemo() {
  const [chat, dispatch] = useReducer(chatReducer, 'hi', newChat);
  const log = useRef(null);
  const left = questionsLeft(chat);
  const finished = left.length === 0 && !chat.typing;

  useEffect(() => {
    if (!chat.typing) return undefined;
    const timer = setTimeout(() => dispatch({ type: 'answer' }), TYPING_MS);
    return () => clearTimeout(timer);
  }, [chat.typing]);

  // Keep the newest question at the top, so a long answer is read from its start. Moves only the chat, not the page.
  useEffect(() => {
    const questions = log.current.querySelectorAll('.message--user');
    const newest = questions[questions.length - 1];
    if (newest) log.current.scrollTo({ top: newest.offsetTop - 16 });
  }, [chat.messages.length]);

  function ask(id) {
    dispatch({ type: 'ask', id });
    log.current.focus({ preventScroll: true }); // the tapped button disappears, so keyboard users need a new place
  }

  return (
    <MotionConfig reducedMotion="user">
      <div className="chat">
        <header className="chat-bar">
          <span className="chat-avatar" lang="hi" aria-hidden="true">स</span>
          <div className="chat-title">
            <strong>Scheme Saathi</strong>
            <span>{chat.typing ? 'typing...' : 'bot'}</span>
          </div>
          <div className="chat-langs" role="group" aria-label="Chat language">
            {[['hi', 'हिंदी'], ['en', 'English']].map(([lang, label]) => (
              <button
                key={lang}
                type="button"
                lang={lang}
                aria-pressed={chat.lang === lang}
                onClick={() => chat.lang !== lang && dispatch({ type: 'restart', lang })}
              >
                {label}
              </button>
            ))}
          </div>
        </header>

        <div className="chat-log" ref={log} role="log" aria-label="Chat with the bot" tabIndex={0}>
          {chat.messages.length === 0 && <p className="chat-hint">Tap a question below to ask the bot</p>}
          {chat.messages.map(({ from, id }) => <Message key={`${from}-${id}`} from={from} item={itemById(id)} />)}
          {chat.typing && (
            <div className="message message--bot typing" role="img" aria-label="The bot is typing"><i /><i /><i /></div>
          )}
        </div>

        <div className="chat-questions">
          {left.map(({ id, lang, question }) => (
            <button key={id} type="button" lang={lang} disabled={!!chat.typing} onClick={() => ask(id)}>
              {question}
            </button>
          ))}
          {finished && (
            <div className="chat-end">
              <p>That was the last demo question. Ask your own in Telegram.</p>
              <TelegramLink className="button button--main" />
              <button type="button" className="button button--quiet" onClick={() => dispatch({ type: 'restart' })}>
                Restart demo
              </button>
            </div>
          )}
        </div>
      </div>
    </MotionConfig>
  );
}
