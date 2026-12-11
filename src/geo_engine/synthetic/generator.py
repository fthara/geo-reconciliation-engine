import geopandas as gpd
import h3
import numpy as np
from pyproj import Transformer
from shapely.affinity import rotate, translate
from shapely.geometry import Polygon, box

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

    def simulate_noisy_telemetry(
        self, gt_gdf: gpd.GeoDataFrame, season: str = "2025/2026"
    ) -> gpd.GeoDataFrame:
        """
        Applies realistic agricultural field mutations across seasons:
        1. Parcel split into two sub-parcels with intentional overlap
        2. GPS drift (translation and minor rotation)
        3. Self-intersecting polygon (bowtie topology corruption)
        4. Deterministic boundary noise + micro-sliver artifact
        """
        mutated_records = []

        for idx, row in gt_gdf.iterrows():
            geom = row.geometry
            pid = row["source_parcel_id"]

            if idx == 0:
                minx, miny, maxx, maxy = geom.bounds
                mid_x = (minx + maxx) / 2
                p1 = box(minx, miny, mid_x + 4.0, maxy)
                p2 = box(mid_x - 4.0, miny, maxx, maxy)
                for sub_i, sub_g in enumerate([p1, p2], start=1):
                    mutated_records.append({
                        "farm_id": row["farm_id"],
                        "source_parcel_id": f"{pid}_SUB{sub_i}",
                        "season": season,
                        "source_system": "HARVESTER_TELEMETRY",
                        "h3_index": self.compute_h3_index(sub_g),
                        "geometry": sub_g,
                    })

            elif idx == 1:
                drifted = translate(geom, xoff=3.5, yoff=-2.0)
                drifted = rotate(drifted, angle=0.4, origin="centroid")
                mutated_records.append({
                    "farm_id": row["farm_id"],
                    "source_parcel_id": f"{pid}_GPS",
                    "season": season,
                    "source_system": "HARVESTER_TELEMETRY",
                    "h3_index": self.compute_h3_index(drifted),
                    "geometry": drifted,
                })

            elif idx == 2:
                minx, miny, maxx, maxy = geom.bounds
                bowtie = Polygon([
                    (minx, miny),
                    (maxx, maxy),
                    (minx, maxy),
                    (maxx, miny),
                    (minx, miny),
                ])
                mutated_records.append({
                    "farm_id": row["farm_id"],
                    "source_parcel_id": f"{pid}_CORRUPT",
                    "season": season,
                    "source_system": "SATELLITE_NDVI",
                    "h3_index": self.compute_h3_index(geom),
                    "geometry": bowtie,
                })

            else:
                dx, dy = self.rng.uniform(-2.0, 2.0, size=2)
                shifted = translate(geom, xoff=float(dx), yoff=float(dy))
                mutated_records.append({
                    "farm_id": row["farm_id"],
                    "source_parcel_id": f"{pid}_SAT",
                    "season": season,
                    "source_system": "SATELLITE_NDVI",
                    "h3_index": self.compute_h3_index(shifted),
                    "geometry": shifted,
                })
                # Inject a sub-threshold sliver artifact (20 m^2 < 50 m^2 limit)
                minx, miny, _, _ = shifted.bounds
                sliver = box(minx, miny, minx + 4.0, miny + 5.0)
                mutated_records.append({
                    "farm_id": row["farm_id"],
                    "source_parcel_id": f"{pid}_SLIVER",
                    "season": season,
                    "source_system": "SATELLITE_NDVI",
                    "h3_index": self.compute_h3_index(sliver),
                    "geometry": sliver,
                })

        return gpd.GeoDataFrame(mutated_records, crs=self.cfg.crs_metric)