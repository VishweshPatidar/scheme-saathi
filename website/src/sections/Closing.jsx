import TelegramLink from '../TelegramLink.jsx';

export default function Closing() {
  return (
    <footer className="closing">
      <h2>
        <span lang="hi">अब अपना सवाल पूछें</span>
        <span className="closing-en">Now ask your own question</span>
      </h2>
      <TelegramLink className="button button--marigold" />
      <p>Free to use, for people aged 18 and over. Not a government service.</p>
    </footer>
  );
}
