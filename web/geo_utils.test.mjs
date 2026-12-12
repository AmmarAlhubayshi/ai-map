import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import {
  haversineDistanceM,
  perpendicularDistanceM,
  simplifyGeodesicLine,
  simplifyPolygonGeoJSON,
  computePolygonBBox,
  pointInPolygon,
  computeGeodesicPolygonAreaKm2,
  calculateNetworkConnectivity,
  computeBearingDeg,
  interpolateGreatCirclePoint,
  generateGreatCircleArc,
} from './geo_utils.js';

describe('GeoUtils Client Module', () => {
  it('haversineDistanceM calculates distance correctly', () => {
    // Riyadh to Jeddah ~ 850 km
    const dist = haversineDistanceM(24.7136, 46.6753, 21.5433, 39.1728);
    assert.ok(dist > 840000 && dist < 860000, `Distance was ${dist}`);
  });

  it('simplifyGeodesicLine removes redundant collinear vertices', () => {
    const coords = [
      [46.0, 24.0],
      [46.5, 24.0],
      [47.0, 24.0],
    ];
    const simplified = simplifyGeodesicLine(coords, 100);
    assert.equal(simplified.length, 2);
    assert.deepEqual(simplified[0], [46.0, 24.0]);
    assert.deepEqual(simplified[1], [47.0, 24.0]);
  });

  it('simplifyPolygonGeoJSON simplifies polygon and preserves closure', () => {
    const poly = {
      type: 'Polygon',
      coordinates: [
        [
          [46.0, 24.0],
          [46.5, 24.0],
          [47.0, 24.0],
          [47.0, 25.0],
          [46.0, 25.0],
          [46.0, 24.0],
        ],
      ],
    };
    const simplified = simplifyPolygonGeoJSON(poly, 100);
    assert.equal(simplified.type, 'Polygon');
    assert.equal(simplified.coordinates[0].length, 5);
  });

  it('pointInPolygon tests with bbox pre-screen', () => {
    const ring = [
      [46.0, 24.0],
      [47.0, 24.0],
      [47.0, 25.0],
      [46.0, 25.0],
      [46.0, 24.0],
    ];
    const bbox = computePolygonBBox(ring);
    assert.deepEqual(bbox, [46.0, 24.0, 47.0, 25.0]);

    assert.equal(pointInPolygon(46.5, 24.5, ring, bbox), true);
    assert.equal(pointInPolygon(48.0, 24.5, ring, bbox), false);
    assert.equal(pointInPolygon(45.5, 24.5, ring, bbox), false);
  });

  it('computeGeodesicPolygonAreaKm2 calculates spherical area', () => {
    const ring = [
      [0.0, 0.0],
      [1.0, 0.0],
      [1.0, 1.0],
      [0.0, 1.0],
      [0.0, 0.0],
    ];
    const area = computeGeodesicPolygonAreaKm2(ring);
    assert.ok(area > 12000 && area < 12600, `Area was ${area}`);
  });

  it('calculateNetworkConnectivity produces valid indices', () => {
    const conn = calculateNetworkConnectivity(10, 15, 8);
    assert.ok(conn.gamma_index > 0);
    assert.ok(conn.connectivity_grade > 0);
  });

  it('computeBearingDeg and interpolateGreatCirclePoint works accurately', () => {
    const bearing = computeBearingDeg(0.0, 0.0, 10.0, 0.0);
    assert.ok(Math.abs(bearing - 0.0) < 0.01);

    const [midLat, midLon] = interpolateGreatCirclePoint(0.0, 0.0, 0.0, 10.0, 0.5);
    assert.ok(Math.abs(midLat - 0.0) < 0.01);
    assert.ok(Math.abs(midLon - 5.0) < 0.01);

    const arc = generateGreatCircleArc(24.7, 46.6, 21.5, 39.1, 10);
    assert.equal(arc.length, 10);
  });
});
