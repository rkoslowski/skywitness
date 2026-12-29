/** What a check looks like here. The saved ones are written by web/export.py and never change. */

export type Outcome = "supported" | "partly_checked" | "contradicted" | "cannot_tell" | "declined";

export type LonLat = [number, number];

export interface Scene {
  day: string;
  days?: string[]; // only if a whole region is put together from several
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
  place: { name: string; source: string; searched: Box };
  method: Record<string, string | number | boolean>;
  code_version: string;
  credits: string[];
}

/** west, south, east, north */
export type Box = [number, number, number, number];

export interface Result {
  outcome: Outcome;
  reason: string;
  text: string;
  tip?: string;
}

export interface Claim {
  type: "wildfire" | "water_loss" | "forest_loss";
  claimed: number | null;
  claimed_unit: "ha" | "percent";
  dried_up: boolean;
}

export interface Size {
  unit: "ha" | "percent";
  best: number;
  low: number;
  high: number;
}

export interface Pictures {
  corners: [LonLat, LonLat, LonLat, LonLat];
  size_px: [number, number];
  drawn_ha: number;
  middle: LonLat;
  /** the outline of the measured area */
  area: Box;
}

export interface Pass {
  day: string;
  visible_share: number;
}

/** A check with a measurement. */
export interface Check {
  id?: string; // only if this server has it
  mapless?: boolean; // measured before maps were saved, or an image server does not answer
  slug: string;
  folder: string;
  label: string;
  text: string;
  marked: string | null;
  origin: string;
  source: string | null;
  checked_on: string | null;
  result: Result;
  claim: Claim;
  size: Size;
  card: Card;
  pictures: Pictures;
  timeline: Pass[] | null;
}

const ORDER = ["pauls", "al-massira", "paggaio", "attabad", "arauco", "stimagka"];

type Saved = Omit<Check, "folder">;
const files = import.meta.glob<Saved>("./checks/*.json", { eager: true, import: "default" });
export const checks: Check[] = ORDER.flatMap((slug) => {
  const saved = files[`./checks/${slug}.json`];
  return saved ? { ...saved, folder: `${import.meta.env.BASE_URL}checks/${slug}` } : [];
});

export const picture = (check: Check, name: string) => `${check.folder}/${name}`;

/** Outside this share, a pass is too cloudy for a check. As in imagery/window.py. */
export const CLEAR_SHARE = 0.8;

export const percent = (share: number) => `${Math.floor(share * 100)}%`;

/** The second view of the images, in light that the eye cannot see. */
export const VIEWS: Record<Claim["type"], { name: string; meaning: string }> = {
  wildfire: {
    name: "Burn view",
    meaning: "Infrared light, which the eye cannot see. Burnt ground is red to brown, living plants are green.",
  },
  water_loss: {
    name: "Water view",
    meaning: "Infrared light, which the eye cannot see. Open water is dark blue, dry ground is pink to brown.",
  },
  forest_loss: {
    name: "Forest view",
    meaning: "Infrared light, which the eye cannot see. Closed forest is dark green, cleared ground is pink to brown.",
  },
};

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

/** The same place and day in the free image viewer of the Copernicus programme. It has no old
 * Landsat images, so those link to the entry of the image itself. */
export function viewer(check: Check, { day, links }: { day: string; links?: string[] }): string {
  if (links?.[0]?.includes("/landsat-")) return links[0];
  const [lng, lat] = check.pictures.middle;
  const query = new URLSearchParams({
    zoom: "12",
    lat: String(lat),
    lng: String(lng),
    themeId: "DEFAULT-THEME",
    datasetId: "S2_L2A_CDAS",
    fromTime: `${day}T00:00:00.000Z`,
    toTime: `${day}T23:59:59.999Z`,
    layerId: "1_TRUE_COLOR",
  });
  return `https://browser.dataspace.copernicus.eu/?${query}`;
}

/** The widest area that is searched for one change. Larger places are whole regions. */
export const WIDEST_KM = 80;

/** The longer side of a box: west, south, east, north in degrees. */
export function wide_km([west, south, east, north]: Box): number {
  const degree_km = 111.32;
  return degree_km * Math.max(north - south, (east - west) * Math.cos((((south + north) / 2) * Math.PI) / 180));
}
