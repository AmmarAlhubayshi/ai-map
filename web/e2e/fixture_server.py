"""Run the real platform server with recorded-style fake upstreams for end-to-end tests.

Usage: PYTHONPATH=src python web/e2e/fixture_server.py 8765
No network access is used: Nominatim, Overpass, STAC and Ollama are replaced by fixtures.
"""
import json
import random
import sys
from pathlib import Path

from district_agent.server import Platform, RateLimiter, TTLCache, make_server, ApiError

POLY = {"type": "Polygon", "coordinates": [[[46.668, 24.684], [46.684, 24.679], [46.702, 24.686], [46.706, 24.700],
                                            [46.699, 24.714], [46.680, 24.716], [46.667, 24.705], [46.668, 24.684]]]}


def inside(x, y):
    ring, c, j = POLY["coordinates"][0], False, len(POLY["coordinates"][0]) - 1
    for i in range(len(ring)):
        (xi, yi), (xj, yj) = ring[i], ring[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            c = not c
        j = i
    return c


def elements():
    rnd, out, i = random.Random(7), [], 1
    for key, value, n in [("amenity", "clinic", 14), ("amenity", "pharmacy", 9), ("amenity", "school", 11),
                          ("shop", "supermarket", 13), ("shop", "convenience", 10), ("highway", "bus_stop", 22)]:
        made = 0
        while made < n:
            x, y = 46.667 + rnd.random() * 0.04, 24.679 + rnd.random() * 0.037
            if inside(x, y):
                out.append({"type": "node", "id": i, "lon": x, "lat": y, "tags": {key: value, "name": f"{value} {made}"}})
                i, made = i + 1, made + 1
    for x, y in [(46.684, 24.697), (46.696, 24.706)]:
        out.append({"type": "way", "id": i, "center": {"lon": x, "lat": y}, "tags": {"leisure": "park", "name": "حديقة"}})
        i += 1
    return out


def infrastructure():
    rnd, out = random.Random(11), []
    for i, x in enumerate([46.671 + k * 0.0044 for k in range(8)]):
        tags = {"highway": "tertiary" if i % 3 == 0 else "residential"}
        if i == 0:
            tags["sidewalk"] = "no"
        if i == 2:
            tags.update(lit="no", surface="dirt")
        if i == 4:
            tags["maxspeed"] = "70"
        if i % 2:
            tags["sidewalk"] = "both"
        out.append({"type": "way", "id": 900 + i, "tags": tags,
                    "geometry": [{"lat": 24.682 + j * 0.0015, "lon": x} for j in range(22)]})
    out.append({"type": "node", "id": 990, "lat": 24.6905, "lon": 46.6805, "tags": {"highway": "crossing"}})
    schools = [e for e in elements() if e["tags"].get("amenity") == "school"][:6]
    out += schools
    out.append({"type": "way", "id": 995, "center": {"lat": 24.704, "lon": 46.69}, "tags": {"building": "ruins"}})
    out.append({"type": "way", "id": 996, "center": {"lat": 24.688, "lon": 46.70}, "tags": {"landuse": "construction"}})
    out.append({"type": "count", "id": 0, "tags": {"total": "3612"}})
    out.append({"type": "count", "id": 0, "tags": {"total": "1104"}})
    return out


def sparse_elements():
    # Two clinics only: below the 5-feature floor, so badges must read "insufficient data", not fail.
    return [{"type": "node", "id": 1, "lon": 46.685, "lat": 24.697, "tags": {"amenity": "clinic"}},
            {"type": "node", "id": 2, "lon": 46.690, "lat": 24.700, "tags": {"amenity": "clinic"}}]


def place(osm_id, name):
    return {"osm_type": "relation", "osm_id": osm_id, "display_name": f"{name}، الرياض، السعودية", "name": name,
            "category": "boundary", "type": "suburb", "geojson": POLY}


def fetch(method, url, body, headers, timeout):
    # Phase A state fixtures: "تعطل" fails the geocoder, relation 125 is sparsely mapped, relation 126's
    # Overpass call fails. A failed source must surface as an error, never as an empty (zero) report.
    if "nominatim" in url and "/search" in url and "%D8%AA%D8%B9%D8%B7%D9%84" in url:
        raise ApiError(502, "geocoder unavailable (fixture)")
    if "nominatim" in url and "/search" in url and "%D9%82%D8%B1%D9%8A%D8%A9" in url:
        return json.dumps([place(125, "قرية متفرقة")]).encode()
    if "nominatim" in url and "/search" in url and "%D8%A7%D9%86%D9%82%D8%B7%D8%A7%D8%B9" in url:
        return json.dumps([place(126, "حي انقطاع")]).encode()
    if "overpass" in url and body and b"%28126%29" in body:
        raise ApiError(504, "overpass timeout (fixture)")
    if "overpass" in url and body and b"%28125%29" in body and b"crossing" not in body:
        return json.dumps({"osm3s": {"timestamp_osm_base": "2026-10-12T10:00:00Z"}, "elements": sparse_elements()}).encode()
    if "nominatim" in url and "/search" in url:
        return json.dumps([
            {"osm_type": "relation", "osm_id": 123, "display_name": "العليا، الرياض، منطقة الرياض، السعودية", "name": "العليا",
             "category": "boundary", "type": "suburb", "geojson": POLY},
            {"osm_type": "relation", "osm_id": 124, "display_name": "العليا، الخبر، المنطقة الشرقية، السعودية", "name": "العليا",
             "category": "boundary", "type": "suburb", "geojson": POLY},
        ]).encode()
    if "nominatim" in url and "/reverse" in url:
        return json.dumps({"osm_type": "relation", "osm_id": 123, "display_name": "العليا، الرياض", "name": "العليا",
                           "type": "suburb", "geojson": POLY}).encode()
    if "overpass" in url and body and b"crossing" in body:
        return json.dumps({"osm3s": {"timestamp_osm_base": "2026-10-12T10:00:00Z"}, "elements": infrastructure()}).encode()
    if "overpass" in url:
        return json.dumps({"osm3s": {"timestamp_osm_base": "2026-10-12T10:00:00Z"}, "elements": elements()}).encode()
    if "earth-search" in url:
        feats = [{"id": f"S2B_38RPN_2026{m:02d}", "properties": {"datetime": f"2026-{m:02d}-1{m % 9}T07:32:00Z",
                  "eo:cloud_cover": round(1.5 * m, 1), "platform": "sentinel-2b"},
                  "assets": {"thumbnail": {"href": f"https://sentinel-cogs.s3.us-west-2.amazonaws.com/fixture/{m}.jpg"}}}
                 for m in range(9, 5, -1)]
        return json.dumps({"features": feats}).encode()
    if "/api/chat" in url:
        raise ApiError(502, "upstream unreachable")
    raise ApiError(502, "unexpected upstream in fixture")


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    platform = Platform(fetch=fetch, cache=TTLCache(":memory:"), limiter=RateLimiter(per_minute=600, sleep=lambda s: None),
                        user_agent="DistrictIntelligence/e2e (contact: e2e@example.com)",
                        web_root=Path(__file__).resolve().parents[1])
    server = make_server(platform, port=port)
    print(f"fixture server on {port}", flush=True)
    server.serve_forever()
