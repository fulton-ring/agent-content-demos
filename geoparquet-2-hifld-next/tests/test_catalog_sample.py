import json
import unittest
from pathlib import Path

from catalog_sample import single_file_candidate


class CatalogSampleTest(unittest.TestCase):
    def test_partitioned_collection_is_not_a_single_file_workload(self) -> None:
        collection = json.loads((Path(__file__).parent / "fixtures/water-lines-collection.json").read_text())
        self.assertEqual(collection["hifld:feature_count"], 6_130_593)
        self.assertEqual(sum(a["type"] == "application/vnd.apache.parquet" for a in collection["assets"].values()), 56)
        self.assertIsNone(single_file_candidate(collection))

    def test_single_file_keeps_its_count_and_ignores_other_formats(self) -> None:
        collection = {
            "id": "hifld/example/lines/v1.0.0",
            "hifld:feature_count": 123_456,
            "hifld:geometry_type": "LineString",
            "assets": {
                "gpkg": {"type": "application/geopackage+sqlite3", "href": "example.gpkg", "file:size": 99},
                "parquet": {"type": "application/vnd.apache.parquet", "href": "example.parquet", "file:size": 123},
            },
        }
        candidate = single_file_candidate(collection)
        self.assertIsNotNone(candidate)
        if candidate is not None:
            self.assertEqual(
                (candidate["features"], candidate["bytes"], candidate["href"]), (123_456, 123, "example.parquet")
            )

    def test_collection_without_parquet_is_not_a_candidate(self) -> None:
        self.assertIsNone(single_file_candidate({"assets": {}}))


if __name__ == "__main__":
    unittest.main()
