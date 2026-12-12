// Neighborhood Imagery Discovery & STAC Geo-Asset Linking Client.
// Pure ES module, unit-tested. Handles asset classification (satellite, aerial,
// street_level, diagram_synthetic), tile math, lazy loading, heuristic ranking,
// and Rule D-024 honest withholding for missing or restricted visual assets.

export const IMAGERY_ASSET_TYPES = {
  satellite: {
    ar: "قمر صناعي",
    en: "Satellite Imagery",
    icon: "🛰️",
    badgeClass: "badge-satellite",
    description: "صور استشعار عن بعد (Sentinel-2 بدقة 10 م / Landsat-9 بدقة 15-30 م)",
    typicalResolution: 10.0,
  },
  aerial: {
    ar: "تصوير جوي",
    en: "Aerial Orthophoto",
    icon: "🛩️",
    badgeClass: "badge-aerial",
    description: "مسح جوي فوتوغرافي عالي الدقة (0.1 م - 0.5 م)",
    typicalResolution: 0.3,
  },
  street_level: {
    ar: "مستوى الشارع",
    en: "Street-Level",
    icon: "🚗",
    badgeClass: "badge-street",
    description: "صور بانورامية جغرافية من زاوية الشارع (Mapillary / OpenStreetCam)",
    typicalResolution: 0.05,
  },
  diagram_synthetic: {
    ar: "رسم بياني تخطيطي",
    en: "Synthetic Diagram",
    icon: "📐",
    badgeClass: "badge-diagram",
    description: "مخطط توضيحي لحدود الحي — ليس صورة فوتوغرافية حقيقية",
    typicalResolution: null,
  },
};

export const IMAGERY_STATUS_LABELS = {
  available: {
    ar: "صورة متاحة ومطابقة",
    en: "Available",
    color: "#10b981",
    icon: "✅",
  },
  missing: {
    ar: "الصورة غير متاحة (D-024)",
    en: "Missing",
    color: "#f59e0b",
    icon: "⚠️",
  },
  restricted: {
    ar: "مقيدة بترخيص / تتطلب مفتاح وصول",
    en: "Restricted",
    color: "#ef4444",
    icon: "🔒",
  },
};

/**
 * Validates a NeighborhoodImage against the schema requested in the directive.
 */
export function validateNeighborhoodImage(img) {
  if (!img || typeof img !== "object") return false;
  if (!img.neighborhoodId || typeof img.neighborhoodId !== "string") return false;
  if (!img.sourceName || typeof img.sourceName !== "string") return false;
  if (typeof img.sourceUrl !== "string") return false;
  if (!img.retrievedAt || typeof img.retrievedAt !== "string") return false;
  if (!IMAGERY_STATUS_LABELS[img.status]) return false;

  const assetType = img.assetType || "satellite";
  if (!IMAGERY_ASSET_TYPES[assetType]) return false;

  // Rule D-024 enforcement:
  // If status is "available", sourceUrl must be a valid non-empty URL
  if (img.status === "available" && (!img.sourceUrl || img.sourceUrl.trim().length < 5)) {
    return false;
  }
  // If status is "missing" or "restricted", withholding_reason or note must be documented
  if ((img.status === "missing" || img.status === "restricted") && (!img.withholdingReason || img.withholdingReason.trim().length === 0)) {
    return false;
  }
  return true;
}

/**
 * Slippy Web Mercator Tile calculation: [lon, lat] -> {x, y} at given zoom level.
 */
export function lonlatToTile(lon, lat, zoom = 14) {
  const clampedLat = Math.max(Math.min(lat, 85.0511287798), -85.0511287798);
  const n = Math.pow(2, zoom);
  const x = Math.floor(((lon + 180.0) / 360.0) * n);
  const latRad = (clampedLat * Math.PI) / 180.0;
  const y = Math.floor(((1.0 - Math.asinh(Math.tan(latRad)) / Math.PI) / 2.0) * n);
  return {
    x: Math.max(0, Math.min(x, Math.floor(n) - 1)),
    y: Math.max(0, Math.min(y, Math.floor(n) - 1)),
    zoom,
  };
}

/**
 * Computes direct EOX Sentinel-2 Cloudless WMTS tile URL.
 * Template: /s2cloudless-{year}_3857/default/g/{z}/{row}/{col}.jpg
 * where row = y, col = x.
 */
export function generateEOXTileUrl(lon, lat, zoom = 14, year = 2025) {
  const { x, y } = lonlatToTile(lon, lat, zoom);
  return `https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless-${year}_3857/default/g/${zoom}/${y}/${x}.jpg`;
}

/**
 * Heuristically ranks and selects the best image among multiple candidates.
 */
export function rankAndSelectImage(candidateImages, preferredType = null) {
  if (!Array.isArray(candidateImages) || candidateImages.length === 0) return null;

  const available = candidateImages.filter((c) => c.status === "available");
  if (available.length === 0) {
    return candidateImages[0];
  }

  const scored = available.map((img) => {
    let score = 100.0;
    const type = img.assetType || "satellite";

    if (preferredType) {
      if (type === preferredType) score += 30.0;
      else score -= 20.0;
    } else if (type === "satellite") {
      score += 20.0;
    }

    const res = img.resolutionMeters || 10.0;
    if (res >= 5.0 && res <= 15.0) score += 25.0;
    else if (res < 5.0) score += 30.0;
    else score += Math.max(0.0, 20.0 - (res - 15.0));

    const cloud = img.cloudCoverPercent !== undefined ? img.cloudCoverPercent : 0.0;
    if (cloud > 20.0) score -= (cloud - 20.0) * 2.0;
    else score += (20.0 - cloud) * 0.5;

    if (type === "diagram_synthetic") score -= 40.0;

    return { img, score };
  });

  scored.sort((a, b) => b.score - a.score);
  return scored[0].img;
}

/**
 * Formats a clean HTML badge for image asset metadata.
 */
export function formatImageryMetadataPill(image) {
  const type = image.assetType || "satellite";
  const tInfo = IMAGERY_ASSET_TYPES[type] || IMAGERY_ASSET_TYPES.satellite;
  const resStr = image.resolutionMeters ? `${image.resolutionMeters} م` : "متجهي";
  const yearStr = image.capturedAt ? image.capturedAt.slice(0, 4) : "2025";
  return `<span class="badge ${tInfo.badgeClass}" style="display:inline-flex; align-items:center; gap:4px; font-size:11px; padding:2px 8px; border-radius:4px;">
    <span>${tInfo.icon} ${tInfo.ar} (${resStr})</span>
    <span style="opacity:0.75;">· ${yearStr}</span>
  </span>`;
}
