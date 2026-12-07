import geopandas as gpd

from geo_engine.config import EngineConfig
from geo_engine.core.sanitizer import sanitize_geometries
from geo_engine.core.spatial_graph import reconcile_lineage_scd2
from geo_engine.core.topology_solver import resolve_overlaps


class ReconciliationPipeline:
    """End-to-end offline Bronze -> Silver -> Gold geospatial orchestration."""

    def __init__(self, config: EngineConfig = EngineConfig()):
        self.cfg = config

    def run_batch(
        self,
        bronze_gdf: gpd.GeoDataFrame,
        prev_gold_gdf: gpd.GeoDataFrame | None,
        valid_from: str,
    ) -> tuple[gpd.GeoDataFrame, gpd.GeoDataFrame]:
        silver_gdf = sanitize_geometries(bronze_gdf, self.cfg)
        resolved_gdf = resolve_overlaps(silver_gdf, self.cfg)

        if prev_gold_gdf is None:
            prev_gold_gdf = resolved_gdf.iloc[0:0].copy()

        gold_gdf = reconcile_lineage_scd2(prev_gold_gdf, resolved_gdf, valid_from, self.cfg)
        return silver_gdf, gold_gdf