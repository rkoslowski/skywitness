import { useCallback, useEffect, useState } from "react";
import { type Check, checks, longDay, OUTCOMES, picture } from "./checks";
import { EvidenceCard } from "./EvidenceCard";
import { MapStage } from "./MapStage";
import type { Step } from "./stage";

const REPOSITORY = "https://github.com/rkoslowski/skywitness";

function Claim({ check }: { check: Check }) {
  const [start, rest] = check.text.split(check.marked, 2);
  return (
    <section className="claim">
      <blockquote>
        {start}
        <mark>{check.marked}</mark>
        {rest}
      </blockquote>
      <p className="small">
        {check.origin} {check.source && <a href={check.source}>Read the fact-check</a>}
      </p>
    </section>
  );
}

const STEPS: Step[] = ["flying", "before", "after", "measured"];

/** What the check has found so far, while the map replays it. */
function Progress({ check, step }: { check: Check; step: Step }) {
  const { card } = check;
  const marked = card.place.source === "user";
  const lines: [string, string][] = [
    ["Place", marked ? "Marked by hand" : card.place.name.split(",").slice(0, 2).join(",")],
    ["Before", longDay(card.before.day)],
    ["After", longDay(card.after.day)],
    ["Measuring", "Comparing the images"],
  ];
  return (
    <ol className="progress">
      {lines.slice(0, STEPS.indexOf(step) + 1).map(([name, value]) => (
        <li key={name}>
          <span>{name}</span>
          {value}
        </li>
      ))}
    </ol>
  );
}

function Picker({ chosen, onChoose }: { chosen: Check; onChoose: (check: Check) => void }) {
  return (
    <nav className="picker" aria-label="Saved checks">
      {checks.map((check) => (
        <button
          key={check.slug}
          type="button"
          aria-pressed={check === chosen}
          onClick={() => onChoose(check)}
        >
          <img src={picture(check, "small.webp")} alt="" />
          <span>
            {check.label}
            <small>{OUTCOMES[check.result.outcome]}</small>
          </span>
        </button>
      ))}
    </nav>
  );
}

function About() {
  return (
    <>
      <section>
        <h2>How a check works</h2>
        <ol className="steps">
          <li>
            <strong>Read.</strong> A small language model picks the place, the dates and the size out of
            the claim. It never sees the images.
          </li>
          <li>
            <strong>Confirm.</strong> You pick the right place from a list of matches. Nothing is measured
            before that.
          </li>
          <li>
            <strong>Find images.</strong> The closest clear images from before and after come from the
            Sentinel-2 satellites. If clouds hide too much, the check stops.
          </li>
          <li>
            <strong>Measure.</strong> Code compares both images, pixel by pixel, in light that the eye
            cannot see. Burnt ground, open water and leaves each reflect it differently.
          </li>
          <li>
            <strong>Decide.</strong> Fixed rules compare the claimed size with the measured one. The
            language model has no say in the verdict.
          </li>
        </ol>
      </section>
      <section>
        <h2>What it will not do</h2>
        <p>
          It never says who caused a change, or why. It declines claims about military activity, about
          people and about private homes. And if the images are not good enough, it says “cannot tell”
          instead of guessing.
        </p>
      </section>
      <section>
        <h2>Check your own claim</h2>
        <p>
          This page replays saved checks, so it cannot check new claims. The program is free and open
          source. It runs on your own computer, with free images and a local model.
        </p>
        <p>
          <a className="button" href={REPOSITORY}>
            Get Skywitness on GitHub
          </a>
        </p>
      </section>
    </>
  );
}

/** The check in the address, such as "#attabad", so that each one can be shared. */
const linked = () => checks.find((check) => `#${check.slug}` === location.hash) ?? checks[0]!;

export function App() {
  useEffect(() => {
    const follow = () => setCheck(linked());
    window.addEventListener("hashchange", follow);
    return () => window.removeEventListener("hashchange", follow);
  }, []);
  const [check, setCheck] = useState(linked);
  const [step, setStep] = useState<Step>("flying");
  const onStep = useCallback((next: Step) => setStep(next), []);
  const choose = (next: Check) => {
    setCheck(next);
    history.replaceState(null, "", `#${next.slug}`);
    window.scrollTo({ top: 0 });
  };
  return (
    <div className="page">
      <header>
        <h1>Skywitness</h1>
        <p>Checks claims about fires, lakes and forests against free satellite images.</p>
      </header>
      <Claim check={check} />
      <div className="map-column">
        <MapStage check={check} step={step} onStep={onStep} />
        <Picker chosen={check} onChoose={choose} />
      </div>
      <main>
        <div className="reveal" data-open={step === "done"} aria-live="polite">
          {step === "done" ? (
            <EvidenceCard check={check} />
          ) : (
            <Progress check={check} step={step} />
          )}
        </div>
        <About />
        <footer className="small">
          <p>
            Code: Apache-2.0. Images: Copernicus Sentinel-2, read from Earth Search. All sources are listed{" "}
            <a href={`${REPOSITORY}/blob/main/docs/sources.md`}>on GitHub</a>.
          </p>
        </footer>
      </main>
    </div>
  );
}
