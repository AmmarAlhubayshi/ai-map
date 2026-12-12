/**
 * Hansen Gravity Accessibility Model & Multi-Modal Walkability Engine (Client ES Module).
 * 
 * Inspired by:
 * - Walter G. Hansen (1959)
 * - mushroomsandchai/osm, codeblu007/walkability-analysis, kcredit/Walkable-Accessibility-Score
 */

import { haversineDistanceM } from './geo_utils.js';

export const DEFAULT_PEDESTRIAN_BETA = 0.0015;

export function hansenDistanceDecay(distanceM, beta = DEFAULT_PEDESTRIAN_BETA, decayType = 'exponential') {
  if (distanceM <= 0.0) return 1.0;
  if (decayType === 'gaussian') {
    const d0 = 800.0;
    return Math.exp(-((distanceM / d0) ** 2));
  } else if (decayType === 'power') {
    return 1.0 / (1.0 + (distanceM / 400.0) ** 2);
  } else {
    return Math.exp(-beta * distanceM);
  }
}

export function computeHansenAccessibility(
  originLat,
  originLon,
  destinations,
  beta = DEFAULT_PEDESTRIAN_BETA,
  decayType = 'exponential'
) {
  const domainScores = {
    green_space: 0.0,
    education: 0.0,
    healthcare: 0.0,
    grocery: 0.0,
    transit: 0.0,
  };
  const counts400m = { green_space: 0, education: 0, healthcare: 0, grocery: 0, transit: 0 };
  const counts800m = { green_space: 0, education: 0, healthcare: 0, grocery: 0, transit: 0 };
  const counts1200m = { green_space: 0, education: 0, healthcare: 0, grocery: 0, transit: 0 };

  for (const dest of destinations) {
    const cat = domainScores[dest.category] !== undefined ? dest.category : 'grocery';
    const distM = haversineDistanceM(originLat, originLon, dest.lat, dest.lon);
    const weight = dest.weight ?? 1.0;
    const w = hansenDistanceDecay(distM, beta, decayType);

    domainScores[cat] += weight * w;

    if (distM <= 400.0) {
      counts400m[cat]++;
      counts800m[cat]++;
      counts1200m[cat]++;
    } else if (distM <= 800.0) {
      counts800m[cat]++;
      counts1200m[cat]++;
    } else if (distM <= 1200.0) {
      counts1200m[cat]++;
    }
  }

  const normalizedDomains = {};
  for (const [cat, raw] of Object.entries(domainScores)) {
    const saturation = 100.0 * (1.0 - Math.exp(-raw / 1.5));
    normalizedDomains[cat] = Number(Math.min(100.0, Math.max(0.0, saturation)).toFixed(1));
  }

  const compositeAccess =
    normalizedDomains.transit * 0.25 +
    normalizedDomains.green_space * 0.25 +
    normalizedDomains.grocery * 0.20 +
    normalizedDomains.education * 0.15 +
    normalizedDomains.healthcare * 0.15;

  return {
    rawDomainScores: domainScores,
    normalizedDomains,
    compositeAccessibilityScore: Number(compositeAccess.toFixed(1)),
    cumulativeCounts400m: counts400m,
    cumulativeCounts800m: counts800m,
    cumulativeCounts1200m: counts1200m,
    totalDestinationsAssessed: destinations.length,
  };
}

export function computeCompositeWalkability(
  hansenAccessibilityScore,
  networkConnectivityGrade,
  sidewalkCoveragePct = 70.0,
  slopePenaltyPct = 0.0
) {
  const baseScore =
    hansenAccessibilityScore * 0.50 +
    networkConnectivityGrade * 0.30 +
    Math.min(100.0, Math.max(0.0, sidewalkCoveragePct)) * 0.20;
  const finalScore = Math.max(0.0, Math.min(100.0, baseScore - slopePenaltyPct));

  let walkabilityGrade = 'car_dependent';
  let labelAr = 'حي معتمد على المركبات';

  if (finalScore >= 80.0) {
    walkabilityGrade = 'walker_paradise';
    labelAr = 'جنة للمشاة (خدمات متكاملة وشبكة عالية الاتصال)';
  } else if (finalScore >= 65.0) {
    walkabilityGrade = 'very_walkable';
    labelAr = 'حي قابل للمشي بشكل كبير';
  } else if (finalScore >= 50.0) {
    walkabilityGrade = 'somewhat_walkable';
    labelAr = 'حي متوسط المشي (يتطلب سيارة لبعض المهام)';
  }

  return {
    walkabilityScore: Number(finalScore.toFixed(1)),
    grade: walkabilityGrade,
    labelAr,
    components: {
      hansenAccessibility: Number(hansenAccessibilityScore.toFixed(1)),
      networkConnectivity: Number(networkConnectivityGrade.toFixed(1)),
      sidewalkCoverage: Number(sidewalkCoveragePct.toFixed(1)),
      slopePenalty: Number(slopePenaltyPct.toFixed(1)),
    },
  };
}
