from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class EngineConfig:
    crs_metric: str = "EPSG:31982"      # SIRGAS 2000 / UTM zone 22S (planar meters)
    h3_resolution: int = 7              # ~5.16 km^2 per hexagon
    area_epsilon_rel: float = 1e-6      # Relative tolerance for area conservation
    sliver_area_min_m2: float = 50.0    # Minimum valid parcel area in square meters
    iou_match_threshold: float = 0.65
    hausdorff_max_m: float = 25.0
    default_seed: int = 42
    data_dir: Path = Path("data")