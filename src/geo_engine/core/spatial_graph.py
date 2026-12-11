import hashlib
import networkx as nx
import geopandas as gpd
from shapely import hausdorff_distance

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
    Performs spatial Entity Resolution (IoU + Hausdorff distance) and emits SCD Type 2 records.
    Classifies lineage transitions: UNCHANGED, DRIFT_ADJUSTED, SPLIT, MERGE, NEW.
    """
    graph = nx.Graph()

    active_prev = (
        prev_gold[prev_gold["is_current"]].reset_index(drop=True)
        if not prev_gold.empty and "is_current" in prev_gold.columns
        else prev_gold.reset_index(drop=True)
    )

    for idx_p, row_p in active_prev.iterrows():
        graph.add_node(f"P_{idx_p}", side="prev", data=row_p)

    for idx_c, row_c in curr_silver.iterrows():
        graph.add_node(f"C_{idx_c}", side="curr", data=row_c)

    if not active_prev.empty:
        sindex = active_prev.sindex
        for idx_c, row_c in curr_silver.iterrows():
            geom_c = row_c.geometry
            candidates = list(sindex.intersection(geom_c.bounds))
            for idx_p in candidates:
                geom_p = active_prev.geometry.iloc[idx_p]
                inter_area = geom_c.intersection(geom_p).area
                if inter_area <= 0:
                    continue
                union_area = geom_c.union(geom_p).area
                iou = inter_area / union_area
                overlap_ratio_c = inter_area / geom_c.area
                h_dist = hausdorff_distance(geom_c, geom_p)

                if (
                    iou >= cfg.iou_match_threshold
                    or overlap_ratio_c >= 0.70
                    or h_dist <= cfg.hausdorff_max_m
                ):
                    graph.add_edge(
                        f"P_{idx_p}",
                        f"C_{idx_c}",
                        iou=round(iou, 6),
                        overlap_ratio=round(overlap_ratio_c, 6),
                        hausdorff_m=round(h_dist, 3),
                    )

    new_records = []
    superseded_sks = set()

    for idx_c, row_c in curr_silver.iterrows():
        c_node = f"C_{idx_c}"
        neighbors = list(graph.neighbors(c_node))
        parent_ids = [graph.nodes[n]["data"]["parcel_sk"] for n in neighbors]

        if len(parent_ids) == 0:
            lineage_event = "NEW"
        elif len(parent_ids) == 1:
            p_node = neighbors[0]
            p_children = list(graph.neighbors(p_node))
            if len(p_children) > 1:
                lineage_event = "SPLIT"
                superseded_sks.update(parent_ids)
            else:
                edge_iou = graph.edges[p_node, c_node]["iou"]
                if edge_iou > 0.999:
                    lineage_event = "UNCHANGED"
                else:
                    lineage_event = "DRIFT_ADJUSTED"
                    superseded_sks.update(parent_ids)
        else:
            lineage_event = "MERGE"
            superseded_sks.update(parent_ids)

        geom_hash = compute_geom_sha256(row_c.geometry)
        sk_seed = f"{row_c['farm_id']}|{row_c['source_parcel_id']}|{valid_from}|{geom_hash[:12]}"
        parcel_sk = hashlib.sha256(sk_seed.encode()).hexdigest()[:16]

        new_records.append({
            "parcel_sk": parcel_sk,
            "farm_id": row_c["farm_id"],
            "source_parcel_id": row_c["source_parcel_id"],
            "parent_parcel_sks": ",".join(sorted(parent_ids)) if parent_ids else None,
            "lineage_event": lineage_event,
            "valid_from": valid_from,
            "valid_to": None,
            "is_current": True,
            "area_m2": round(row_c.geometry.area, 4),
            "geom_sha256": geom_hash,
            "h3_index": row_c["h3_index"],
            "geometry": row_c.geometry,
        })

    new_gold_gdf = gpd.GeoDataFrame(new_records, crs=curr_silver.crs)

    if active_prev.empty:
        return new_gold_gdf

    # Expire unmatched prior parcels whose footprint was superseded by a NEW polygon (>30% overlap)
    for idx_p, row_p in active_prev.iterrows():
        p_sk = row_p["parcel_sk"]
        if p_sk in superseded_sks:
            continue
        p_node = f"P_{idx_p}"
        if len(list(graph.neighbors(p_node))) == 0:
            for _, row_new in new_gold_gdf[new_gold_gdf["lineage_event"] == "NEW"].iterrows():
                inter_area = row_p.geometry.intersection(row_new.geometry).area
                if inter_area / row_p.geometry.area >= 0.30:
                    superseded_sks.add(p_sk)
                    break

    historical_prev = prev_gold.copy()
    mask_close = historical_prev["is_current"] & historical_prev["parcel_sk"].isin(superseded_sks)
    historical_prev.loc[mask_close, "valid_to"] = valid_from
    historical_prev.loc[mask_close, "is_current"] = False

    unchanged_sks = {
        r["parent_parcel_sks"]
        for r in new_records
        if r["lineage_event"] == "UNCHANGED" and r["parent_parcel_sks"]
    }
    filtered_new = new_gold_gdf[
        ~new_gold_gdf["parent_parcel_sks"].isin(unchanged_sks)
    ].copy()

    combined = gpd.pd.concat([historical_prev, filtered_new], ignore_index=True)
    return gpd.GeoDataFrame(combined, crs=curr_silver.crs)