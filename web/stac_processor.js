/**
 * STAC (SpatioTemporal Asset Catalog) & Multispectral Remote Sensing Processor (Client ES Module).
 * 
 * Inspired by:
 * - PySTAC (stac-utils, Apache 2.0 License, https://github.com/stac-utils/pystac)
 * - TiTiler (Development Seed, MIT License, https://github.com/developmentseed/titiler)
 */

export function safeNormalizedDifference(bandA, bandB) {
  const denom = bandA + bandB;
  if (Math.abs(denom) < 1e-7) return 0.0;
  const val = (bandA - bandB) / denom;
  const clamped = Math.max(-1.0, Math.min(1.0, val));
  return Number(clamped.toFixed(6));
}

export function calculateNDVI(nir, red) {
  return safeNormalizedDifference(nir, red);
}

export function calculateNDWI(green, nir) {
  return safeNormalizedDifference(green, nir);
}

export function calculateNDBI(swir, nir) {
  return safeNormalizedDifference(swir, nir);
}

export function calculateSAVI(nir, red, l = 0.5) {
  const denom = nir + red + l;
  if (Math.abs(denom) < 1e-7) return 0.0;
  const val = ((nir - red) / denom) * (1.0 + l);
  return Math.max(-1.0, Math.min(1.0, val));
}

export function interpretNDVI(ndvi) {
  if (ndvi >= 0.6) {
    return { category: 'dense_vegetation', label: 'غطاء نباتي كثيف / غابات', color: '#1b7837' };
  } else if (ndvi >= 0.3) {
    return { category: 'moderate_vegetation', label: 'غطاء نباتي معتدل / حدائق', color: '#7fbf7b' };
  } else if (ndvi >= 0.15) {
    return { category: 'sparse_vegetation', label: 'نباتات متفرقة / مروج خفيفة', color: '#d9f0d3' };
  } else if (ndvi >= 0.0) {
    return { category: 'bare_soil_rock', label: 'أراضٍ جرداء / صخور أو مبانٍ', color: '#dfc27d' };
  } else {
    return { category: 'water_or_snow', label: 'مسطحات مائية أو ثلوج', color: '#2166ac' };
  }
}

export function interpretNDWI(ndwi) {
  if (ndwi >= 0.2) {
    return { isWater: true, label: 'مسطح مائي صريح (بحيرة/بحر/مستودع مائي)', color: '#0077be' };
  } else if (ndwi >= 0.0) {
    return { isWater: true, label: 'مسطح رطب / شاطئ / أرض سبخة', color: '#4da6ff' };
  } else {
    return { isWater: false, label: 'أرض يابسة غير مشبعة بالمياه', color: '#c4a482' };
  }
}

export function interpretNDBI(ndbi) {
  if (ndbi >= 0.1) {
    return { isBuiltUp: true, label: 'كتلة عمرانية عالية الكثافة / خرسانة وأسفلت', color: '#e7298a' };
  } else if (ndbi >= -0.05) {
    return { isBuiltUp: true, label: 'كتلة عمرانية منخفضة / شبه حضرية', color: '#ce1256' };
  } else {
    return { isBuiltUp: false, label: 'مساحات غير مبنية (نباتية أو رملية)', color: '#66c2a5' };
  }
}

export function validateSTACItem(itemDict) {
  const errors = [];
  if (!itemDict || typeof itemDict !== 'object') {
    return { isValid: false, errors: ['STAC item must be a JSON object'] };
  }

  if (itemDict.type !== 'Feature') {
    errors.push("STAC item 'type' must be 'Feature'");
  }
  if (!itemDict.id) {
    errors.push("STAC item missing required 'id'");
  }
  if (!Array.isArray(itemDict.bbox) || (itemDict.bbox.length !== 4 && itemDict.bbox.length !== 6)) {
    errors.push("STAC item 'bbox' must be 4 or 6-element list");
  }
  if (!itemDict.geometry || typeof itemDict.geometry !== 'object' || !itemDict.geometry.type) {
    errors.push("STAC item 'geometry' must be a valid GeoJSON geometry");
  }
  if (!itemDict.properties || typeof itemDict.properties !== 'object') {
    errors.push("STAC item missing 'properties' object");
  } else {
    if (!itemDict.properties.datetime && (!itemDict.properties.start_datetime || !itemDict.properties.end_datetime)) {
      errors.push("STAC item properties must include 'datetime' or 'start_datetime'/'end_datetime'");
    }
  }
  if (!itemDict.assets || typeof itemDict.assets !== 'object' || Object.keys(itemDict.assets).length === 0) {
    errors.push("STAC item must contain at least one asset in 'assets'");
  }

  return { isValid: errors.length === 0, errors };
}

export function generateTitilerTileUrl(
  itemId,
  expression = '(b8-b4)/(b8+b4)',
  colormapName = 'viridis',
  baseEndpoint = 'https://titiler.xyz/stac/tiles/WebMercatorQuad/{z}/{x}/{y}'
) {
  const encodedExpr = encodeURIComponent(expression);
  const params = `?item=${encodeURIComponent(itemId)}&expression=${encodedExpr}&colormap_name=${colormapName}`;
  return `${baseEndpoint}${params}`;
}
