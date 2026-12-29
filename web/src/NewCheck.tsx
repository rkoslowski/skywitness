import { type FormEvent, useEffect, useRef, useState } from "react";
import type { Answer, Article, Confirmation, Step } from "./api";
import { ArticleForm } from "./ArticleForm";
import { type Box, checks, WIDEST_KM, wide_km } from "./checks";

/** The empty page: a claim to type, or one to pick. */
export function ClaimForm(props: {
  text: string;
  busy: boolean;
  problem?: string;
  article: Article | null;
  onArticle: (article: Article | null) => void;
  onStart: (text: string) => void;
}) {
  const [text, setText] = useState(props.text);
  const [picked, setPicked] = useState<{ sentence: string; claim: string } | null>(null);
  const box = useRef<HTMLTextAreaElement>(null);
  useEffect(() => setText(props.text), [props.text]);
  const submit = (event: FormEvent) => {
    event.preventDefault();
    props.onStart(text.trim());
  };
  return (
    <section className="new">
      <form onSubmit={submit}>
        <label htmlFor="claim">Which claim do you want to check?</label>
        <textarea
          id="claim"
          ref={box}
          rows={3}
          minLength={10}
          maxLength={1000}
          required
          placeholder="What changed, how much, where and when"
          value={text}
          readOnly={props.busy}
          onChange={(event) => setText(event.target.value)}
          onKeyDown={(event) => {
            if (event.key !== "Enter" || event.shiftKey) return;
            event.preventDefault();
            event.currentTarget.form?.requestSubmit();
          }}
        />
        {picked && text && (
          <p className="small" role="status">
            Add what the sentence leaves out: the place with its country, and the date with its year.
            {picked.claim !== picked.sentence && " The same size in a second unit was left out."}
          </p>
        )}
        {props.problem && (
          <p className="problem" role="alert">
            {props.problem}
          </p>
        )}
        <button className="button" type="submit" disabled={props.busy}>
          {props.busy ? "Reading the claim" : "Check this claim"}
        </button>
      </form>
      <ArticleForm
        article={props.article}
        busy={props.busy}
        onRead={props.onArticle}
        onPick={(found) => {
          setText(found.claim);
          setPicked(found);
          box.current?.focus();
          box.current?.scrollIntoView({ block: "center" });
        }}
      />
      <h2>Or start with one of these</h2>
      <ul className="examples">
        {checks.map((check) => (
          <li key={check.slug}>
            <button type="button" disabled={props.busy} onClick={() => props.onStart(check.text)}>
              {check.text}
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}

interface PlaceProps {
  answer: Answer;
  aiming: boolean;
  /** The area in the frame on the map, while the user aims. */
  aimed: Box | null;
  onAim: (aiming: boolean) => void;
  onPreview: (box: Box | null) => void;
  onConfirm: (given: Confirmation) => void;
}

/** Nothing is measured before the user says which place and which dates are meant. */
export function PlaceForm({ answer, aiming, aimed, onAim, onPreview, onConfirm }: PlaceProps) {
  const { claim, places, problem } = answer.question!;
  const [place, setPlace] = useState(0);
  const [start, setStart] = useState(claim.start ?? "");
  const [end, setEnd] = useState(claim.end);
  const [search, setSearch] = useState("");

  useEffect(() => {
    setPlace(0);
    onAim(places.length === 0);
  }, [places, onAim]);
  useEffect(() => {
    if (!aiming) onPreview(places[place]?.bbox ?? null);
  }, [aiming, place, places, onPreview]);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    const dates = { start, end };
    if (aiming) aimed && onConfirm({ bbox: aimed, ...dates });
    else onConfirm({ place, ...dates });
  };
  return (
    <section className="place">
      <h2>Which place is meant?</h2>
      {problem && (
        <p className="problem" role="alert">
          {problem}
        </p>
      )}
      <form onSubmit={submit}>
        <fieldset>
          <legend>The claim says “{claim.place}”. Nothing is measured before you choose.</legend>
          {places.map((found, index) => {
            const [name, ...rest] = found.name.split(", ");
            return (
              <label key={`${found.name} ${found.bbox}`} className="choice">
                <input
                  type="radio"
                  name="place"
                  checked={!aiming && index === place}
                  onChange={() => {
                    onAim(false);
                    setPlace(index);
                  }}
                />
                <span>
                  {name} <small>{[found.kind.replaceAll("_", " "), ...rest].join(", ")}</small>
                  {wide_km(found.bbox) > WIDEST_KM && (
                    <small>The whole region: all fires inside its border are added up. This takes several minutes.</small>
                  )}
                </span>
              </label>
            );
          })}
          <label className="choice">
            <input type="radio" name="place" checked={aiming} onChange={() => onAim(true)} />
            <span>
              An area I mark <small>move the map until the area lies in the frame</small>
            </span>
          </label>
        </fieldset>
        <div className="dates">
          <label>
            Changed from
            <input type="date" required min={claim.type === "forest_loss" ? "2017-01-01" : "1985-01-01"} value={start} onChange={(e) => setStart(e.target.value)} />
          </label>
          <label>
            until
            <input type="date" required min={start} value={end} onChange={(e) => setEnd(e.target.value)} />
          </label>
        </div>
        {!claim.start && <p className="small">The claim does not say when the change began, so add the first day.</p>}
        <button className="button" type="submit" disabled={aiming && !aimed}>
          {aiming ? "Measure the marked area" : "Measure this place"}
        </button>
      </form>
      <form
        className="search"
        onSubmit={(event) => {
          event.preventDefault();
          onConfirm({ search: search.trim() });
        }}
      >
        <label htmlFor="search">Not in the list? Search another name</label>
        <input id="search" required minLength={2} value={search} onChange={(e) => setSearch(e.target.value)} />
        <button type="submit">Search</button>
      </form>
    </section>
  );
}

const STEPS: [Step, string][] = [
  ["finding images", "Finding clear images from before and after"],
  ["measuring", "Measuring what changed"],
  ["deciding", "Comparing the claim with the measurement"],
];

/** What the program is doing right now. */
export function Working({ step }: { step: Step | undefined }) {
  const now = STEPS.findIndex(([name]) => name === step);
  return (
    <section className="working" role="status">
      <h2>{STEPS[Math.max(0, now)]![1]}</h2>
      <ol>
        {STEPS.map(([name, text], index) => (
          <li key={name} data-state={index < now ? "done" : index === Math.max(0, now) ? "now" : "next"}>
            {text}
          </li>
        ))}
      </ol>
      <p className="small">The images are read straight from the satellite archive. This can take a few minutes.</p>
    </section>
  );
}
