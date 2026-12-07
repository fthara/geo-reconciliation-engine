import hashlib
import geopandas as gpd

from geo_engine.config import EngineConfig


def compute_geom_sha256(geom) -> str:
    """Computes a deterministic SHA-256 hash over normalized WKB geometry."""
    return hashlib.sha256(geom.normalize().wkb).hexdigest()


def reconcile_lineage_scd2(
    prev_gold: gpd.GeoDataFrame,
    curr_silver: gpd.GeoDataFrame,
    valid_from: str,
    cfg: EngineConfig,
) -> gpd.GeoDataFrame:
    """
    Placeholder interface for spatial Entity Resolution (IoU + Hausdorff)
    and SCD Type 2 lineage tracking across agricultural seasons.
    """
    records = []
    for _, row in curr_silver.iterrows():
        geom_hash = compute_geom_sha256(row.geometry)
        sk_seed = f"{row['farm_id']}|{row['source_parcel_id']}|{valid_from}|{geom_hash[:12]}"
        parcel_sk = hashlib.sha256(sk_seed.encode()).hexdigest()[:16]

        records.append({
            "parcel_sk": parcel_sk,
            "farm_id": row["farm_id"],
            "source_parcel_id": row["source_parcel_id"],
            "parent_parcel_sks": None,
            "lineage_event": "NEW",
            "valid_from": valid_from,
            "valid_to": None,
            "is_current": True,
            "area_m2": round(row.geometry.area, 4),
            "geom_sha256": geom_hash,
            "h3_index": row["h3_index"],
            "geometry": row.geometry,
        })

    return gpd.GeoDataFrame(records, crs=curr_silver.crs)