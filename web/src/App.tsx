import { useCallback, useEffect, useState } from "react";
import { flushSync } from "react-dom";
import * as api from "./api";
import { type Box, type Check, checks, longDay, OUTCOMES, picture } from "./checks";
import { EvidenceCard, StoppedCard } from "./EvidenceCard";
import { MapStage } from "./MapStage";
import { ClaimForm, PlaceForm, Working } from "./NewCheck";
import { Report } from "./Report";
import { useCutImages } from "./Share";
import { Sign } from "./Sign";
import type { Step } from "./stage";
import { useLiveCheck } from "./useLiveCheck";

const REPOSITORY = "https://github.com/rkoslowski/skywitness";

interface ClaimProps {
  text: string;
  marked: string | null;
  origin?: string;
  source?: string | null;
}

function Claim({ text, marked, origin, source }: ClaimProps) {
  const at = marked ? text.indexOf(marked) : -1;
  return (
    <section className="claim">
      <blockquote>
        {marked && at >= 0 ? (
          <>
            {text.slice(0, at)}
            <mark>{marked}</mark>
            {text.slice(at + marked.length)}
          </>
        ) : (
          text
        )}
      </blockquote>
      {origin && (
        <p className="small">
          {origin} {source && <a href={source}>Read the fact-check</a>}
        </p>
      )}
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

function Picker({ chosen, onChoose }: { chosen: Check | null; onChoose: (check: Check) => void }) {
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
            <small>
              <Sign outcome={check.result.outcome} /> {OUTCOMES[check.result.outcome]}
            </small>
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
            Sentinel-2 satellites, or from Landsat before 2017. If clouds hide too much, the check stops.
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
      {!api.live && (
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
      )}
    </>
  );
}

/** The saved check in the address, such as "#attabad", so that each one can be shared. */
const saved = () => checks.find((check) => `#${check.slug}` === location.hash) ?? null;
/** The new check in the address, so that a reload does not lose it. */
const own = () => /^\/check\/([0-9a-f-]{36})$/.exec(location.pathname)?.[1];
/** How that address looked before milestone 8. */
const old = () => /^#check=([0-9a-f-]{36})$/.exec(location.hash)?.[1];

const TITLE = "Skywitness: check claims against satellite images";

export function App() {
  const { live, start, confirm, resume, open, reset } = useLiveCheck();
  const [replay, setReplay] = useState<Check | null>(() => saved() ?? (api.live ? null : checks[0]!));
  const [step, setStep] = useState<Step>("flying");
  const [article, setArticle] = useState<api.Article | null>(null);
  const [aiming, setAiming] = useState(false);
  const [aimed, setAimed] = useState<Box | null>(null);
  const [preview, setPreview] = useState<Box | null>(null);

  useEffect(() => {
    const follow = () => {
      const moved = api.live && old();
      if (moved) return location.replace(api.page(moved));
      const id = api.live && own();
      setReplay(saved() ?? (api.live ? null : checks[0]!));
      if (id) void open(id);
    };
    follow();
    window.addEventListener("hashchange", follow);
    return () => window.removeEventListener("hashchange", follow);
  }, [open]);

  useEffect(() => {
    // Paper shows the finished card, even in the middle of the flight, and nobody can open a part of it.
    const complete = () => {
      flushSync(() => setStep("done"));
      document.querySelector(".card details")?.setAttribute("open", "");
    };
    window.addEventListener("beforeprint", complete);
    return () => window.removeEventListener("beforeprint", complete);
  }, []);

  const choose = (next: Check) => {
    reset();
    setReplay(next);
    history.replaceState(null, "", `./#${next.slug}`);
    window.scrollTo({ top: 0 });
  };
  const again = (text = "") => {
    reset(text);
    setReplay(null);
    history.replaceState(null, "", "./");
    window.scrollTo({ top: 0 });
  };

  const asking = !replay && live.phase === "asking";
  const onTheWay = asking || (!replay && (live.phase === "running" || live.phase === "drawing"));
  // Each step starts at the top, also after a click far down in the form.
  useEffect(() => {
    // The form that had the focus is gone, so the keyboard would start again at the top.
    if (live.phase !== "form" && live.phase !== "reading") {
      document.getElementById("result")?.focus({ preventScroll: true });
    }
    window.scrollTo({ top: 0 }); // returns a promise in some browsers, so not as the last value
  }, [live.phase]);
  const check = replay ?? (live.phase === "done" ? (live.check ?? null) : null);
  const images = useCutImages(check);
  const reached = useCallback((next: Step) => setStep(next), []);
  const answer = "answer" in live ? live.answer : null;
  const title = (!replay && answer?.title) || TITLE;
  useEffect(() => {
    document.title = title;
  }, [title]);
  return (
    <div className="page" data-own-check={!replay && !!answer}>
      <a className="skip" href="#result" onClick={(event) => {
        event.preventDefault();
        document.getElementById("result")?.focus();
      }}>
        Skip to the result
      </a>
      <header>
        <h1>Skywitness</h1>
        <p>Checks claims about fires, lakes and forests against free satellite images.</p>
        {api.live && (
          <nav className="ways">
            {(replay || live.phase !== "form") && (
              <button type="button" className="plain" onClick={() => again()}>
                Check a new claim
              </button>
            )}
            <a href="history">Past checks</a>
          </nav>
        )}
      </header>
      {check && replay && <Claim {...check} />}
      {!replay && answer && <Claim text={answer.text} marked={answer.marked} />}
      {!replay && (live.phase === "form" || live.phase === "reading") && (
        <div className="claim">
          <ClaimForm
            text={live.text}
            busy={live.phase === "reading"}
            problem={live.phase === "form" ? live.problem : undefined}
            article={article}
            onArticle={setArticle}
            onStart={start}
          />
        </div>
      )}
      <div className="map-column">
        <MapStage
          check={check}
          step={step}
          onStep={reached}
          proposed={onTheWay ? (preview ?? answer?.area ?? null) : null}
          aiming={asking && aiming}
          onAimed={setAimed}
        />
        <Picker chosen={replay} onChoose={choose} />
      </div>
      <main id="result" tabIndex={-1}>
        {asking && (
          <PlaceForm
            answer={live.answer}
            aiming={aiming}
            aimed={aimed}
            onAim={setAiming}
            onPreview={setPreview}
            onConfirm={(given) => {
              if (given.bbox) setPreview(given.bbox);
              setAiming(false);
              void confirm(live.answer, given);
            }}
          />
        )}
        {!replay && live.phase === "running" && <Working step={live.answer.step} />}
        {!replay && live.phase === "drawing" && live.answer.result && (
          <section aria-live="polite">
            <StoppedCard result={live.answer.result} />
            {live.answer.card && <p className="small">Drawing the map and the evidence.</p>}
          </section>
        )}
        {!replay && live.phase === "interrupted" && (
          <section>
            <h2>The check stopped</h2>
            <p className="problem" role="alert">
              {live.problem}
            </p>
            <p>
              <button type="button" className="button" onClick={() => resume(live.answer)}>
                Go on with this check
              </button>
            </p>
          </section>
        )}
        {!replay && live.phase === "done" && !live.check && live.answer.result && (
          <section aria-live="polite">
            <StoppedCard result={live.answer.result} />
            <p>
              <button type="button" className="button" onClick={() => again(live.answer.text)}>
                Change the claim
              </button>
            </p>
            <Report key={live.answer.id} id={live.answer.id} />
          </section>
        )}
        {check && (
          <div className="reveal" data-open={step === "done"} aria-live="polite">
            {step === "done" ? <EvidenceCard check={check} images={images} /> : <Progress check={check} step={step} />}
            {step === "done" && check.id && <Report key={check.id} id={check.id} />}
          </div>
        )}
        <About />
        <footer className="small">
          <p>
            Code: Apache-2.0. Images: Copernicus Sentinel-2 and Landsat. All sources are listed{" "}
            <a href={`${REPOSITORY}/blob/main/docs/sources.md`}>on GitHub</a>.
          </p>
        </footer>
      </main>
    </div>
  );
}
