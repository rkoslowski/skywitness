import { useEffect, useState } from "react";
import * as api from "./api";
import { type Check, CLEAR_SHARE, longDay, type Pass, percent, viewer } from "./checks";

const at = (day: string) => Date.parse(day);

/** Every time a satellite passed over the place, and how much of the ground it saw. */
export function Timeline({ check }: { check: Check }) {
  const [passes, setPasses] = useState<Pass[] | null>(check.timeline);
  const [failed, setFailed] = useState(false);
  const [chosen, setChosen] = useState<number | null>(null);
  const { before, after } = check.card;

  useEffect(() => {
    setPasses(check.timeline);
    setFailed(false);
    setChosen(null);
    if (check.timeline) return;
    let current = true;
    api
      .timeline(check)
      .then((found) => current && setPasses(found))
      .catch(() => current && setFailed(true));
    return () => {
      current = false;
    };
  }, [check]);

  if (failed) return <p className="small">The list of all satellite passes could not be loaded.</p>;
  if (!passes) return <p className="small">Looking up all satellite passes.</p>;
  const first = passes[0];
  const last = passes.at(-1);
  if (!first || !last) return null;

  const place = (day: string) =>
    `${(100 * (at(day) - at(first.day))) / Math.max(1, at(last.day) - at(first.day))}%`;
  const used = passes.findIndex((pass) => pass.day === after.day);
  const index = chosen ?? Math.max(0, used);
  const pass = passes[index] ?? first;
  const clear = passes.filter((p) => p.visible_share >= CLEAR_SHARE).length;
  const role = { [before.day]: "the image from before", [after.day]: "the image from after" }[pass.day];
  return (
    <section className="timeline">
      <h3>All satellite passes</h3>
      <p>
        {clear} of {passes.length} were clear enough. The taller a line, the more of the ground was visible.
      </p>
      <div className="passes" aria-hidden="true">
        {passes.map((p, i) => (
          <span
            key={p.day}
            className={p.visible_share >= CLEAR_SHARE ? "pass pass-clear" : "pass"}
            data-chosen={i === index || undefined}
            style={{ left: place(p.day), height: `${Math.max(6, 100 * p.visible_share)}%` }}
          />
        ))}
        {[before, after].map((scene) => (
          <span key={scene.day} className="pass-used" style={{ left: place(scene.day) }} />
        ))}
      </div>
      <input
        type="range"
        min={0}
        max={passes.length - 1}
        value={index}
        aria-label="Choose a satellite pass"
        aria-valuetext={`${longDay(pass.day)}, ${percent(pass.visible_share)} visible`}
        onChange={(event) => setChosen(Number(event.target.value))}
      />
      <p>
        {longDay(pass.day)}: {percent(pass.visible_share)} visible{role && `, ${role}`}.{" "}
        <a href={viewer(check, pass.day)} target="_blank" rel="noreferrer">
          Open this image
        </a>
      </p>
    </section>
  );
}
