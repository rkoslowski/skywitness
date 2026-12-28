/** The saved checks. They are written by web/export.py and never change here. */

export type Outcome = "supported" | "partly_checked" | "contradicted" | "cannot_tell" | "declined";
export type LonLat = [number, number];

export interface Scene {
  day: string;
  ids: string[];
  links: string[];
  visible_share: number;
}

export interface Card {
  verdict: { outcome: Outcome; reason: string; confidence: string | null };
  explanation: string;
  claimed: string | null;
  measured: string;
  range: [string, string];
  what_is_measured: string;
  limit: string;
  visible_share: number;
  resolution_m: number;
  before: Scene;
  after: Scene;
  between: Scene[];
  first_look: { after: Scene } | null;
  place: { name: string; source: string; searched: [number, number, number, number] };
  method: Record<string, string | number | boolean>;
  code_version: string;
  credits: string[];
}

export interface Check {
  slug: string;
  label: string;
  text: string;
  marked: string;
  origin: string;
  source: string | null;
  checked_on: string;
  result: { outcome: Outcome; reason: string; text: string };
  claim: { type: string; claimed: number | null; claimed_unit: "ha" | "percent"; dried_up: boolean };
  size: { unit: "ha" | "percent"; best: number; low: number; high: number };
  card: Card;
  pictures: {
    corners: [LonLat, LonLat, LonLat, LonLat];
    size_px: [number, number];
    drawn_ha: number;
    middle: LonLat;
    /** west, south, east, north of the measured area */
    area: [number, number, number, number];
  };
}

const ORDER = ["pauls", "al-massira", "keratea", "attabad", "arauco", "stimagka"];

const files = import.meta.glob<Check>("./checks/*.json", { eager: true, import: "default" });
export const checks: Check[] = ORDER.flatMap(
  (slug) => files[`./checks/${slug}.json`] ?? [],
);

export const picture = (check: Check, name: string) =>
  `${import.meta.env.BASE_URL}checks/${check.slug}/${name}`;

export const OUTCOMES: Record<Outcome, string> = {
  supported: "Supported",
  partly_checked: "Partly checked",
  contradicted: "Contradicted",
  cannot_tell: "Cannot tell",
  declined: "Declined",
};

/** "2025-06-28" becomes "28 June 2025". */
export const longDay = (day: string) =>
  new Date(`${day}T00:00:00Z`).toLocaleDateString("en-GB", {
    day: "numeric",
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  });

export const withLongDays = (text: string) => text.replace(/\d{4}-\d{2}-\d{2}/g, longDay);
