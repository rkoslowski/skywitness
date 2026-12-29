import type { StyleSpecification } from "maplibre-gl";

export const dark = window.matchMedia("(prefers-color-scheme: dark)");

const LIGHT = {
  land: "#DFE6DA",
  wood: "#C9D6C3",
  ice: "#F6F9FA",
  water: "#A9C8DB",
  road: "#FFFFFF",
  border: "#7C84A8",
  name: "#1D2657",
  halo: "rgba(241, 244, 240, 0.85)",
};
const DARK: typeof LIGHT = {
  land: "#262F57",
  wood: "#2A3B57",
  ice: "#4A5480",
  water: "#141A3D",
  road: "#465080",
  border: "#8C95BD",
  name: "#E6EAF5",
  halo: "rgba(18, 24, 58, 0.85)",
};

/** A quiet map in the colours of the page. The streets and names come from OpenFreeMap. */
export const mapStyle = (): StyleSpecification => {
  const ink = dark.matches ? DARK : LIGHT;
  return {
  version: 8,
  projection: { type: "globe" },
  sky: { "atmosphere-blend": ["interpolate", ["linear"], ["zoom"], 0, 0.9, 5, 0.6, 7, 0] },
  glyphs: "https://tiles.openfreemap.org/fonts/{fontstack}/{range}.pbf",
  sources: { streets: { type: "vector", url: "https://tiles.openfreemap.org/planet" } },
  layers: [
    { id: "land", type: "background", paint: { "background-color": ink.land } },
    {
      id: "wood",
      type: "fill",
      source: "streets",
      "source-layer": "landcover",
      filter: ["==", ["get", "class"], "wood"],
      paint: { "fill-color": ink.wood, "fill-opacity": 0.7 },
    },
    {
      id: "ice",
      type: "fill",
      source: "streets",
      "source-layer": "landcover",
      filter: ["==", ["get", "class"], "ice"],
      paint: { "fill-color": ink.ice },
    },
    {
      id: "water",
      type: "fill",
      source: "streets",
      "source-layer": "water",
      paint: { "fill-color": ink.water },
    },
    {
      id: "rivers",
      type: "line",
      source: "streets",
      "source-layer": "waterway",
      minzoom: 8,
      paint: { "line-color": ink.water, "line-width": 1.2 },
    },
    {
      id: "roads",
      type: "line",
      source: "streets",
      "source-layer": "transportation",
      minzoom: 7,
      filter: ["in", ["get", "class"], ["literal", ["motorway", "trunk", "primary", "secondary"]]],
      paint: {
        "line-color": ink.road,
        "line-width": ["interpolate", ["linear"], ["zoom"], 7, 0.6, 12, 2.4],
      },
    },
    {
      id: "borders",
      type: "line",
      source: "streets",
      "source-layer": "boundary",
      filter: ["all", ["==", ["get", "admin_level"], 2], ["!=", ["get", "maritime"], 1]],
      paint: { "line-color": ink.border, "line-width": 0.9 },
    },
    {
      id: "towns",
      type: "symbol",
      source: "streets",
      "source-layer": "place",
      minzoom: 5,
      filter: ["in", ["get", "class"], ["literal", ["city", "town", "village"]]],
      layout: {
        "text-field": ["coalesce", ["get", "name:en"], ["get", "name:latin"], ["get", "name"]],
        "text-font": ["Noto Sans Regular"],
        "text-size": ["match", ["get", "class"], "city", 15, "town", 13, 12],
        "text-padding": 14,
      },
      paint: {
        "text-color": ink.name,
        "text-halo-color": ink.halo,
        "text-halo-width": 1.5,
      },
    },
    {
      id: "countries",
      type: "symbol",
      source: "streets",
      "source-layer": "place",
      maxzoom: 7,
      filter: ["==", ["get", "class"], "country"],
      layout: {
        "text-field": ["coalesce", ["get", "name:en"], ["get", "name:latin"], ["get", "name"]],
        "text-font": ["Noto Sans Regular"],
        "text-size": 13,
      },
      paint: { "text-color": ink.name, "text-halo-color": ink.halo, "text-halo-width": 1.4 },
    },
  ],
  };
};
