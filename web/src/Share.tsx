import { useEffect, useState } from "react";
import * as api from "./api";
import { type Check, longDay, OUTCOMES, percent, picture } from "./checks";

const ONLY_HERE = ["localhost", "127.0.0.1", "[::1]"].includes(location.hostname);

const address = (check: Check) =>
  new URL(check.id ? api.page(check.id) : `./#${check.slug}`, document.baseURI).href;

/** What an article has to say about the check, so that readers can follow it. */
function source(check: Check): string {
  const { card, checked_on } = check;
  return [
    `Claim: “${check.text}” Result: ${OUTCOMES[card.verdict.outcome].toLowerCase()}.`,
    `Satellite check with Skywitness${checked_on ? `, ${longDay(checked_on)}` : ""}.`,
    `Images from ${longDay(card.before.day)} and ${longDay(card.after.day)}, ${card.resolution_m} m resolution, ${percent(card.visible_share)} visible.`,
    `${card.credits.join(". ")}.`,
    address(check),
  ].join(" ");
}

/** Take the result along: a text with all sources, a picture, and a PDF from the print view. */
export function Share({ check }: { check: Check }) {
  const [copied, setCopied] = useState("");
  const text = source(check);
  const copy = () =>
    navigator.clipboard.writeText(text).then(
      () => setCopied("Copied"),
      () => setCopied("Your browser did not allow it. Select the text and copy it by hand."),
    );
  return (
    <section className="share">
      <h3>Use this result</h3>
      <p>Name the sources when you publish it. This text has all of them:</p>
      <p className="source">{text}</p>
      {ONLY_HERE && (
        <p className="small">The address in it works only on this computer, so leave it out when you publish.</p>
      )}
      <p className="actions">
        <button type="button" className="button" onClick={copy}>
          Copy this text
        </button>
        {check.id && !check.mapless && (
          <a className="button" href={`checks/${check.id}/card.jpg`} download={`skywitness-${check.id.slice(0, 8)}.jpg`}>
            Save as image
          </a>
        )}
        <button type="button" className="button" onClick={() => window.print()}>
          Print or save as PDF
        </button>
      </p>
      <p className="small" role="status">
        {copied}
      </p>
    </section>
  );
}

const PRINTED_PX = [1000, 800] as const;

async function load(address: string): Promise<HTMLImageElement> {
  const image = new Image();
  image.src = address;
  await image.decode();
  return image;
}

/** The measured area with some ground around it. Cut out, or a PDF would hold all of the large images. */
async function cut(check: Check, names: string[]): Promise<string> {
  const { corners, size_px, area } = check.pictures;
  const [[west, north], , [east, south]] = corners;
  const [across, down] = size_px;
  const [width, height] = PRINTED_PX;
  const shape = width / height;
  const [x1, x2] = [area[0], area[2]].map((lon) => ((lon - west) / (east - west)) * across) as [number, number];
  const [y1, y2] = [area[3], area[1]].map((lat) => ((north - lat) / (north - south)) * down) as [number, number];
  const wide = Math.min(Math.max(1.35 * (x2 - x1), 1.35 * (y2 - y1) * shape, 300), across, down * shape);
  const tall = wide / shape;
  const left = Math.min(Math.max(0, (x1 + x2 - wide) / 2), across - wide);
  const top = Math.min(Math.max(0, (y1 + y2 - tall) / 2), down - tall);
  const canvas = Object.assign(document.createElement("canvas"), { width, height });
  const paper = canvas.getContext("2d")!;
  paper.imageSmoothingQuality = "high";
  for (const image of await Promise.all(names.map((name) => load(picture(check, name)))))
    paper.drawImage(image, left, top, wide, tall, 0, 0, width, height);
  return canvas.toDataURL("image/jpeg", 0.88);
}

/** Made as soon as a check is open, because printing does not wait for them. */
export function useCutImages(check: Check | null): string[] {
  const [images, setImages] = useState<string[]>([]);
  useEffect(() => {
    let current = true;
    setImages([]);
    if (!check) return;
    Promise.all([cut(check, ["before.webp"]), cut(check, ["after.webp", "measured.png"])]).then(
      (cuts) => current && setImages(cuts),
      () => undefined, // the card is complete without them
    );
    return () => {
      current = false;
    };
  }, [check]);
  return images;
}

/** Only on paper, where the map cannot be drawn. */
export function PrintedImages({ check, images }: { check: Check; images: string[] }) {
  const { before, after } = check.card;
  return (
    <div className="printed">
      {images.map((image, i) => (
        <figure key={i}>
          <img src={image} alt="" />
          <figcaption>
            {i === 0 ? `Before, ${longDay(before.day)}` : `After, ${longDay(after.day)}, measured area in colour`}
          </figcaption>
        </figure>
      ))}
    </div>
  );
}
