// Street-level walk through a district on the 3D city model. Pure helpers, tested in node.
import { contains, haversine } from "./standard.js";

const WALKABLE = new Set(["minor", "service", "tertiary", "secondary", "residential", "living_street", "unclassified"]);

// Longest run of a walkable street that stays inside the district boundary.
export function pickStreet(lines, boundary) {
  let best = [];
  for (const line of lines) {
    if (!WALKABLE.has(line.cls)) continue;
    let run = [];
    for (const p of line.coordinates) {
      if (contains(boundary, p)) {
        run.push(p);
        if (pathLength(run) > pathLength(best)) best = [...run];
      } else {
        run = [];
      }
    }
  }
  return best.length >= 2 ? best : null;
}

export function pathLength(path) {
  let total = 0;
  for (let i = 1; i < path.length; i++) total += haversine(path[i - 1], path[i]);
  return total;
}

export function bearing([x1, y1], [x2, y2]) {
  const r = Math.PI / 180;
  const y = Math.sin((x2 - x1) * r) * Math.cos(y2 * r);
  const x = Math.cos(y1 * r) * Math.sin(y2 * r) - Math.sin(y1 * r) * Math.cos(y2 * r) * Math.cos((x2 - x1) * r);
  return (Math.atan2(y, x) / r + 360) % 360;
}

// Position and heading at distance d metres along the path (linear interpolation per segment).
export function pointAt(path, d) {
  let walked = 0;
  for (let i = 1; i < path.length; i++) {
    const seg = haversine(path[i - 1], path[i]);
    if (walked + seg >= d || i === path.length - 1) {
      const t = seg ? Math.min(1, Math.max(0, (d - walked) / seg)) : 0;
      const [a, b] = [path[i - 1], path[i]];
      return { center: [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t], bearing: bearing(a, b) };
    }
    walked += seg;
  }
  return { center: path[0], bearing: 0 };
}

// Public street-level imagery viewers at a point (opened in a new tab; no API key needed).
export function streetImageryLinks([lon, lat]) {
  const la = lat.toFixed(5), lo = lon.toFixed(5);
  return [
    { label: "Mapillary", href: `https://www.mapillary.com/app/?lat=${la}&lng=${lo}&z=17` },
    { label: "Panoramax", href: `https://api.panoramax.xyz/#focus=map&map=17/${la}/${lo}` },
  ];
}
