import { ENROLMENT, verifiedNote } from '../botText.js';
import groups from '../data/schemes.json';
import { RisingHeading } from '../motion/reveal.jsx';

const count = groups.reduce((sum, { schemes }) => sum + schemes.length, 0);

export default function Schemes() {
  return (
    <section className="schemes">
      <RisingHeading>{`${count} schemes it can answer about`}</RisingHeading>
      <p className="section-lede">All are central government schemes. Each link goes to the official page or document.</p>
      <div className="scheme-groups">
        {groups.map(({ title, schemes }) => (
          <div className="scheme-group" key={title}>
            <h3>{title}</h3>
            <ul>
              {schemes.map(({ id, name, url, verified, enrolmentNotice }) => (
                <li key={id}>
                  <span className="scheme-name">{name.en}</span>
                  <span lang="hi">{name.hi}</span>
                  <span className="scheme-source">
                    <a href={url} target="_blank" rel="noreferrer" aria-label={`Official source for ${name.en}`}>{new URL(url).hostname.replace('www.', '')}</a>
                    {verifiedNote(verified, 'en')}
                  </span>
                  {enrolmentNotice && <span className="scheme-notice">Note: {ENROLMENT.en}</span>}
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
    </section>
  );
}
