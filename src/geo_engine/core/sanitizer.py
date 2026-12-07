import geopandas as gpd
from shapely.geometry import MultiPolygon, Polygon
from shapely.validation import make_valid

from geo_engine.config import EngineConfig


def sanitize_geometries(gdf: gpd.GeoDataFrame, cfg: EngineConfig) -> gpd.GeoDataFrame:
    """Repairs invalid geometries and filters out sub-threshold slivers."""
    if gdf.empty:
        return gdf.copy()

    cleaned = gdf.copy()

    def _repair(geom):
        if geom is None or geom.is_empty:
            return None
        valid_g = make_valid(geom) if not geom.is_valid else geom
        if valid_g.geom_type == "GeometryCollection":
            polys = [g for g in valid_g.geoms if isinstance(g, (Polygon, MultiPolygon))]
            if not polys:
                return None
            valid_g = MultiPolygon(polys) if len(polys) > 1 else polys[0]
        return valid_g

    cleaned["geometry"] = cleaned["geometry"].apply(_repair)
    cleaned = cleaned.dropna(subset=["geometry"]).copy()
    return cleaned[cleaned.geometry.area >= cfg.sliver_area_min_m2].reset_index(drop=True)