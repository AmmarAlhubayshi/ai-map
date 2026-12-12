import unittest

from district_agent.stac_processor import (
    STACAsset,
    STACItem,
    calculate_ndbi,
    calculate_ndvi,
    calculate_ndwi,
    calculate_savi,
    filter_and_sort_scenes,
    generate_titiler_tile_url,
    interpret_ndbi,
    interpret_ndvi,
    interpret_ndwi,
    safe_normalized_difference,
    validate_stac_item,
)


class TestSTACProcessor(unittest.TestCase):
    def test_safe_normalized_difference(self):
        # Normal
        self.assertAlmostEqual(safe_normalized_difference(0.8, 0.2), 0.6)
        # Zero denominator
        self.assertEqual(safe_normalized_difference(0.0, 0.0), 0.0)
        # Clamped limits
        self.assertEqual(safe_normalized_difference(10.0, -1.0), 1.0)

    def test_multispectral_indices(self):
        # NDVI: NIR > RED -> Healthy vegetation
        ndvi = calculate_ndvi(nir=0.6, red=0.1)
        self.assertAlmostEqual(ndvi, (0.6 - 0.1) / (0.6 + 0.1), places=4)
        interp_ndvi = interpret_ndvi(ndvi)
        self.assertEqual(interp_ndvi["category"], "dense_vegetation")

        # NDWI: GREEN > NIR -> Water body
        ndwi = calculate_ndwi(green=0.5, nir=0.1)
        self.assertGreater(ndwi, 0.2)
        interp_ndwi = interpret_ndwi(ndwi)
        self.assertTrue(interp_ndwi["is_water"])

        # NDBI: SWIR > NIR -> Built-up
        ndbi = calculate_ndbi(swir=0.5, nir=0.3)
        self.assertGreater(ndbi, 0.1)
        interp_ndbi = interpret_ndbi(ndbi)
        self.assertTrue(interp_ndbi["is_built_up"])

        # SAVI
        savi = calculate_savi(nir=0.5, red=0.2, l=0.5)
        self.assertGreater(savi, 0.0)

    def test_validate_stac_item_valid(self):
        valid_json = {
            "type": "Feature",
            "id": "S2A_MSIL2A_20261014_T38SMB",
            "bbox": [46.0, 24.0, 47.0, 25.0],
            "geometry": {
                "type": "Polygon",
                "coordinates": [[[46, 24], [47, 24], [47, 25], [46, 25], [46, 24]]],
            },
            "properties": {
                "datetime": "2026-10-14T07:45:00Z",
                "platform": "sentinel-2a",
                "eo:cloud_cover": 4.5,
            },
            "assets": {
                "B04": {"href": "https://example.com/B04.tif", "type": "image/tiff"},
                "B08": {"href": "https://example.com/B08.tif", "type": "image/tiff"},
            },
        }
        is_valid, errors = validate_stac_item(valid_json)
        self.assertTrue(is_valid)
        self.assertEqual(len(errors), 0)

    def test_validate_stac_item_invalid(self):
        invalid_json = {"type": "NotAFeature"}
        is_valid, errors = validate_stac_item(invalid_json)
        self.assertFalse(is_valid)
        self.assertGreater(len(errors), 0)

    def test_generate_titiler_url(self):
        item = STACItem(
            id="S2A_test",
            bbox=[46.0, 24.0, 47.0, 25.0],
            geometry={},
            datetime="2026-10-14T00:00:00Z",
            platform="sentinel-2a",
            instruments=["msi"],
            cloud_cover=2.0,
            assets={"B04": STACAsset(href="http://example.com/b4.tif")},
        )
        url = generate_titiler_tile_url(item, expression="(b8-b4)/(b8+b4)", colormap_name="viridis")
        self.assertIn("item=S2A_test", url)
        self.assertIn("colormap_name=viridis", url)

    def test_filter_and_sort_scenes(self):
        item1 = STACItem("1", [], {}, "2026-10-10", "s2", [], 15.0, {})
        item2 = STACItem("2", [], {}, "2026-10-12", "s2", [], 2.0, {})
        item3 = STACItem("3", [], {}, "2026-10-13", "s2", [], 55.0, {})

        filtered = filter_and_sort_scenes([item1, item2, item3], max_cloud_cover=20.0)
        self.assertEqual(len(filtered), 2)
        # Lowest cloud cover first
        self.assertEqual(filtered[0].id, "2")
        self.assertEqual(filtered[1].id, "1")


if __name__ == "__main__":
    unittest.main()
