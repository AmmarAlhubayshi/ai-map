// Dark "Earth from space" map style for District Intelligence.
// Detail is layered by zoom so the globe stays calm and reveals more as you dive in:
//   z0-4  satellite globe, atmosphere, country borders and names
//   z4-9  regions, cities, motorways
//   z9-13 every road, suburbs and neighbourhoods
//   z13+  3D buildings (the "city copy") coloured by height
//   z15+  evidence points from the assessment (added by app.js)
// Pure data: no DOM access, so it is unit-tested in node.

export const OFM_TILEJSON = "https://tiles.openfreemap.org/planet";
export const OFM_GLYPHS = "https://tiles.openfreemap.org/fonts/{fontstack}/{range}.pbf";
export const TERRAIN_TILES = "https://elevation-tiles-prod.s3.amazonaws.com/terrarium/{z}/{x}/{y}.png";
export const EOX_YEARS = [2017, 2018, 2019, 2020, 2021, 2022, 2023, 2024, 2025];
export const EOX_LATEST = EOX_YEARS[EOX_YEARS.length - 1];
export const EOX_ATTRIBUTION =
  'Sentinel-2 cloudless by <a href="https://s2maps.eu" target="_blank" rel="noopener">EOX IT Services GmbH</a> '
  + "(CC BY-NC-SA 4.0, non-commercial), contains modified Copernicus Sentinel data";

export const DETAIL_LEVELS = [
  { min: 0, id: "planet", label: "الكوكب" },
  { min: 4, id: "region", label: "الدول والأقاليم" },
  { min: 9, id: "city", label: "المدينة" },
  { min: 13, id: "district", label: "الحي ثلاثي الأبعاد" },
  { min: 16, id: "street", label: "الشارع والمبنى" },
];

export function detailLevel(zoom) {
  if (!Number.isFinite(zoom)) throw new Error("zoom must be a number");
  return DETAIL_LEVELS.filter((l) => zoom >= l.min).at(-1);
}

export function eoxTiles(year) {
  if (!EOX_YEARS.includes(year)) throw new Error(`no EOX cloudless mosaic for ${year}`);
  return `https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless-${year}_3857/default/g/{z}/{y}/{x}.jpg`;
}

// One raster source per year: switching years swaps a layer's source instead of calling
// setTiles, which aborts in-flight tile requests and surfaces unhandled AbortErrors.
export const satelliteSourceId = (year) => `sat-${year}`;
export function satelliteSource(year) {
  return { type: "raster", tiles: [eoxTiles(year)], tileSize: 256, maxzoom: 15, attribution: EOX_ATTRIBUTION };
}

const NAME = ["coalesce", ["get", "name:ar"], ["get", "name"]];
const FONT = ["Noto Sans Regular"];
const HALO = { "text-color": "#e8eef8", "text-halo-color": "rgba(4,8,20,0.9)", "text-halo-width": 1.4 };

export const VISUAL_THEMES = {
  realistic: {
    id: "realistic",
    name: "واقعي استخباراتي (Realistic GEOINT)",
    description: "صور أقمار صناعية واقعية من كوبرنيكوس مع مبانٍ ثلاثية الأبعاد وظلال ليلية هادئة.",
    spaceBg: "#050913",
    sky: {
      "sky-color": "#02040c",
      "horizon-color": "#1d4f9a",
      "fog-color": "#08122a",
      "sky-horizon-blend": 0.6,
      "horizon-fog-blend": 0.4,
      "fog-ground-blend": 0.8,
      "atmosphere-blend": ["interpolate", ["linear"], ["zoom"], 0, 1, 5, 1, 8, 0],
    },
    satellitePaint: {
      "raster-brightness-max": ["interpolate", ["linear"], ["zoom"], 0, 0.95, 12, 0.7, 16, 0.55],
      "raster-saturation": -0.15,
      "raster-contrast": 0.1,
      "raster-fade-duration": 250,
    },
    waterColor: "#0a1a3a",
    waterOpacity: ["interpolate", ["linear"], ["zoom"], 9, 0, 12, 0.55],
    parkColor: "#1f8a5b",
    parkOpacity: 0.18,
    boundaryColor: "#7fb0ff",
    roads: {
      minor: "#6d7f9e",
      secondary: "#9fb3d4",
      primary: "#ffd28a",
      motorway: "#ffb35c",
    },
    buildings: {
      color: ["interpolate", ["linear"], ["coalesce", ["get", "render_height"], 6],
        0, "#1b2a44", 12, "#2c4f7c", 40, "#3f86c4", 100, "#7fd3ff", 250, "#d7f3ff"],
      opacity: 0.88,
    },
    labels: {
      suburbColor: "#9fd8ff",
      townColor: "#e8eef8",
      cityColor: "#e8eef8",
      countryColor: "#cfe0ff",
      haloColor: "rgba(4,8,20,0.9)",
      haloWidth: 1.4,
    },
  },
  cartoon: {
    id: "cartoon",
    name: "كارتوني مبهج (Cartoon World)",
    description: "عالم ثلاثي أبعاد ملون بمظهر صلصالي ناعم، سماء مشمسة دافئة، وأبنية باستيل مبهجة.",
    spaceBg: "#74b9ff",
    sky: {
      "sky-color": "#74b9ff",
      "horizon-color": "#ffeaa7",
      "fog-color": "#81ecec",
      "sky-horizon-blend": 0.8,
      "horizon-fog-blend": 0.5,
      "fog-ground-blend": 0.6,
      "atmosphere-blend": ["interpolate", ["linear"], ["zoom"], 0, 1, 5, 1, 8, 0.3],
    },
    satellitePaint: {
      "raster-brightness-max": ["interpolate", ["linear"], ["zoom"], 0, 1.1, 12, 0.95, 16, 0.85],
      "raster-saturation": 0.35,
      "raster-contrast": 0.2,
      "raster-fade-duration": 250,
    },
    waterColor: "#00cec9",
    waterOpacity: 0.75,
    parkColor: "#2ed573",
    parkOpacity: 0.45,
    boundaryColor: "#e17055",
    roads: {
      minor: "#ffffff",
      secondary: "#ffeaa7",
      primary: "#fdcb6e",
      motorway: "#ff7675",
    },
    buildings: {
      color: ["interpolate", ["linear"], ["coalesce", ["get", "render_height"], 6],
        0, "#ffeaa7", 12, "#fab1a0", 40, "#55efc4", 100, "#74b9ff", 250, "#a29bfe"],
      opacity: 0.95,
    },
    labels: {
      suburbColor: "#2d3436",
      townColor: "#2d3436",
      cityColor: "#2d3436",
      countryColor: "#d63031",
      haloColor: "#ffffff",
      haloWidth: 2.2,
    },
  },
  anime: {
    id: "anime",
    name: "أنمي هولوغرافي (Anime Holographic)",
    description: "طابع سايبربانك مستقبلي مع شبكات نيون مشعة، مبانٍ بلورية هولوغرافية، ومسارات تكتيكية متوهجة.",
    spaceBg: "#030014",
    sky: {
      "sky-color": "#030014",
      "horizon-color": "#ff007f",
      "fog-color": "#00f2fe",
      "sky-horizon-blend": 0.65,
      "horizon-fog-blend": 0.45,
      "fog-ground-blend": 0.85,
      "atmosphere-blend": ["interpolate", ["linear"], ["zoom"], 0, 1, 5, 1, 8, 0],
    },
    satellitePaint: {
      "raster-brightness-max": ["interpolate", ["linear"], ["zoom"], 0, 0.7, 12, 0.5, 16, 0.4],
      "raster-saturation": -0.65,
      "raster-contrast": 0.35,
      "raster-fade-duration": 250,
    },
    waterColor: "#05081c",
    waterOpacity: 0.85,
    parkColor: "#00f2fe",
    parkOpacity: 0.22,
    boundaryColor: "#00f2fe",
    roads: {
      minor: "#161d36",
      secondary: "#ff007f",
      primary: "#00f2fe",
      motorway: "#ffe600",
    },
    buildings: {
      color: ["interpolate", ["linear"], ["coalesce", ["get", "render_height"], 6],
        0, "#001f3f", 12, "#005082", 40, "#00f2fe", 100, "#ff007f", 250, "#ffffff"],
      opacity: 0.68,
    },
    labels: {
      suburbColor: "#00f2fe",
      townColor: "#00f2fe",
      cityColor: "#00f2fe",
      countryColor: "#ff007f",
      haloColor: "#030014",
      haloWidth: 2.0,
    },
  },
};

function road(id, classes, minzoom, color, widths) {
  return {
    id, type: "line", source: "omt", "source-layer": "transportation", minzoom,
    filter: ["all", ["in", ["get", "class"], ["literal", classes]], ["!=", ["get", "brunnel"], "tunnel"]],
    layout: { "line-cap": "round", "line-join": "round" },
    paint: {
      "line-color": color,
      "line-width": ["interpolate", ["exponential", 1.5], ["zoom"], ...widths],
      "line-opacity": ["interpolate", ["linear"], ["zoom"], minzoom, 0, minzoom + 1, 0.85],
    },
  };
}

export function buildStyle({ year = EOX_LATEST, compareYear = EOX_YEARS[0], theme = "realistic" } = {}) {
  const t = VISUAL_THEMES[theme] || VISUAL_THEMES.realistic;
  const halo = { "text-color": t.labels.townColor, "text-halo-color": t.labels.haloColor, "text-halo-width": t.labels.haloWidth };
  return {
    version: 8,
    name: `district-intelligence-${t.id}`,
    glyphs: OFM_GLYPHS,
    projection: { type: "globe" },
    sky: t.sky,
    sources: {
      [satelliteSourceId(year)]: satelliteSource(year),
      [satelliteSourceId(compareYear)]: satelliteSource(compareYear),
      omt: { type: "vector", url: OFM_TILEJSON },
    },
    layers: [
      { id: "space", type: "background", paint: { "background-color": t.spaceBg } },
      {
        id: "satellite", type: "raster", source: satelliteSourceId(year),
        paint: t.satellitePaint,
      },
      {
        id: "satellite-compare", type: "raster", source: satelliteSourceId(compareYear), layout: { visibility: "none" },
        paint: { "raster-opacity": 0, "raster-brightness-max": 0.7 },
      },
      {
        id: "water-tint", type: "fill", source: "omt", "source-layer": "water", minzoom: 9,
        paint: { "fill-color": t.waterColor, "fill-opacity": t.waterOpacity },
      },
      {
        id: "park-tint", type: "fill", source: "omt", "source-layer": "park", minzoom: 11,
        paint: { "fill-color": t.parkColor, "fill-opacity": t.parkOpacity },
      },
      {
        id: "boundary-country", type: "line", source: "omt", "source-layer": "boundary",
        filter: ["all", ["==", ["get", "admin_level"], 2], ["!=", ["get", "maritime"], 1]],
        paint: {
          "line-color": t.boundaryColor,
          "line-opacity": ["interpolate", ["linear"], ["zoom"], 0, 0.35, 6, 0.6, 12, 0.25],
          "line-width": ["interpolate", ["linear"], ["zoom"], 0, 0.5, 6, 1.2, 12, 2],
        },
      },
      {
        id: "boundary-region", type: "line", source: "omt", "source-layer": "boundary", minzoom: 4,
        filter: ["all", [">=", ["get", "admin_level"], 3], ["<=", ["get", "admin_level"], 6], ["!=", ["get", "maritime"], 1]],
        paint: { "line-color": t.boundaryColor, "line-opacity": 0.3, "line-dasharray": [2, 2], "line-width": 0.8 },
      },
      road("roads-minor", ["minor", "service"], 12, t.roads.minor, [12, 0.4, 16, 3, 19, 10]),
      road("roads-secondary", ["secondary", "tertiary"], 9, t.roads.secondary, [9, 0.4, 14, 2, 18, 12]),
      road("roads-primary", ["primary", "trunk"], 6, t.roads.primary, [6, 0.4, 12, 1.6, 18, 16]),
      road("roads-motorway", ["motorway"], 4, t.roads.motorway, [4, 0.4, 10, 1.6, 18, 18]),
      {
        id: "rail", type: "line", source: "omt", "source-layer": "transportation", minzoom: 10,
        filter: ["in", ["get", "class"], ["literal", ["rail", "transit"]]],
        paint: { "line-color": "#c792ff", "line-width": 1, "line-dasharray": [3, 2], "line-opacity": 0.7 },
      },
      {
        id: "buildings-3d", type: "fill-extrusion", source: "omt", "source-layer": "building", minzoom: 13,
        paint: {
          "fill-extrusion-color": t.buildings.color,
          "fill-extrusion-height": ["interpolate", ["linear"], ["zoom"], 13, 0, 13.4, ["coalesce", ["get", "render_height"], 6]],
          "fill-extrusion-base": ["coalesce", ["get", "render_min_height"], 0],
          "fill-extrusion-opacity": t.buildings.opacity,
          "fill-extrusion-vertical-gradient": true,
        },
      },
      {
        id: "label-suburb", type: "symbol", source: "omt", "source-layer": "place", minzoom: 11,
        filter: ["in", ["get", "class"], ["literal", ["suburb", "quarter", "neighbourhood"]]],
        layout: { "text-field": NAME, "text-font": FONT, "text-size": ["interpolate", ["linear"], ["zoom"], 11, 11, 15, 15], "text-max-width": 8 },
        paint: { ...halo, "text-color": t.labels.suburbColor },
      },
      {
        id: "label-town", type: "symbol", source: "omt", "source-layer": "place", minzoom: 7,
        filter: ["in", ["get", "class"], ["literal", ["town", "village"]]],
        layout: { "text-field": NAME, "text-font": FONT, "text-size": 12 },
        paint: halo,
      },
      {
        id: "label-city", type: "symbol", source: "omt", "source-layer": "place", minzoom: 3, maxzoom: 14,
        filter: ["==", ["get", "class"], "city"],
        layout: { "text-field": NAME, "text-font": FONT, "text-size": ["interpolate", ["linear"], ["zoom"], 3, 11, 10, 18] },
        paint: { ...halo, "text-color": t.labels.cityColor },
      },
      {
        id: "label-country", type: "symbol", source: "omt", "source-layer": "place", maxzoom: 8,
        filter: ["==", ["get", "class"], "country"],
        layout: { "text-field": NAME, "text-font": FONT, "text-size": ["interpolate", ["linear"], ["zoom"], 1, 10, 6, 16], "text-transform": "uppercase" },
        paint: { ...halo, "text-color": t.labels.countryColor },
      },
    ],
  };
}

export const TERRAIN_SOURCE = {
  type: "raster-dem", tiles: [TERRAIN_TILES], encoding: "terrarium", tileSize: 256, maxzoom: 15,
  attribution: "Terrain: Mapzen / AWS Open Data (SRTM, GMTED, ETOPO1 and others)",
};

// Orbit flyover around a point: deterministic list of camera keyframes.
export function orbitKeyframes(center, { steps = 8, zoom = 15.5, pitch = 62 } = {}) {
  const [lon, lat] = center;
  if (!Number.isFinite(lon) || !Number.isFinite(lat)) throw new Error("center must be [lon, lat]");
  return Array.from({ length: steps + 1 }, (_, i) => ({ center: [lon, lat], zoom, pitch, bearing: (360 / steps) * i }));
}
