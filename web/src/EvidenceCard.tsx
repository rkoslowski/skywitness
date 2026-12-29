import { type Check, longDay, OUTCOMES, percent, type Result, type Scene, viewer, withLongDays } from "./checks";
import { Ruler } from "./Ruler";
import { PrintedImages, Share } from "./Share";
import { Sign } from "./Sign";
import { Timeline } from "./Timeline";

function SceneRow({ name, check, scene }: { name: string; check: Check; scene: Scene }) {
  return (
    <tr>
      <th scope="row">{name}</th>
      <td>{(scene.days ?? [scene.day]).map(longDay).join(", ")}</td>
      <td>{percent(scene.visible_share)} visible</td>
      <td>
        <a href={viewer(check, scene)} target="_blank" rel="noreferrer">
          Open image<span className="unseen"> from {longDay(scene.day)}</span>
        </a>
      </td>
    </tr>
  );
}

function Tip({ text }: { text: string }) {
  return (
    <p className="tip">
      <strong>What you can try.</strong> {text}
    </p>
  );
}

/** For a claim that was not measured. */
export function StoppedCard({ result }: { result: Result }) {
  return (
    <article className="card" aria-label="Result">
      <h2 className="verdict">
        <Sign outcome={result.outcome} />
        {OUTCOMES[result.outcome]}
      </h2>
      <p>{withLongDays(result.text)}</p>
      {result.tip && <Tip text={result.tip} />}
    </article>
  );
}

export function EvidenceCard({ check, images }: { check: Check; images: string[] }) {
  const { card } = check;
  const { outcome, confidence } = card.verdict;
  // The heading already says what the first sentence says.
  const explanation = withLongDays(card.explanation).replace(/^[^.]*\.\s*/, "");
  const scenes = [...card.before.links, ...card.between.flatMap((s) => s.links), ...card.after.links];
  return (
    <article className="card" aria-label="Evidence">
      <h2 className="verdict">
        <Sign outcome={outcome} />
        {OUTCOMES[outcome]}
      </h2>
      {confidence && <p className="confidence">with {confidence} confidence</p>}
      <Ruler check={check} />
      <PrintedImages check={check} images={images} />
      <p>{explanation}</p>
      {check.result.tip && <Tip text={check.result.tip} />}

      <table className="scenes">
        <caption>The satellite images</caption>
        <tbody>
          <SceneRow name="Before" check={check} scene={card.before} />
          {card.between.map((scene) => (
            <SceneRow key={scene.day} name="Between" check={check} scene={scene} />
          ))}
          {card.first_look && (
            <SceneRow name="First look" check={check} scene={card.first_look.after} />
          )}
          <SceneRow name="After" check={check} scene={card.after} />
        </tbody>
      </table>
      <p className="small">
        One pixel covers {card.resolution_m} by {card.resolution_m} metres in the measurement.{" "}
        {percent(card.visible_share)} of the searched area is visible in both images.
        {card.first_look && " The first look was not enough to decide, so a newer image was used too."}
      </p>

      <Timeline check={check} />

      <h3>What this does not show</h3>
      <p>
        {card.limit} {card.what_is_measured}
        {check.claim.type === "water_loss" &&
          " The coloured area on the map is water that is gone. The measured number also counts new water elsewhere, so it can be smaller."}
      </p>

      <details>
        <summary>Repeat this check</summary>
        <dl className="facts">
          <dt>Place</dt>
          <dd>{card.place.source === "user" ? "Marked on the map by hand" : card.place.name}</dd>
          <dt>Searched area</dt>
          <dd>{card.place.searched.map((v) => v.toFixed(3)).join(", ")} (west, south, east, north)</dd>
          <dt>Method</dt>
          <dd>
            {Object.entries(card.method)
              .map(([key, value]) => (key === "name" ? value : `${key.replaceAll("_", " ")} ${value}`))
              .join(", ")}
          </dd>
          <dt>{check.checked_on ? "Checked" : "Program"}</dt>
          <dd>
            {check.checked_on && `${longDay(check.checked_on)}, `}code version {card.code_version}
          </dd>
          <dt>Scenes</dt>
          <dd>
            <ul>
              {scenes.map((link) => (
                <li key={link}>
                  <a href={link}>{link.split("/").at(-1)}</a>
                </li>
              ))}
            </ul>
          </dd>
        </dl>
      </details>
      <p className="small">{card.credits.join(". ")}.</p>
      <Share check={check} />
    </article>
  );
}
