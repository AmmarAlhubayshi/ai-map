import math
import unittest

from district_agent.geo_utils import (
    calculate_network_connectivity,
    compute_bearing_deg,
    compute_geodesic_polygon_area_km2,
    compute_polygon_bbox,
    generate_great_circle_arc,
    haversine_distance_m,
    interpolate_great_circle_point,
    perpendicular_distance_m,
    point_in_polygon,
    simplify_geodesic_line,
    simplify_polygon_geojson,
)


class TestGeoUtils(unittest.TestCase):
    def test_haversine_distance_known_points(self):
        # Riyadh (24.7136, 46.6753) to Jeddah (21.5433, 39.1728) ~ 850 km
        dist = haversine_distance_m(24.7136, 46.6753, 21.5433, 39.1728)
        self.assertGreater(dist, 840_000)
        self.assertLess(dist, 860_000)

    def test_perpendicular_distance(self):
        # Line from (0,0) to (0,2). Point at (1,1) in lon,lat
        # Distance should be approx distance from (1,1) to (0,1)
        start = (0.0, 0.0)
        end = (0.0, 2.0)
        pt = (1.0, 1.0)
        dist = perpendicular_distance_m(pt, start, end)
        self.assertGreater(dist, 100_000)
        self.assertLess(dist, 120_000)

    def test_simplify_geodesic_line(self):
        # Straight line with intermediate redundant collinear point
        coords = [
            [46.0, 24.0],
            [46.5, 24.0],
            [47.0, 24.0],
        ]
        simplified = simplify_geodesic_line(coords, tolerance_meters=100.0)
        self.assertEqual(len(simplified), 2)
        self.assertEqual(simplified[0], [46.0, 24.0])
        self.assertEqual(simplified[1], [47.0, 24.0])

    def test_simplify_polygon_geojson(self):
        poly = {
            "type": "Polygon",
            "coordinates": [
                [
                    [46.0, 24.0],
                    [46.5, 24.0],
                    [47.0, 24.0],
                    [47.0, 25.0],
                    [46.0, 25.0],
                    [46.0, 24.0],
                ]
            ],
        }
        res = simplify_polygon_geojson(poly, tolerance_meters=100.0)
        self.assertEqual(res["type"], "Polygon")
        self.assertEqual(len(res["coordinates"][0]), 5)  # collinear point removed, ring closed

    def test_bbox_and_point_in_polygon(self):
        ring = [
            [46.0, 24.0],
            [47.0, 24.0],
            [47.0, 25.0],
            [46.0, 25.0],
            [46.0, 24.0],
        ]
        bbox = compute_polygon_bbox(ring)
        self.assertEqual(bbox, (46.0, 24.0, 47.0, 25.0))

        # Inside
        self.assertTrue(point_in_polygon(46.5, 24.5, ring, bbox))
        # Outside bbox
        self.assertFalse(point_in_polygon(48.0, 24.5, ring, bbox))
        # Outside polygon
        self.assertFalse(point_in_polygon(45.5, 24.5, ring, bbox))

    def test_compute_geodesic_polygon_area(self):
        # 1 deg by 1 deg near equator is approx 111 km * 111 km ~ 12,300 km2
        equator_box = [
            [0.0, 0.0],
            [1.0, 0.0],
            [1.0, 1.0],
            [0.0, 1.0],
            [0.0, 0.0],
        ]
        area = compute_geodesic_polygon_area_km2(equator_box)
        self.assertGreater(area, 12_000)
        self.assertLess(area, 12_600)

    def test_calculate_network_connectivity(self):
        res = calculate_network_connectivity(nodes_count=10, edges_count=15, intersection_nodes_count=8)
        self.assertIn("gamma_index", res)
        self.assertIn("connectivity_grade", res)
        self.assertGreater(res["connectivity_grade"], 0.0)

    def test_bearing_and_great_circle_interpolation(self):
        # Heading north
        bearing = compute_bearing_deg(0.0, 0.0, 10.0, 0.0)
        self.assertAlmostEqual(bearing, 0.0, delta=1e-3)

        # Midpoint of (0,0) and (0,10)
        mid_lat, mid_lon = interpolate_great_circle_point(0.0, 0.0, 0.0, 10.0, 0.5)
        self.assertAlmostEqual(mid_lat, 0.0, delta=1e-2)
        self.assertAlmostEqual(mid_lon, 5.0, delta=1e-2)

        # Generate arc
        arc = generate_great_circle_arc(24.7, 46.6, 21.5, 39.1, num_points=10)
        self.assertEqual(len(arc), 10)
        self.assertAlmostEqual(arc[0][0], 24.7, delta=1e-3)
        self.assertAlmostEqual(arc[-1][0], 21.5, delta=1e-3)


if __name__ == "__main__":
    unittest.main()
