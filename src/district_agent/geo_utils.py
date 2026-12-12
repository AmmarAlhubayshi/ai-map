"""Geospatial Processing, Simplification & Spatial Analysis Utilities.

Inspired by:
- OSMnx (Geoff Boeing, MIT License, https://github.com/gboeing/osmnx)
- Turfjs (Turfjs organization, MIT License, https://github.com/Turfjs/turf)
- Douglas-Peucker Algorithm (David Douglas & Thomas Peucker, 1973)

Features:
- Douglas-Peucker geodesic line and polygon simplification.
- Geodesic bounding box calculation and Point-in-Polygon (PIP) with bbox pre-screening.
- Spherical polygon area computation (Geodesic Shoelace formula).
- Street network connectivity metrics (Intersection density and node/edge ratio).
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple


EARTH_RADIUS_METERS = 6371008.8


def haversine_distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Computes exact Great-Circle distance in meters between two lat/lon coordinates."""
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (
        math.sin(dlat / 2.0) ** 2
        + math.cos(math.radians(lat1))
        * math.cos(math.radians(lat2))
        * math.sin(dlon / 2.0) ** 2
    )
    return 2.0 * EARTH_RADIUS_METERS * math.asin(math.sqrt(max(0.0, min(1.0, a))))


def perpendicular_distance_m(
    point: Tuple[float, float],
    line_start: Tuple[float, float],
    line_end: Tuple[float, float],
) -> float:
    """Calculates perpendicular distance in meters from a point (lon, lat) to a geodesic segment."""
    lon, lat = point
    lon1, lat1 = line_start
    lon2, lat2 = line_end

    # Segment length
    seg_len = haversine_distance_m(lat1, lon1, lat2, lon2)
    if seg_len < 1e-6:
        return haversine_distance_m(lat, lon, lat1, lon1)

    # Cross-track distance estimation using planar approximation for local segment
    d13 = haversine_distance_m(lat1, lon1, lat, lon)
    d23 = haversine_distance_m(lat2, lon2, lat, lon)

    # Semi-perimeter for Heron's formula
    s = (seg_len + d13 + d23) / 2.0
    area_sq = max(0.0, s * (s - seg_len) * (s - d13) * (s - d23))
    triangle_area = math.sqrt(area_sq)

    # Height of triangle = 2 * Area / Base
    return (2.0 * triangle_area) / seg_len


def simplify_geodesic_line(
    coords: List[List[float]],
    tolerance_meters: float = 10.0,
) -> List[List[float]]:
    """Simplifies a geodesic polyline using the Douglas-Peucker algorithm.
    
    Inspired by Turf.js (turf-simplify) and OSMnx simplify_graph logic.
    Guarantees retention of end points and drastic reduction of redundant vertices.
    """
    if len(coords) <= 2:
        return coords

    # Find point with maximum distance from segment (start -> end)
    max_dist = 0.0
    max_idx = 0
    start_pt = (coords[0][0], coords[0][1])
    end_pt = (coords[-1][0], coords[-1][1])

    for i in range(1, len(coords) - 1):
        pt = (coords[i][0], coords[i][1])
        d = perpendicular_distance_m(pt, start_pt, end_pt)
        if d > max_dist:
            max_dist = d
            max_idx = i

    # If max distance exceeds tolerance, recursively simplify sub-segments
    if max_dist > tolerance_meters:
        left = simplify_geodesic_line(coords[: max_idx + 1], tolerance_meters)
        right = simplify_geodesic_line(coords[max_idx:], tolerance_meters)
        return left[:-1] + right
    else:
        return [coords[0], coords[-1]]


def simplify_polygon_geojson(
    geometry: Dict[str, Any],
    tolerance_meters: float = 15.0,
) -> Dict[str, Any]:
    """Simplifies a GeoJSON Polygon or MultiPolygon while preserving topological closure."""
    geom_type = geometry.get("type", "")
    coords = geometry.get("coordinates", [])

    if geom_type == "Polygon":
        simplified_rings = []
        for ring in coords:
            if len(ring) < 4:
                simplified_rings.append(ring)
                continue
            is_closed = ring[0] == ring[-1]
            pts = ring[:-1] if is_closed else ring
            simplified = simplify_geodesic_line(pts, tolerance_meters)
            if len(simplified) < 3:
                simplified = pts  # Keep original if simplified below triangle
            if is_closed:
                simplified.append(simplified[0])
            simplified_rings.append(simplified)
        return {"type": "Polygon", "coordinates": simplified_rings}

    elif geom_type == "MultiPolygon":
        simplified_polys = []
        for poly in coords:
            s_poly = simplify_polygon_geojson({"type": "Polygon", "coordinates": poly}, tolerance_meters)
            simplified_polys.append(s_poly["coordinates"])
        return {"type": "MultiPolygon", "coordinates": simplified_polys}

    return geometry


def compute_polygon_bbox(coords: List[List[float]]) -> Tuple[float, float, float, float]:
    """Computes bounding box [min_lon, min_lat, max_lon, max_lat] for a list of coordinates."""
    lons = [c[0] for c in coords]
    lats = [c[1] for c in coords]
    return (min(lons), min(lats), max(lons), max(lats))


def point_in_polygon(lon: float, lat: float, ring: List[List[float]], bbox: Optional[Tuple[float, float, float, float]] = None) -> bool:
    """Determines whether point (lon, lat) lies inside polygon ring using ray-casting with bbox pre-check."""
    if not ring or len(ring) < 3:
        return False

    # Fast Bounding Box pre-filter
    if bbox is not None:
        min_lon, min_lat, max_lon, max_lat = bbox
        if lon < min_lon or lon > max_lon or lat < min_lat or lat > max_lat:
            return False

    # Ray-casting algorithm
    inside = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]

        intersect = ((yi > lat) != (yj > lat)) and (lon < (xj - xi) * (lat - yi) / (yj - yi + 1e-12) + xi)
        if intersect:
            inside = not inside
        j = i

    return inside


def compute_geodesic_polygon_area_km2(ring: List[List[float]]) -> float:
    """Computes spherical surface area in square kilometers using geodesic Shoelace formula."""
    if len(ring) < 3:
        return 0.0

    total = 0.0
    for i in range(len(ring)):
        j = (i + 1) % len(ring)
        p1 = ring[i]
        p2 = ring[j]
        dlon = math.radians(p2[0] - p1[0])
        lat1 = math.radians(p1[1])
        lat2 = math.radians(p2[1])
        total += dlon * (2.0 + math.sin(lat1) + math.sin(lat2))

    area_rad = abs(total) / 2.0
    area_m2 = area_rad * (EARTH_RADIUS_METERS ** 2)
    return area_m2 / 1_000_000.0


def calculate_network_connectivity(
    nodes_count: int,
    edges_count: int,
    intersection_nodes_count: int,
) -> Dict[str, float]:
    """Calculates street network connectivity indicators inspired by OSMnx and Urban Planning standards.
    
    - gamma_index: ratio of actual edges to maximum possible planar edges: E / (3(N - 2))
    - edge_node_ratio: average link density per intersection.
    - intersection_density_ratio: fraction of nodes acting as real multi-way junctions.
    """
    if nodes_count < 3:
        return {
            "gamma_index": 0.0,
            "edge_node_ratio": 0.0,
            "intersection_ratio": 0.0,
            "connectivity_grade": 0.0,
        }

    max_planar_edges = 3.0 * (nodes_count - 2.0)
    gamma = min(1.0, max(0.0, edges_count / max(1.0, max_planar_edges)))
    edge_node = edges_count / max(1.0, nodes_count)
    inter_ratio = intersection_nodes_count / max(1.0, nodes_count)
    
    # Combined connectivity score out of 100
    score = (gamma * 40.0) + (min(2.5, edge_node) / 2.5 * 35.0) + (inter_ratio * 25.0)

    return {
        "gamma_index": round(gamma, 3),
        "edge_node_ratio": round(edge_node, 2),
        "intersection_ratio": round(inter_ratio, 3),
        "connectivity_grade": round(score, 1),
    }


def compute_bearing_deg(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Computes initial geodesic bearing in degrees [0, 360) from point 1 to point 2."""
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dl = math.radians(lon2 - lon1)

    y = math.sin(dl) * math.cos(p2)
    x = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    b = math.degrees(math.atan2(y, x))
    return (b + 360.0) % 360.0


def interpolate_great_circle_point(
    lat1: float, lon1: float,
    lat2: float, lon2: float,
    fraction: float,
) -> Tuple[float, float]:
    """Interpolates intermediate point along Great-Circle arc at fraction [0, 1].
    
    Uses exact spherical trigonometric Slerp.
    Returns (lat, lon) in degrees.
    """
    fraction = max(0.0, min(1.0, fraction))
    if fraction == 0.0:
        return (lat1, lon1)
    if fraction == 1.0:
        return (lat2, lon2)

    p1 = math.radians(lat1)
    l1 = math.radians(lon1)
    p2 = math.radians(lat2)
    l2 = math.radians(lon2)

    # Angular distance
    sin_dp = math.sin((p2 - p1) / 2.0)
    sin_dl = math.sin((l2 - l1) / 2.0)
    a = sin_dp * sin_dp + math.cos(p1) * math.cos(p2) * sin_dl * sin_dl
    d = 2.0 * math.asin(math.sqrt(max(0.0, min(1.0, a))))

    if d < 1e-9:
        return (lat1, lon1)

    sin_d = math.sin(d)
    A = math.sin((1.0 - fraction) * d) / sin_d
    B = math.sin(fraction * d) / sin_d

    x = A * math.cos(p1) * math.cos(l1) + B * math.cos(p2) * math.cos(l2)
    y = A * math.cos(p1) * math.sin(l1) + B * math.cos(p2) * math.sin(l2)
    z = A * math.sin(p1) + B * math.sin(p2)

    lat = math.atan2(z, math.sqrt(x * x + y * y))
    lon = math.atan2(y, x)

    return (math.degrees(lat), math.degrees(lon))


def generate_great_circle_arc(
    lat1: float, lon1: float,
    lat2: float, lon2: float,
    num_points: int = 25,
) -> List[Tuple[float, float]]:
    """Generates a smooth polyline of coordinates along the Great-Circle arc."""
    if num_points < 2:
        num_points = 2
    points = []
    for step in range(num_points):
        f = step / (num_points - 1)
        points.append(interpolate_great_circle_point(lat1, lon1, lat2, lon2, f))
    return points

