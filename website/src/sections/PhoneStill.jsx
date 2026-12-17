import { BotReply } from '../chat/Message.jsx';

/** Plain HTML phone for browsers without 3D support. */
export default function PhoneStill({ chat }) {
  return (
    <div className="phone-still" lang={chat.lang}>
      <p className="still-question">{chat.question}</p>
      <div className="still-answer"><BotReply item={chat} /></div>
    </div>
  );
}
