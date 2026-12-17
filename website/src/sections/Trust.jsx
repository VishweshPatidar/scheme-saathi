import { RisingHeading } from '../motion/reveal.jsx';

// The privacy lines say the same as the bot's consent message (backend/.../bot/Messages.java). Change both together.
export default function Trust() {
  return (
    <section className="trust">
      <RisingHeading>Good to know before you ask</RisingHeading>
      <div className="trust-columns">
        <div>
          <h3>What it can't do</h3>
          <ul>
            <li>It is not a government service, and its answers are not official decisions.</li>
            <li>It can make mistakes. Check the official website before you apply.</li>
            <li>It can't apply for you or check the status of an application.</li>
            <li>It can answer only a limited number of questions a day, for everyone together. When they run out, ask again tomorrow.</li>
          </ul>
        </div>
        <div>
          <h3>What happens to your data</h3>
          <ul>
            <li>The bot saves your Telegram ID, your language and the time you agreed.</li>
            <li>It saves your questions and its answers with a code instead of your Telegram ID, and deletes them after 90 days.</li>
            <li>Your age group and work are saved only if you add them. They are then sent to Google's AI with each question.</li>
            <li>Your questions are sent to Google's AI. Google may use them to improve its services, and its people may read them.</li>
            <li>Send /delete to the bot to delete everything it has saved about you. It can't take back what was already sent to Google.</li>
            <li>Please don't send your name, Aadhaar, phone number or bank details.</li>
          </ul>
        </div>
      </div>
    </section>
  );
}
