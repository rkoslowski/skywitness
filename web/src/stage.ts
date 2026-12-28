import { type CanvasSource, Map as WebMap, Marker, setWorkerUrl } from "maplibre-gl";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url";
import { type Check, type LonLat, picture } from "./checks";
import { mapStyle } from "./mapStyle";

/**
 * Two maps on top of each other that always show the same view. The lower one has the image from
 * before, the upper one the image from after. The upper one is cut off at the divider.
 */

export type Step = "flying" | "before" | "after" | "measured" | "done";

setWorkerUrl(workerUrl);

const HOME: LonLat = [12, 30];
const FIRST_NAME = "towns"; // pictures go below the names of towns
const EARTH_M = 6_378_137;

const pause = (ms: number) => new Promise<void>((done) => setTimeout(done, ms));
const smooth = (t: number) => (t < 0.5 ? 4 * t ** 3 : 1 - (-2 * t + 2) ** 3 / 2);

/** A circle that covers exactly this many hectares. */
export function ring(middle: LonLat, hectares: number): LonLat[] {
  const radius_m = Math.sqrt((hectares * 10_000) / Math.PI);
  const [lon, lat] = middle;
  const north = (radius_m / EARTH_M) * (180 / Math.PI);
  const east = north / Math.cos((lat * Math.PI) / 180);
  return Array.from({ length: 121 }, (_, i): LonLat => {
    const angle = (i / 120) * 2 * Math.PI;
    return [lon + east * Math.sin(angle), lat + north * Math.cos(angle)];
  });
}

/** What the map shows at the end: west and south, then east and north. */
function view(check: Check): [LonLat, LonLat] {
  const { area, middle, corners } = check.pictures;
  // For a lake, the water that is still there matters as much as the water that is gone.
  if (check.claim.type === "water_loss") return [corners[3], corners[1]];
  let [west, south, east, north] = area;
  const claimed = claimedHectares(check);
  for (const [lon, lat] of claimed ? ring(middle, claimed) : []) {
    west = Math.min(west, lon);
    east = Math.max(east, lon);
    south = Math.min(south, lat);
    north = Math.max(north, lat);
  }
  return [
    [west, south],
    [east, north],
  ];
}

export const claimedHectares = (check: Check) =>
  check.claim.claimed_unit === "ha" ? check.claim.claimed : null;

async function load(url: string): Promise<HTMLImageElement> {
  const image = new Image();
  image.src = url;
  await image.decode();
  return image;
}

function chip(text: string, kind: "claimed" | "measured"): HTMLElement {
  const element = document.createElement("div");
  element.className = `chip chip-${kind}`;
  element.textContent = text;
  return element;
}

export class Stage {
  private before: WebMap;
  private after: WebMap;
  private ready: Promise<unknown>;
  private drawn: Promise<unknown>;
  private run = 0;
  private split = 1;
  private markers: Marker[] = [];
  private shown: Check | null = null; // once its opening sequence is over
  private resized: ResizeObserver;

  constructor(
    private frame: HTMLElement,
    before: HTMLElement,
    after: HTMLElement,
    private onSplit: (split: number) => void,
  ) {
    const options = {
      style: mapStyle,
      center: HOME,
      // The globe fits into small windows too.
      zoom: Math.min(1.4, Math.log2(Math.min(frame.clientWidth, frame.clientHeight) / 165)),
      attributionControl: false as const,
      dragRotate: false,
      pitchWithRotate: false,
      maxZoom: 15,
      fadeDuration: 0,
    };
    this.before = new WebMap({ ...options, container: before });
    this.after = new WebMap({ ...options, container: after });
    this.keepTogether();
    for (const map of this.maps) {
      map.touchZoomRotate.disableRotation();
      map.keyboard.disableRotation();
    }
    this.ready = Promise.all(this.maps.map((map) => map.once("style.load")));
    this.drawn = this.before.once("idle");
    this.resized = this.frameAgainWhenTurned();
    this.setSplit(1);
  }

  private get maps() {
    return [this.before, this.after];
  }

  private keepTogether() {
    let copying = false;
    const copy = (from: WebMap, to: WebMap) => () => {
      if (copying) return;
      copying = true;
      to.jumpTo({ center: from.getCenter(), zoom: from.getZoom() });
      copying = false;
    };
    this.before.on("move", copy(this.before, this.after));
    this.after.on("move", copy(this.after, this.before));
  }

  /** Someone turned the phone or changed the window: show the whole change again. */
  private frameAgainWhenTurned() {
    const size = () => `${this.frame.clientWidth} ${this.frame.clientHeight}`;
    let last = size();
    let timer = 0;
    const observer = new ResizeObserver(() => {
      if (size() === last) return;
      last = size();
      clearTimeout(timer);
      timer = window.setTimeout(() => {
        if (!this.shown || !this.frame.isConnected) return;
        for (const map of this.maps) map.resize();
        const camera = this.before.cameraForBounds(view(this.shown), { padding: this.padding(this.shown) });
        if (camera) this.before.jumpTo(camera);
        this.setSplit(this.restingSplit(this.shown));
      }, 200);
    });
    observer.observe(this.frame);
    return observer;
  }

  /** 0 shows only the image from after, 1 only the one from before. */
  setSplit(split: number) {
    this.split = Math.max(0, Math.min(1, split));
    this.frame.style.setProperty("--split", String(this.split));
    this.onSplit(this.split);
  }

  destroy() {
    this.run += 1;
    this.shown = null;
    this.resized.disconnect();
    for (const map of this.maps) map.remove();
  }

  /** Stop the opening sequence and show its end. */
  skip(check: Check, onStep: (step: Step) => void) {
    void this.show(check, onStep, true);
  }

  async show(check: Check, onStep: (step: Step) => void, instantly: boolean) {
    const run = ++this.run;
    const stale = () => run !== this.run;
    for (const map of this.maps) map.stop();
    this.shown = null;
    onStep("flying");

    await this.ready;
    if (stale()) return;
    this.clear();
    const files = Promise.all(["before.webp", "after.webp", "measured.png"].map((n) => load(picture(check, n))));
    files.catch(() => undefined); // awaited below, after the flight
    this.setSplit(1);

    const camera = this.before.cameraForBounds(view(check), { padding: this.padding(check) });
    if (!instantly) await Promise.race([this.drawn, pause(4000)]); // so that nobody sees an empty globe
    if (stale()) return;
    if (camera && instantly) this.before.jumpTo(camera);
    else if (camera) {
      const arrived = this.before.once("moveend");
      this.before.flyTo({ ...camera, duration: 5200, curve: 1.5, essential: true });
      await arrived;
    }
    const [, , mask] = await files;
    if (stale() || !mask) return;

    const canvas = this.addPictures(check, mask);
    const fade = (map: WebMap) => {
      map.setPaintProperty("photo", "raster-opacity-transition", { duration: instantly ? 0 : 900 });
      map.setPaintProperty("photo", "raster-opacity", 1);
    };
    fade(this.before);
    onStep("before");
    if (!instantly) await pause(1300);
    if (stale()) return;

    fade(this.after);
    onStep("after");
    if (!instantly) {
      await this.animate(1500, stale, (t) => this.setSplit(1 - 0.72 * t));
      await pause(300);
    }
    if (stale()) return;

    // The area appears from north to south, the way the satellite passes over it.
    onStep("measured");
    const paint = canvas.getContext("2d");
    const fill = (t: number) => {
      paint?.clearRect(0, 0, canvas.width, canvas.height);
      const rows = Math.round(canvas.height * t);
      if (rows) paint?.drawImage(mask, 0, 0, canvas.width, rows, 0, 0, canvas.width, rows);
    };
    const source = this.after.getSource<CanvasSource>("measured");
    source?.play();
    if (!instantly) await this.animate(1400, stale, fill);
    if (stale()) return;
    fill(1);
    this.addRing(check);
    const rest = this.restingSplit(check);
    if (instantly) this.setSplit(rest);
    else {
      await pause(400);
      const from = this.split;
      await this.animate(700, stale, (t) => this.setSplit(from + (rest - from) * t));
    }
    if (stale()) return;
    source?.pause();
    this.shown = check;
    onStep("done");
  }

  /** Just left of everything that changed, so that the first view shows all of it. */
  private restingSplit(check: Check): number {
    const { area, middle } = check.pictures;
    const claimed = claimedHectares(check);
    const west = Math.min(area[0], ...(claimed ? ring(middle, claimed).map(([lon]) => lon) : []));
    const left = this.before.project([west, middle[1]]).x / this.frame.clientWidth;
    return Math.max(0.14, Math.min(0.6, left - 0.03));
  }

  private padding(check: Check) {
    const { clientWidth: width, clientHeight: height } = this.frame;
    if (check.claim.type === "water_loss") return Math.round(Math.min(width, height) * 0.02);
    return {
      top: Math.max(84, Math.round(height * 0.16)), // below the dates
      bottom: Math.max(56, Math.round(height * 0.14)), // above the credits
      left: Math.round(width * 0.2), // room for the image from before
      right: Math.round(width * 0.08),
    };
  }

  private animate(ms: number, stale: () => boolean, draw: (t: number) => void) {
    return new Promise<void>((done) => {
      const start = performance.now();
      const frame = (now: number) => {
        if (stale()) return done();
        const t = Math.min(1, (now - start) / ms);
        draw(smooth(t));
        if (t < 1) requestAnimationFrame(frame);
        else done();
      };
      requestAnimationFrame(frame);
    });
  }

  private clear() {
    for (const marker of this.markers) marker.remove();
    this.markers = [];
    for (const map of this.maps) {
      for (const layer of ["ring", "ring-edge", "measured", "photo"]) {
        if (map.getLayer(layer)) map.removeLayer(layer);
      }
      for (const source of ["ring", "measured", "photo"]) {
        if (map.getSource(source)) map.removeSource(source);
      }
    }
  }

  private addPictures(check: Check, mask: HTMLImageElement): HTMLCanvasElement {
    const coordinates = check.pictures.corners;
    for (const [map, name] of [
      [this.before, "before.webp"],
      [this.after, "after.webp"],
    ] as const) {
      map.addSource("photo", { type: "image", url: picture(check, name), coordinates });
      map.addLayer(
        {
          id: "photo",
          type: "raster",
          source: "photo",
          paint: { "raster-opacity": 0 },
        },
        FIRST_NAME,
      );
    }
    const canvas = document.createElement("canvas");
    canvas.width = mask.naturalWidth;
    canvas.height = mask.naturalHeight;
    this.after.addSource("measured", { type: "canvas", canvas, coordinates, animate: true });
    this.after.addLayer(
      { id: "measured", type: "raster", source: "measured", paint: { "raster-fade-duration": 0 } },
      FIRST_NAME,
    );
    return canvas;
  }

  private addRing(check: Check) {
    const { middle, area } = check.pictures;
    const [, south] = area;
    this.markers.push(
      new Marker({ element: chip(`Measured ${check.card.measured}`, "measured"), anchor: "top", offset: [0, 8] })
        .setLngLat([middle[0], south])
        .addTo(this.after),
    );
    const claimed = claimedHectares(check);
    if (!claimed) return;
    const circle = ring(middle, claimed);
    for (const map of this.maps) {
      map.addSource("ring", {
        type: "geojson",
        data: { type: "Feature", properties: {}, geometry: { type: "LineString", coordinates: circle } },
      });
      map.addLayer({
        id: "ring-edge",
        type: "line",
        source: "ring",
        paint: { "line-color": "#1D2657", "line-width": 7, "line-opacity": 0.55 },
      });
      map.addLayer({
        id: "ring",
        type: "line",
        source: "ring",
        paint: { "line-color": "#FFD91A", "line-width": 3.5 },
      });
      this.markers.push(
        new Marker({ element: chip(`Claimed ${check.card.claimed}`, "claimed"), anchor: "bottom", offset: [0, -8] })
          .setLngLat(circle[0]!)
          .addTo(map),
      );
    }
  }
}

