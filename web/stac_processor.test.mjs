import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import {
  safeNormalizedDifference,
  calculateNDVI,
  calculateNDWI,
  calculateNDBI,
  calculateSAVI,
  interpretNDVI,
  interpretNDWI,
  interpretNDBI,
  validateSTACItem,
  generateTitilerTileUrl,
} from './stac_processor.js';

describe('STAC Processor Client Module', () => {
  it('safeNormalizedDifference computes and clamps properly', () => {
    assert.equal(safeNormalizedDifference(0, 0), 0.0);
    assert.equal(safeNormalizedDifference(0.8, 0.2), 0.6);
  });

  it('calculateNDVI and interpretation work correctly', () => {
    const ndvi = calculateNDVI(0.7, 0.1);
    const interp = interpretNDVI(ndvi);
    assert.equal(interp.category, 'dense_vegetation');
  });

  it('calculateNDWI and calculateNDBI detect water and built-up surfaces', () => {
    const ndwi = calculateNDWI(0.6, 0.2);
    assert.ok(interpretNDWI(ndwi).isWater);

    const ndbi = calculateNDBI(0.5, 0.2);
    assert.ok(interpretNDBI(ndbi).isBuiltUp);
  });

  it('validateSTACItem accurately checks schemas', () => {
    const validItem = {
      type: 'Feature',
      id: 'S2A_TEST',
      bbox: [46, 24, 47, 25],
      geometry: { type: 'Point', coordinates: [46.5, 24.5] },
      properties: { datetime: '2026-10-14T00:00:00Z' },
      assets: { B04: { href: 'http://example.com/b4.tif' } },
    };
    const res = validateSTACItem(validItem);
    assert.equal(res.isValid, true);
    assert.equal(res.errors.length, 0);

    const invalidRes = validateSTACItem({});
    assert.equal(invalidRes.isValid, false);
  });

  it('generateTitilerTileUrl produces valid query parameters', () => {
    const url = generateTitilerTileUrl('S2A_123', '(b8-b4)/(b8+b4)', 'spectral');
    assert.ok(url.includes('item=S2A_123'));
    assert.ok(url.includes('colormap_name=spectral'));
  });
});
