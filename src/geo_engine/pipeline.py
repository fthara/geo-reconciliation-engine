from pathlib import Path
import shutil
import geopandas as gpd

from geo_engine.config import EngineConfig
from geo_engine.core.sanitizer import sanitize_geometries
from geo_engine.core.spatial_graph import reconcile_lineage_scd2
from geo_engine.core.topology_solver import resolve_overlaps


class ReconciliationPipeline:
    """End-to-end offline Bronze -> Silver -> Gold geospatial orchestration."""

    def __init__(self, config: EngineConfig = EngineConfig()):
        self.cfg = config

    def write_partitioned_parquet(self, gdf: gpd.GeoDataFrame, layer: str) -> Path:
        """Writes GeoParquet partitioned deterministically by h3_index."""
        target_dir = self.cfg.data_dir / layer
        if target_dir.exists():
            shutil.rmtree(target_dir)
        target_dir.mkdir(parents=True, exist_ok=True)

        for h3_val, partition_df in gdf.groupby("h3_index", sort=True):
            part_dir = target_dir / f"h3_index={h3_val}"
            part_dir.mkdir(parents=True, exist_ok=True)
            partition_df.sort_values("source_parcel_id").to_parquet(
                part_dir / "part-0.parquet", index=False
            )
        return target_dir

    def read_partitioned_parquet(self, layer: str, h3_index: str | None = None) -> gpd.GeoDataFrame:
        """Reads GeoParquet partitions offline."""
        target_dir = self.cfg.data_dir / layer
        if h3_index:
            part_file = target_dir / f"h3_index={h3_index}" / "part-0.parquet"
            return gpd.read_parquet(part_file)

        files = sorted(target_dir.glob("h3_index=*/part-0.parquet"))
        if not files:
            return gpd.GeoDataFrame(crs=self.cfg.crs_metric)
        frames = [gpd.read_parquet(f) for f in files]
        return gpd.GeoDataFrame(gpd.pd.concat(frames, ignore_index=True), crs=self.cfg.crs_metric)

    def run_batch(
        self,
        bronze_gdf: gpd.GeoDataFrame,
        prev_gold_gdf: gpd.GeoDataFrame | None,
        valid_from: str,
        persist: bool = False,
    ) -> tuple[gpd.GeoDataFrame, gpd.GeoDataFrame]:
        silver_gdf = sanitize_geometries(bronze_gdf, self.cfg)
        resolved_gdf = resolve_overlaps(silver_gdf, self.cfg)

        if prev_gold_gdf is None:
            prev_gold_gdf = resolved_gdf.iloc[0:0].copy()

        gold_gdf = reconcile_lineage_scd2(prev_gold_gdf, resolved_gdf, valid_from, self.cfg)

        if persist:
            self.write_partitioned_parquet(bronze_gdf, "bronze")
            self.write_partitioned_parquet(silver_gdf, "silver")
            self.write_partitioned_parquet(gold_gdf, "gold")

        return silver_gdf, gold_gdf