import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import {
  hansenDistanceDecay,
  computeHansenAccessibility,
  computeCompositeWalkability,
} from './accessibility.js';

describe('Accessibility Client Module', () => {
  it('hansenDistanceDecay decays smoothly with distance', () => {
    assert.equal(hansenDistanceDecay(0), 1.0);
    const d500 = hansenDistanceDecay(500);
    assert.ok(d500 > 0.4 && d500 < 0.6);
    const d2000 = hansenDistanceDecay(2000);
    assert.ok(d2000 < 0.1);
  });

  it('computeHansenAccessibility aggregates domain scores', () => {
    const facilities = [
      { id: '1', category: 'green_space', lat: 24.712, lon: 46.672, weight: 1.0 },
      { id: '2', category: 'education', lat: 24.711, lon: 46.671, weight: 1.2 },
      { id: '3', category: 'transit', lat: 24.7105, lon: 46.6705, weight: 1.0 },
    ];
    const res = computeHansenAccessibility(24.71, 46.67, facilities);
    assert.ok(res.compositeAccessibilityScore > 0);
    assert.equal(res.totalDestinationsAssessed, 3);
    assert.ok(res.cumulativeCounts400m.green_space >= 1);
  });

  it('computeCompositeWalkability grades walking potential correctly', () => {
    const res = computeCompositeWalkability(88.0, 80.0, 95.0, 0.0);
    assert.ok(res.walkabilityScore >= 80.0);
    assert.equal(res.grade, 'walker_paradise');
  });
});
