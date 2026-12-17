import { useInView } from 'motion/react';
import { useEffect, useRef, useState } from 'react';

// 3D entrances. Scrolling only starts them; the movement itself is a CSS transition (styles.css), which the browser
// plays on the graphics card. So it stays smooth however unevenly the visitor scrolls.

/** Leans back like something lying on a table, and stands up when it is scrolled into view. */
export function StandUp({ as: Tag = 'div', children }) {
  const box = useRef(null);
  const shown = useShown(box);
  return <div ref={box} className="stand-up" data-shown={shown}><Tag>{children}</Tag></div>;
}

/** Heading whose words stand up one after another, like cards hinged at the bottom. `children` must be plain text. */
export function RisingHeading({ children }) {
  const box = useRef(null);
  const shown = useShown(box);
  return (
    <h2 ref={box} data-shown={shown}>
      {children.split(' ').flatMap((word, i) => [
        i > 0 && ' ',
        <span key={i} className="rise-word" style={{ '--i': i }}>{word}</span>,
      ])}
    </h2>
  );
}

/**
 * True once the top of the element is well inside the screen. False again only when all of it is off the screen,
 * so it can play again on the next visit but never disappears while someone looks at it.
 */
function useShown(box) {
  const inside = useInView(box, { margin: '0px 0px -15% 0px' });
  const onScreen = useInView(box);
  const [shown, setShown] = useState(false);
  useEffect(() => {
    if (inside) setShown(true);
    else if (!onScreen) setShown(false);
  }, [inside, onScreen]);
  return shown;
}
