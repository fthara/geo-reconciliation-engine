import geopandas as gpd
import h3
import numpy as np
from pyproj import Transformer
from shapely.geometry import box

from geo_engine.config import EngineConfig


class DeterministicFarmSimulator:
    """Deterministic generator for synthetic agricultural parcels and controlled mutations."""

    def __init__(self, config: EngineConfig = EngineConfig(), seed: int | None = None):
        self.cfg = config
        self.rng = np.random.default_rng(seed if seed is not None else config.default_seed)
        self._to_wgs84 = Transformer.from_crs(self.cfg.crs_metric, "EPSG:4326", always_xy=True)

    def compute_h3_index(self, geom) -> str:
        centroid = geom.centroid
        lon, lat = self._to_wgs84.transform(centroid.x, centroid.y)
        return h3.latlng_to_cell(lat, lon, self.cfg.h3_resolution)

    def generate_base_farm(
        self, farm_id: str = "FARM_001", origin_x: float = 700000.0, origin_y: float = 7500000.0
    ) -> gpd.GeoDataFrame:
        """Creates a baseline 2x2 grid of contiguous 25 ha parcels (100 ha total)."""
        parcels = [
            ("PARCEL_A", box(origin_x, origin_y, origin_x + 500, origin_y + 500)),
            ("PARCEL_B", box(origin_x + 500, origin_y, origin_x + 1000, origin_y + 500)),
            ("PARCEL_C", box(origin_x, origin_y + 500, origin_x + 500, origin_y + 1000)),
            ("PARCEL_D", box(origin_x + 500, origin_y + 500, origin_x + 1000, origin_y + 1000)),
        ]
        records = [
            {
                "farm_id": farm_id,
                "source_parcel_id": pid,
                "season": "2024/2025",
                "source_system": "CAR_REGISTRY",
                "h3_index": self.compute_h3_index(geom),
                "geometry": geom,
            }
            for pid, geom in parcels
        ]
        return gpd.GeoDataFrame(records, crs=self.cfg.crs_metric)