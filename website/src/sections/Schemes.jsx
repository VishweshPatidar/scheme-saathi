import { useState } from 'react';
import { ENROLMENT } from '../botText.js';
import groups from '../data/schemes.json';
import { RisingHeading } from '../motion/reveal.jsx';
import { splitName } from './schemeName.js';

const all = groups.flatMap(({ schemes }) => schemes);
const dates = all.map(({ verified }) => verified).sort();
const day = (isoDate) => new Date(isoDate)
  .toLocaleDateString('en-IN', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' });

export default function Schemes() {
  const [open, setOpen] = useState(0);
  return (
    <section className="schemes">
      <RisingHeading>{`${all.length} schemes it can answer about`}</RisingHeading>
      <p className="section-lede">
        All are central government schemes, checked on official websites between {day(dates[0])} and {day(dates.at(-1))}.
      </p>
      <div className="scheme-tabs" role="group" aria-label="Choose a topic">
        {groups.map(({ title, schemes }, i) => (
          <button key={title} type="button" aria-pressed={i === open} onClick={() => setOpen(i)}>
            {title} <span>{schemes.length}</span>
          </button>
        ))}
      </div>
      {/* All lists share one place on the page and only the chosen one shows, so the page doesn't jump. */}
      <div className="scheme-lists">
        {groups.map(({ title, schemes }, i) => (
          <ul key={title} className="scheme-list" data-open={i === open} aria-label={title}>
            {schemes.map((scheme) => <Scheme key={scheme.id} {...scheme} />)}
          </ul>
        ))}
      </div>
    </section>
  );
}

function Scheme({ name, url, enrolmentNotice }) {
  const { short, full } = splitName(name.en);
  return (
    <li>
      <h3>{short}</h3>
      {full && <p>{full}</p>}
      <p lang="hi">{splitName(name.hi).full ?? name.hi}</p>
      {enrolmentNotice && <p className="scheme-notice">Note: {ENROLMENT.en}</p>}
      <p className="scheme-source">
        Official source: <a href={url} target="_blank" rel="noreferrer">{new URL(url).hostname.replace('www.', '')}</a>
      </p>
    </li>
  );
}
