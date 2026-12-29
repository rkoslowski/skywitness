/** Talks to the Skywitness API, if this page was served by it. The demo is only files. */

import type { Box, Card, Check, Claim, Outcome, Pass, Pictures, Result, Size } from "./checks";

export const live = "live" in document.documentElement.dataset;

export interface Place {
  name: string;
  kind: string;
  bbox: Box;
}

export interface Question {
  claim: Claim & { place: string; start: string | null; end: string };
  places: Place[];
  problem: string | null;
}

export type Step = "finding images" | "measuring" | "deciding";

export interface Answer {
  id: string;
  status: "waiting" | "running" | "stopped" | "done";
  /** the verdict and the claim */
  title: string;
  text: string;
  marked: string | null;
  checked_on?: string;
  question?: Question;
  step?: Step;
  area?: Box;
  result?: Result;
  claim?: Claim;
  size?: Size;
  card?: Card;
}

/** One line of the history. */
export interface Past {
  id: string;
  status: Answer["status"];
  text: string;
  begun: string;
  outcome?: Outcome;
  picture: boolean;
}

export interface Confirmation {
  place?: number;
  bbox?: Box;
  search?: string;
  start?: string;
  end?: string;
}

async function ask<T>(path: string, body?: object): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, {
      method: body ? "POST" : "GET",
      headers: body ? { "Content-Type": "application/json" } : {},
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new Error("Skywitness does not answer. Is it still running on your computer?");
  }
  const answer = await response.json().catch(() => null);
  if (response.ok) return answer as T;
  const detail = answer?.detail;
  throw new Error(typeof detail === "string" ? detail : "Skywitness could not use this input.");
}

export const start = (text: string) => ask<Answer>("checks", { text });
/** What an article claims. Nothing of it is saved. */
export interface Article {
  title: string;
  published: string | null;
  /** `sentence` as it stands in the article, `claim` with one size only */
  claims: { sentence: string; claim: string }[];
}
export const article = (url: string) => ask<Article>("articles", { url });
export const past = (limit: number) => ask<Past[]>(`checks?limit=${limit}`);
/** The permanent address of a check. */
export const page = (id: string) => `check/${id}`;
export const look = (id: string) => ask<Answer>(`checks/${id}`);
export const confirm = (id: string, answer: Confirmation) => ask<Answer>(`checks/${id}/confirm`, answer);
export const resume = (id: string) => ask<Answer>(`checks/${id}/resume`, {});
export const report = (id: string, text: string) => ask<object>(`checks/${id}/reports`, { text });
export const timeline = (check: Check) => ask<Pass[]>(check.folder.replace(/map$/, "timeline"));

/** Without a map, the evidence is still complete, so show it for the searched area. */
function withoutMap(card: Card): Pictures {
  const [west, south, east, north] = card.place.searched;
  return {
    corners: [
      [west, north],
      [east, north],
      [east, south],
      [west, south],
    ],
    size_px: [1000, 1000],
    drawn_ha: 0,
    middle: [(west + east) / 2, (south + north) / 2],
    area: card.place.searched,
  };
}

/** Draws the map of a finished check. Undefined if nothing was measured. */
export async function finished(answer: Answer): Promise<Check | undefined> {
  const { id, text, marked, result, claim, size, card } = answer;
  if (!result || !claim || !size || !card) return undefined;
  const pictures = await ask<Pictures>(`checks/${id}/map`).catch(() => null);
  return {
    id,
    slug: id,
    folder: `checks/${id}/map`,
    label: "Your check",
    text,
    marked,
    origin: "You entered this claim.",
    source: null,
    checked_on: answer.checked_on ?? null,
    result,
    claim,
    size,
    card,
    pictures: pictures ?? withoutMap(card),
    mapless: !pictures,
    timeline: null,
  };
}
