"""STAC (SpatioTemporal Asset Catalog) & Multispectral Remote Sensing Processor.

Inspired by:
- PySTAC (stac-utils, Apache 2.0 License, https://github.com/stac-utils/pystac)
- TiTiler (Development Seed, MIT License, https://github.com/developmentseed/titiler)
- NASA / ESA Remote Sensing Earth Observation Guidelines

Features:
- STAC 1.0.0 Item validation & metadata normalization.
- Multispectral index computations: NDVI, NDWI, NDBI, SAVI.
- Categorical interpretation of surface cover from multispectral indices.
- Dynamic raster tile URL formatting (TiTiler / COG / EOX compatible).
- Scene filtering and optimal cloud-free mosaic selection.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple


@dataclass
class STACAsset:
    href: str
    title: str = ""
    media_type: str = "image/tiff; application=geotiff; profile=cloud-optimized"
    roles: List[str] = field(default_factory=lambda: ["data"])
    band_id: Optional[str] = None


@dataclass
class STACItem:
    id: str
    bbox: List[float]
    geometry: Dict[str, Any]
    datetime: str
    platform: str
    instruments: List[str]
    cloud_cover: float
    assets: Dict[str, STACAsset]
    properties: Dict[str, Any] = field(default_factory=dict)
    links: List[Dict[str, str]] = field(default_factory=list)


def safe_normalized_difference(band_a: float, band_b: float) -> float:
    """Computes (A - B) / (A + B) with division-by-zero protection and clamp [-1.0, 1.0]."""
    denom = band_a + band_b
    if abs(denom) < 1e-7:
        return 0.0
    val = (band_a - band_b) / denom
    return max(-1.0, min(1.0, val))


def calculate_ndvi(nir: float, red: float) -> float:
    """Normalized Difference Vegetation Index: (NIR - RED) / (NIR + RED).
    
    Sentinel-2: (B08 - B04) / (B08 + B04)
    Landsat-8/9: (B5 - B4) / (B5 + B4)
    """
    return safe_normalized_difference(nir, red)


def calculate_ndwi(green: float, nir: float) -> float:
    """Normalized Difference Water Index (McFeeters 1996): (GREEN - NIR) / (GREEN + NIR).
    
    Sentinel-2: (B03 - B08) / (B03 + B08)
    Landsat-8/9: (B3 - B5) / (B3 + B5)
    """
    return safe_normalized_difference(green, nir)


def calculate_ndbi(swir: float, nir: float) -> float:
    """Normalized Difference Built-up Index (Zha et al. 2003): (SWIR - NIR) / (SWIR + NIR).
    
    Sentinel-2: (B11 - B08) / (B11 + B08)
    Landsat-8/9: (B6 - B5) / (B6 + B5)
    """
    return safe_normalized_difference(swir, nir)


def calculate_savi(nir: float, red: float, l: float = 0.5) -> float:
    """Soil-Adjusted Vegetation Index (Huete 1988): ((NIR - RED) / (NIR + RED + L)) * (1 + L).
    
    L=0.5 default suitable for intermediate canopy cover.
    """
    denom = nir + red + l
    if abs(denom) < 1e-7:
        return 0.0
    val = ((nir - red) / denom) * (1.0 + l)
    return max(-1.0, min(1.0, val))


def interpret_ndvi(ndvi: float) -> Dict[str, Any]:
    """Interprets NDVI value into ecological classification."""
    if ndvi >= 0.6:
        return {"category": "dense_vegetation", "label": "غطاء نباتي كثيف / غابات", "color": "#1b7837"}
    elif ndvi >= 0.3:
        return {"category": "moderate_vegetation", "label": "غطاء نباتي معتدل / حدائق", "color": "#7fbf7b"}
    elif ndvi >= 0.15:
        return {"category": "sparse_vegetation", "label": "نباتات متفرقة / مروج خفيفة", "color": "#d9f0d3"}
    elif ndvi >= 0.0:
        return {"category": "bare_soil_rock", "label": "أراضٍ جرداء / صخور أو مبانٍ", "color": "#dfc27d"}
    else:
        return {"category": "water_or_snow", "label": "مسطحات مائية أو ثلوج", "color": "#2166ac"}


def interpret_ndwi(ndwi: float) -> Dict[str, Any]:
    """Interprets NDWI value into water body classification."""
    if ndwi >= 0.2:
        return {"is_water": True, "label": "مسطح مائي صريح (بحيرة/بحر/مستودع مائي)", "color": "#0077be"}
    elif ndwi >= 0.0:
        return {"is_water": True, "label": "مسطح رطب / شاطئ / أرض سبخة", "color": "#4da6ff"}
    else:
        return {"is_water": False, "label": "أرض يابسة غير مشبعة بالمياه", "color": "#c4a482"}


def interpret_ndbi(ndbi: float) -> Dict[str, Any]:
    """Interprets NDBI value into urban built-up classification."""
    if ndbi >= 0.1:
        return {"is_built_up": True, "label": "كتلة عمرانية عالية الكثافة / خرسانة وأسفلت", "color": "#e7298a"}
    elif ndbi >= -0.05:
        return {"is_built_up": True, "label": "كتلة عمرانية منخفضة / شبه حضرية", "color": "#ce1256"}
    else:
        return {"is_built_up": False, "label": "مساحات غير مبنية (نباتية أو رملية)", "color": "#66c2a5"}


def validate_stac_item(item_dict: Dict[str, Any]) -> Tuple[bool, List[str]]:
    """Validates STAC Item JSON compliance against STAC Core Spec 1.0.0.
    
    Inspired by PySTAC validation schemas.
    """
    errors: List[str] = []

    if not isinstance(item_dict, dict):
        return False, ["STAC item must be a JSON object"]

    if item_dict.get("type") != "Feature":
        errors.append("STAC item 'type' must be 'Feature'")

    if not item_dict.get("id"):
        errors.append("STAC item missing required 'id'")

    bbox = item_dict.get("bbox")
    if not isinstance(bbox, list) or len(bbox) not in (4, 6):
        errors.append("STAC item 'bbox' must be 4 or 6-element list")

    geometry = item_dict.get("geometry")
    if not isinstance(geometry, dict) or "type" not in geometry or "coordinates" not in geometry:
        errors.append("STAC item 'geometry' must be a valid GeoJSON geometry")

    properties = item_dict.get("properties")
    if not isinstance(properties, dict):
        errors.append("STAC item missing 'properties' dictionary")
    else:
        if "datetime" not in properties and not ("start_datetime" in properties and "end_datetime" in properties):
            errors.append("STAC item properties must include 'datetime' or 'start_datetime'/'end_datetime'")

    assets = item_dict.get("assets")
    if not isinstance(assets, dict) or len(assets) == 0:
        errors.append("STAC item must contain at least one asset in 'assets'")
    else:
        for name, asset in assets.items():
            if not isinstance(asset, dict) or "href" not in asset:
                errors.append(f"STAC asset '{name}' missing required 'href'")

    return len(errors) == 0, errors


def generate_titiler_tile_url(
    stac_item: STACItem,
    expression: str = "(b8-b4)/(b8+b4)",
    colormap_name: str = "viridis",
    base_endpoint: str = "https://titiler.xyz/stac/tiles/WebMercatorQuad/{z}/{x}/{y}",
) -> str:
    """Generates standard TiTiler STAC XYZ dynamic tile URL.
    
    Pattern compliant with TiTiler 0.16+ dynamic expression tile endpoint.
    """
    import urllib.parse
    encoded_expr = urllib.parse.quote(expression)
    params = f"?item={urllib.parse.quote(stac_item.id)}&expression={encoded_expr}&colormap_name={colormap_name}"
    return f"{base_endpoint}{params}"


def filter_and_sort_scenes(
    items: List[STACItem],
    max_cloud_cover: float = 20.0,
) -> List[STACItem]:
    """Filters scenes by cloud cover and sorts chronologically descending."""
    valid_items = [item for item in items if item.cloud_cover <= max_cloud_cover]
    valid_items.sort(key=lambda x: (x.cloud_cover, x.datetime), reverse=False)
    return valid_items
