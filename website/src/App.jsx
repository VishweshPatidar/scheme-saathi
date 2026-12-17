import Closing from './sections/Closing.jsx';
import Demo from './sections/Demo.jsx';
import Hero from './sections/Hero.jsx';
import How from './sections/How.jsx';
import Schemes from './sections/Schemes.jsx';
import Trust from './sections/Trust.jsx';

export default function App() {
  return (
    <>
      <main>
        <Hero />
        <Demo />
        <How />
        <Schemes />
        <Trust />
      </main>
      <Closing />
    </>
  );
}
