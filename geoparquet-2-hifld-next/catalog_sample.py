from typing import TypedDict


class Candidate(TypedDict):
    id: str
    dataset: str
    geometry_type: str | None
    features: int
    bytes: int
    href: str


def single_file_candidate(collection: dict) -> Candidate | None:
    parquet = [a for a in collection["assets"].values() if a.get("type") == "application/vnd.apache.parquet"]
    if len(parquet) != 1:
        return None
    asset = parquet[0]
    return {
        "id": collection["id"],
        "dataset": collection["id"].split("/")[1],
        "geometry_type": collection.get("hifld:geometry_type"),
        "features": collection.get("hifld:feature_count") or 0,
        "bytes": asset["file:size"],
        "href": asset["href"],
    }
