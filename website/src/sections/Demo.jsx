import ChatDemo from '../chat/ChatDemo.jsx';
import { RisingHeading, StandUp } from '../motion/reveal.jsx';
import Petals from '../petals/Petals.jsx';

export default function Demo() {
  return (
    <section className="demo" id="demo">
      <Petals />
      <div className="demo-text">
        <RisingHeading>See how it answers</RisingHeading>
        <StandUp as="p">
          Tap a question and read the reply. These are the bot's real answers, recorded in December 2026 and
          shown word for word.
        </StandUp>
        <StandUp as="p">
          It doesn't know everything. In each language, one question is about something it has no verified data
          for, so you can see what it says then.
        </StandUp>
      </div>
      <StandUp>
        <ChatDemo />
      </StandUp>
    </section>
  );
}
