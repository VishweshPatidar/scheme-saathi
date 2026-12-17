import { useEffect, useRef, useState } from 'react';
import { BOT_NOTE } from '../config.js';
import TelegramLink from '../TelegramLink.jsx';
import { itemById } from '../chat/chatState.js';
import PhoneStill from './PhoneStill.jsx';

const chats = [itemById('g001'), itemById('g002')]; // played on the 3D phone

export default function Hero() {
  const hero = useRef(null);
  const canvas = useRef(null);
  const slot = useRef(null);
  const [view, setView] = useState('loading'); // loading | 3d | still

  useEffect(() => {
    let scene;
    let cancelled = false;
    const showStill = () => {
      scene?.dispose();
      scene = null;
      if (!cancelled) setView('still');
    };
    // Loaded separately, so the text appears first and the heavy 3D code follows.
    import('../three/PhoneScene.js')
      .then(({ createPhoneScene }) =>
        cancelled
          ? null
          : createPhoneScene({
            hero: hero.current, canvas: canvas.current, slot: slot.current, chats, onLost: showStill,
          }))
      .then((created) => {
        if (cancelled) created?.dispose();
        else if (created) {
          scene = created;
          setView('3d');
        }
      })
      .catch((error) => {
        console.warn('3D is not available, showing the still phone.', error);
        showStill();
      });
    return () => {
      cancelled = true;
      scene?.dispose();
    };
  }, []);

  return (
    <section className={`hero hero--${view}`} ref={hero}>
      <canvas className="hero-canvas" ref={canvas} aria-hidden="true" />
      <header className="topbar">
        <span className="wordmark">Scheme Saathi</span>
        <TelegramLink className="topbar-link" />
      </header>
      <div className="hero-body">
        <div className="hero-text">
          <h1>
            <span lang="hi" className="title-hi">सरकारी योजना, सीधा जवाब</span>
            <span className="title-en">Government schemes, straight answers</span>
          </h1>
          <p className="lede">
            A Telegram bot you can ask in Hindi or English. It answers only from verified scheme
            data and gives you the official link to check.
          </p>
          <div className="actions">
            <a className="button button--main" href="#demo">Try the demo</a>
            <TelegramLink className="button button--quiet" />
          </div>
          <p className="fineprint">Not a government service. {BOT_NOTE}</p>
        </div>
        <div className="phone-slot" ref={slot}>
          {view === 'still' && <PhoneStill chat={chats[0]} />}
        </div>
      </div>
    </section>
  );
}
