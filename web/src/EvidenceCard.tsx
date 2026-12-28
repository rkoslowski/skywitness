import { type Check, longDay, OUTCOMES, type Scene, withLongDays } from "./checks";
import { Ruler } from "./Ruler";

const percent = (share: number) => `${Math.floor(share * 100)}%`;

/** The same place and day in the free image viewer of the Copernicus programme. */
function viewer(check: Check, scene: Scene): string {
  const [lng, lat] = check.pictures.middle;
  const query = new URLSearchParams({
    zoom: "12",
    lat: String(lat),
    lng: String(lng),
    themeId: "DEFAULT-THEME",
    datasetId: "S2_L2A_CDAS",
    fromTime: `${scene.day}T00:00:00.000Z`,
    toTime: `${scene.day}T23:59:59.999Z`,
    layerId: "1_TRUE_COLOR",
  });
  return `https://browser.dataspace.copernicus.eu/?${query}`;
}

function SceneRow({ name, check, scene }: { name: string; check: Check; scene: Scene }) {
  return (
    <tr>
      <th scope="row">{name}</th>
      <td>{longDay(scene.day)}</td>
      <td>{percent(scene.visible_share)} visible</td>
      <td>
        <a href={viewer(check, scene)} target="_blank" rel="noreferrer">
          Open image<span className="unseen"> from {longDay(scene.day)} in the Copernicus Browser</span>
        </a>
      </td>
    </tr>
  );
}

export function EvidenceCard({ check }: { check: Check }) {
  const { card } = check;
  const { outcome, confidence } = card.verdict;
  // The heading already says what the first sentence says.
  const explanation = withLongDays(card.explanation).replace(/^[^.]*\.\s*/, "");
  const scenes = [...card.before.links, ...card.between.flatMap((s) => s.links), ...card.after.links];
  return (
    <article className="card" aria-label="Evidence">
      <h2 className="verdict">{OUTCOMES[outcome]}</h2>
      {confidence && <p className="confidence">with {confidence} confidence</p>}
      <Ruler check={check} />
      <p>{explanation}</p>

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
          <dt>Checked</dt>
          <dd>
            {longDay(check.checked_on)}, code version {card.code_version}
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
    </article>
  );
}
