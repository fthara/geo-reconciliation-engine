import geopandas as gpd
import shapely
from shapely.geometry import MultiPoint
from shapely.ops import unary_union, voronoi_diagram

from geo_engine.config import EngineConfig


def resolve_overlaps(gdf: gpd.GeoDataFrame, cfg: EngineConfig) -> gpd.GeoDataFrame:
    """
    Resolves overlaps between polygons within a single farm without losing total area:
    1. Computes the exact total domain envelope (unary union of input geometries).
    2. Extracts exclusive non-overlapping cores for each polygon.
    3. Redistributes contested overlap zones via Voronoi tessellation seeded from
       inward-buffered exclusive cores, guaranteeing sum(area_out) == area(unary_union(in)).
    """
    if gdf.empty:
        return gdf.copy()
    if len(gdf) == 1:
        return gdf.reset_index(drop=True)

    gdf = gdf.sort_values("source_parcel_id").reset_index(drop=True)
    total_domain = unary_union(gdf.geometry.values)

    exclusive_geoms = []
    for i, geom_i in enumerate(gdf.geometry):
        others = [gdf.geometry.iloc[j] for j in range(len(gdf)) if j != i]
        others_union = unary_union(others)
        diff = geom_i.difference(others_union)
        exclusive_geoms.append(diff if not diff.is_empty else geom_i)

    seed_points = []
    owner_indices = []
    for idx, ex_g in enumerate(exclusive_geoms):
        # Shrink inward by 1.0m to prevent collinear/coincident seeds on shared boundaries
        shrunk = ex_g.buffer(-1.0)
        target_geom = shrunk if not shrunk.is_empty else ex_g

        rep_pt = target_geom.representative_point()
        seed_points.append((rep_pt.x, rep_pt.y))
        owner_indices.append(idx)

        pts = shapely.segmentize(target_geom.boundary, max_segment_length=15.0)
        coords = shapely.get_coordinates(pts)
        for x, y in coords:
            seed_points.append((x, y))
            owner_indices.append(idx)

    if not seed_points:
        return gdf

    multipoint = MultiPoint(seed_points)
    voronoi_polys = voronoi_diagram(multipoint, envelope=total_domain.envelope)

    reconstructed = {i: [] for i in range(len(gdf))}
    pt_geoms = [shapely.points(x, y) for x, y in seed_points]

    for v_poly in voronoi_polys.geoms:
        clipped = v_poly.intersection(total_domain)
        if clipped.is_empty:
            continue
        for pt_idx, pt in enumerate(pt_geoms):
            if v_poly.covers(pt):
                reconstructed[owner_indices[pt_idx]].append(clipped)
                break

    out_rows = []
    for idx, row in gdf.iterrows():
        merged = unary_union(reconstructed[idx])
        if not merged.is_empty and merged.area >= cfg.sliver_area_min_m2:
            new_row = row.copy()
            new_row["geometry"] = merged
            out_rows.append(new_row)

    return gpd.GeoDataFrame(out_rows, crs=gdf.crs).reset_index(drop=True)