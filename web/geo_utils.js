/**
 * Geospatial Processing, Simplification & Spatial Analysis Utilities (Client ES Module).
 * 
 * Inspired by:
 * - OSMnx (Geoff Boeing, MIT License, https://github.com/gboeing/osmnx)
 * - Turfjs (Turfjs organization, MIT License, https://github.com/Turfjs/turf)
 * - Douglas-Peucker Algorithm (David Douglas & Thomas Peucker, 1973)
 */

export const EARTH_RADIUS_METERS = 6371008.8;

function toRadians(degrees) {
  return (degrees * Math.PI) / 180.0;
}

function toDegrees(radians) {
  return (radians * 180.0) / Math.PI;
}

export function haversineDistanceM(lat1, lon1, lat2, lon2) {
  const dlat = toRadians(lat2 - lat1);
  const dlon = toRadians(lon2 - lon1);
  const a =
    Math.sin(dlat / 2.0) ** 2 +
    Math.cos(toRadians(lat1)) *
      Math.cos(toRadians(lat2)) *
      Math.sin(dlon / 2.0) ** 2;
  return 2.0 * EARTH_RADIUS_METERS * Math.asin(Math.sqrt(Math.max(0.0, Math.min(1.0, a))));
}

export function perpendicularDistanceM(point, lineStart, lineEnd) {
  const [lon, lat] = point;
  const [lon1, lat1] = lineStart;
  const [lon2, lat2] = lineEnd;

  const segLen = haversineDistanceM(lat1, lon1, lat2, lon2);
  if (segLen < 1e-6) {
    return haversineDistanceM(lat, lon, lat1, lon1);
  }

  const d13 = haversineDistanceM(lat1, lon1, lat, lon);
  const d23 = haversineDistanceM(lat2, lon2, lat, lon);

  const s = (segLen + d13 + d23) / 2.0;
  const areaSq = Math.max(0.0, s * (s - segLen) * (s - d13) * (s - d23));
  const triangleArea = Math.sqrt(areaSq);

  return (2.0 * triangleArea) / segLen;
}

export function simplifyGeodesicLine(coords, toleranceMeters = 10.0) {
  if (!coords || coords.length <= 2) {
    return coords || [];
  }

  let maxDist = 0.0;
  let maxIdx = 0;
  const startPt = [coords[0][0], coords[0][1]];
  const endPt = [coords[coords.length - 1][0], coords[coords.length - 1][1]];

  for (let i = 1; i < coords.length - 1; i++) {
    const pt = [coords[i][0], coords[i][1]];
    const d = perpendicularDistanceM(pt, startPt, endPt);
    if (d > maxDist) {
      maxDist = d;
      maxIdx = i;
    }
  }

  if (maxDist > toleranceMeters) {
    const left = simplifyGeodesicLine(coords.slice(0, maxIdx + 1), toleranceMeters);
    const right = simplifyGeodesicLine(coords.slice(maxIdx), toleranceMeters);
    return left.slice(0, -1).concat(right);
  } else {
    return [coords[0], coords[coords.length - 1]];
  }
}

export function simplifyPolygonGeoJSON(geometry, toleranceMeters = 15.0) {
  if (!geometry) return geometry;
  const geomType = geometry.type;
  const coords = geometry.coordinates;

  if (geomType === "Polygon" && Array.isArray(coords)) {
    const simplifiedRings = coords.map((ring) => {
      if (!Array.isArray(ring) || ring.length < 4) return ring;
      const isClosed =
        ring[0][0] === ring[ring.length - 1][0] &&
        ring[0][1] === ring[ring.length - 1][1];
      const pts = isClosed ? ring.slice(0, -1) : ring;
      let simplified = simplifyGeodesicLine(pts, toleranceMeters);
      if (simplified.length < 3) {
        simplified = pts;
      }
      if (isClosed) {
        simplified.push(simplified[0]);
      }
      return simplified;
    });
    return { type: "Polygon", coordinates: simplifiedRings };
  } else if (geomType === "MultiPolygon" && Array.isArray(coords)) {
    const simplifiedPolys = coords.map((poly) => {
      const s = simplifyPolygonGeoJSON({ type: "Polygon", coordinates: poly }, toleranceMeters);
      return s.coordinates;
    });
    return { type: "MultiPolygon", coordinates: simplifiedPolys };
  }

  return geometry;
}

export function computePolygonBBox(coords) {
  let minLon = Infinity, minLat = Infinity, maxLon = -Infinity, maxLat = -Infinity;
  for (const c of coords) {
    if (c[0] < minLon) minLon = c[0];
    if (c[0] > maxLon) maxLon = c[0];
    if (c[1] < minLat) minLat = c[1];
    if (c[1] > maxLat) maxLat = c[1];
  }
  return [minLon, minLat, maxLon, maxLat];
}

export function pointInPolygon(lon, lat, ring, bbox = null) {
  if (!ring || ring.length < 3) return false;

  if (bbox) {
    const [minLon, minLat, maxLon, maxLat] = bbox;
    if (lon < minLon || lon > maxLon || lat < minLat || lat > maxLat) {
      return false;
    }
  }

  let inside = false;
  let j = ring.length - 1;
  for (let i = 0; i < ring.length; i++) {
    const xi = ring[i][0], yi = ring[i][1];
    const xj = ring[j][0], yj = ring[j][1];

    const intersect =
      yi > lat !== yj > lat &&
      lon < ((xj - xi) * (lat - yi)) / (yj - yi + 1e-12) + xi;
    if (intersect) {
      inside = !inside;
    }
    j = i;
  }

  return inside;
}

export function computeGeodesicPolygonAreaKm2(ring) {
  if (!ring || ring.length < 3) return 0.0;
  let total = 0.0;
  const n = ring.length;

  for (let i = 0; i < n; i++) {
    const j = (i + 1) % n;
    const p1 = ring[i];
    const p2 = ring[j];
    const dlon = toRadians(p2[0] - p1[0]);
    const lat1 = toRadians(p1[1]);
    const lat2 = toRadians(p2[1]);
    total += dlon * (2.0 + Math.sin(lat1) + Math.sin(lat2));
  }

  const areaRad = Math.abs(total) / 2.0;
  const areaM2 = areaRad * (EARTH_RADIUS_METERS ** 2);
  return areaM2 / 1000000.0;
}

export function calculateNetworkConnectivity(nodesCount, edgesCount, intersectionNodesCount) {
  if (nodesCount < 3) {
    return {
      gamma_index: 0.0,
      edge_node_ratio: 0.0,
      intersection_ratio: 0.0,
      connectivity_grade: 0.0,
    };
  }

  const maxPlanarEdges = 3.0 * (nodesCount - 2.0);
  const gamma = Math.min(1.0, Math.max(0.0, edgesCount / Math.max(1.0, maxPlanarEdges)));
  const edgeNode = edgesCount / Math.max(1.0, nodesCount);
  const interRatio = intersectionNodesCount / Math.max(1.0, nodesCount);
  const score = gamma * 40.0 + (Math.min(2.5, edgeNode) / 2.5) * 35.0 + interRatio * 25.0;

  return {
    gamma_index: Number(gamma.toFixed(3)),
    edge_node_ratio: Number(edgeNode.toFixed(2)),
    intersection_ratio: Number(interRatio.toFixed(3)),
    connectivity_grade: Number(score.toFixed(1)),
  };
}

export function computeBearingDeg(lat1, lon1, lat2, lon2) {
  const p1 = toRadians(lat1);
  const p2 = toRadians(lat2);
  const dl = toRadians(lon2 - lon1);

  const y = Math.sin(dl) * Math.cos(p2);
  const x = Math.cos(p1) * Math.sin(p2) - Math.sin(p1) * Math.cos(p2) * Math.cos(dl);
  const b = toDegrees(Math.atan2(y, x));
  return (b + 360.0) % 360.0;
}

export function interpolateGreatCirclePoint(lat1, lon1, lat2, lon2, fraction) {
  const f = Math.max(0.0, Math.min(1.0, fraction));
  if (f === 0.0) return [lat1, lon1];
  if (f === 1.0) return [lat2, lon2];

  const p1 = toRadians(lat1);
  const l1 = toRadians(lon1);
  const p2 = toRadians(lat2);
  const l2 = toRadians(lon2);

  const sinDp = Math.sin((p2 - p1) / 2.0);
  const sinDl = Math.sin((l2 - l1) / 2.0);
  const a = sinDp * sinDp + Math.cos(p1) * Math.cos(p2) * sinDl * sinDl;
  const d = 2.0 * Math.asin(Math.sqrt(Math.max(0.0, Math.min(1.0, a))));

  if (d < 1e-9) return [lat1, lon1];

  const sinD = Math.sin(d);
  const A = Math.sin((1.0 - f) * d) / sinD;
  const B = Math.sin(f * d) / sinD;

  const x = A * Math.cos(p1) * Math.cos(l1) + B * Math.cos(p2) * Math.cos(l2);
  const y = A * Math.cos(p1) * Math.sin(l1) + B * Math.cos(p2) * Math.sin(l2);
  const z = A * Math.sin(p1) + B * Math.sin(p2);

  const lat = Math.atan2(z, Math.sqrt(x * x + y * y));
  const lon = Math.atan2(y, x);

  return [toDegrees(lat), toDegrees(lon)];
}

export function generateGreatCircleArc(lat1, lon1, lat2, lon2, numPoints = 25) {
  const n = Math.max(2, numPoints);
  const points = [];
  for (let i = 0; i < n; i++) {
    const f = i / (n - 1);
    points.push(interpolateGreatCirclePoint(lat1, lon1, lat2, lon2, f));
  }
  return points;
}
