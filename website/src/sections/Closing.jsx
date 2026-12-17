import { BOT_NOTE, REPO_URL } from '../config.js';
import TelegramLink from '../TelegramLink.jsx';
import Marigold from './Marigold.jsx';

export default function Closing() {
  return (
    <footer>
      <div className="closing">
        <div className="closing-text">
          <h2>
            <span lang="hi">अब अपना सवाल पूछें</span>
            <span className="closing-en">Now ask your own question</span>
          </h2>
          <div>
            <TelegramLink className="button button--main" />
            <p className="fineprint">{BOT_NOTE}</p>
          </div>
        </div>
        <Marigold />
      </div>
      <div className="footer-bar">
        <p>Free to use, for people aged 18 and over. Not a government service.</p>
        <nav aria-label="Project links">
          <a href={REPO_URL} target="_blank" rel="noreferrer">
            <Icon d="M12 2.5l2.9 6.1 6.6.9-4.8 4.6 1.2 6.6L12 17.5l-5.9 3.2 1.2-6.6L2.5 9.5l6.6-.9z" />
            Star on GitHub
          </a>
          <a href={`${REPO_URL}/issues/new`} target="_blank" rel="noreferrer">
            <Icon d="M4 4.5h16v11.5h-9l-4.5 4v-4H4z" />
            Give feedback on GitHub
          </a>
        </nav>
      </div>
    </footer>
  );
}

function Icon({ d }) {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" aria-hidden="true">
      <path d={d} fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinejoin="round" />
    </svg>
  );
}
