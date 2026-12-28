import "maplibre-gl/dist/maplibre-gl.css";
import { type KeyboardEvent, type PointerEvent, useEffect, useRef, useState } from "react";
import { type Check, longDay } from "./checks";
import { Stage, type Step } from "./stage";

const STATUS: Partial<Record<Step, (check: Check) => string>> = {
  flying: (check) =>
    `Flying to ${check.card.place.source === "user" ? "the marked place" : check.card.place.name.split(",")[0]}`,
  before: (check) => `Before: ${longDay(check.card.before.day)}`,
  after: (check) => `After: ${longDay(check.card.after.day)}`,
  measured: () => "Measuring what changed",
};

interface Props {
  check: Check;
  step: Step;
  onStep: (step: Step) => void;
}

const calm = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

export function MapStage({ check, step, onStep }: Props) {
  const frame = useRef<HTMLDivElement>(null);
  const before = useRef<HTMLDivElement>(null);
  const after = useRef<HTMLDivElement>(null);
  const stage = useRef<Stage>(null);
  const [split, setSplit] = useState(1);
  const [broken, setBroken] = useState(false);

  useEffect(() => {
    if (!frame.current || !before.current || !after.current) return;
    try {
      stage.current = new Stage(frame.current, before.current, after.current, setSplit);
    } catch {
      setBroken(true); // no WebGL
      onStep("done");
    }
    return () => {
      stage.current?.destroy();
      stage.current = null;
    };
  }, [onStep]);

  useEffect(() => {
    stage.current?.show(check, onStep, calm()).catch(() => {
      setBroken(true);
      onStep("done");
    });
  }, [check, onStep]);

  const finish = () => step !== "done" && stage.current?.skip(check, onStep);

  const drag = (event: PointerEvent<HTMLDivElement>) => {
    if (!event.currentTarget.hasPointerCapture(event.pointerId) || !frame.current) return;
    const { left, width } = frame.current.getBoundingClientRect();
    stage.current?.setSplit((event.clientX - left) / width);
  };
  const press = (event: KeyboardEvent) => {
    const to = { ArrowLeft: split - 0.05, ArrowRight: split + 0.05, Home: 0, End: 1 }[event.key];
    if (to === undefined) return;
    event.preventDefault();
    stage.current?.setSplit(to);
  };

  const sliding = step === "after" || step === "measured" || step === "done";
  return (
    <div className="stage" ref={frame} data-step={step}>
      <div className="stage-map" ref={before} />
      <div className="stage-map stage-after" ref={after} />
      {broken && (
        <p className="stage-problem">
          The map could not be drawn in this browser. The evidence on this page is complete without it.
        </p>
      )}
      {!broken && sliding && (
        <>
          <p className="day day-before" hidden={split < 0.02}>
            <span>Before</span> {longDay(check.card.before.day)}
          </p>
          <p className="day day-after" hidden={split > 0.98}>
            <span>After</span> {longDay(check.card.after.day)}
          </p>
        </>
      )}
      {!broken && sliding && (
        <div
          className="divider"
          role="slider"
          tabIndex={0}
          aria-label="Compare the images from before and after"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={Math.round(split * 100)}
          aria-valuetext={`${Math.round(split * 100)}% before, ${Math.round(100 - split * 100)}% after`}
          onKeyDown={press}
          onPointerDown={(event) => {
            finish();
            event.currentTarget.setPointerCapture(event.pointerId);
          }}
          onPointerMove={drag}
        >
          <span className="divider-grip" aria-hidden="true">
            <svg viewBox="0 0 24 24" width="24" height="24">
              <path d="M9 6l-6 6 6 6M15 6l6 6-6 6" fill="none" stroke="currentColor" strokeWidth="2.4" />
            </svg>
          </span>
        </div>
      )}
      {!broken && step !== "done" && (
        <div className="status">
          <span role="status">{STATUS[step]?.(check)}</span>
          <button type="button" onClick={finish}>
            Skip
          </button>
        </div>
      )}
      <p className="map-credit">
        <a href="https://openfreemap.org">OpenFreeMap</a>{" "}
        <a href="https://www.openmaptiles.org/">© OpenMapTiles</a> Data from{" "}
        <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>.{" "}
        {check.card.credits[0]}
      </p>
    </div>
  );
}
