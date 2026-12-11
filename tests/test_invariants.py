from shapely.ops import unary_union

from geo_engine.config import EngineConfig
from geo_engine.core.sanitizer import sanitize_geometries
from geo_engine.core.spatial_graph import reconcile_lineage_scd2
from geo_engine.core.topology_solver import resolve_overlaps
from geo_engine.pipeline import ReconciliationPipeline
from geo_engine.synthetic.generator import DeterministicFarmSimulator


def test_area_conservation_invariant():
    """Invariant 1: Consolidated area after overlap resolution is conserved within epsilon."""
    cfg = EngineConfig()
    sim = DeterministicFarmSimulator(cfg, seed=42)
    gt = sim.generate_base_farm()
    noisy = sim.simulate_noisy_telemetry(gt)

    sanitized = sanitize_geometries(noisy, cfg)
    input_total_area = unary_union(sanitized.geometry.values).area

    resolved = resolve_overlaps(sanitized, cfg)
    output_total_area = resolved.geometry.area.sum()

    rel_error = abs(output_total_area - input_total_area) / input_total_area
    assert rel_error < cfg.area_epsilon_rel, f"Area conservation violated: {rel_error}"


def test_zero_residual_overlaps_in_gold():
    """Invariant 2: Zero pairwise overlaps in resolved parcels."""
    cfg = EngineConfig()
    sim = DeterministicFarmSimulator(cfg, seed=42)
    gt = sim.generate_base_farm()
    noisy = sim.simulate_noisy_telemetry(gt)

    sanitized = sanitize_geometries(noisy, cfg)
    resolved = resolve_overlaps(sanitized, cfg)

    n = len(resolved)
    for i in range(n):
        for j in range(i + 1, n):
            inter_area = resolved.geometry.iloc[i].intersection(resolved.geometry.iloc[j]).area
            assert inter_area < 1e-4, f"Residual overlap between {i} and {j}: {inter_area} m^2"


def test_scd2_lineage_and_sha256_idempotency(tmp_path):
    """Invariants 3 & 4: Deterministic SHA-256 hashes and accurate SCD2 lineage events."""
    cfg = EngineConfig(data_dir=tmp_path)
    sim = DeterministicFarmSimulator(cfg, seed=99)
    pipeline = ReconciliationPipeline(cfg)

    gt = sim.generate_base_farm()
    _, gold_t0 = pipeline.run_batch(gt, prev_gold_gdf=None, valid_from="2024-09-01", persist=True)

    noisy_t1 = sim.simulate_noisy_telemetry(gt, season="2025/2026")
    _, gold_t1_a = pipeline.run_batch(noisy_t1, prev_gold_gdf=gold_t0, valid_from="2025-09-01", persist=True)
    _, gold_t1_b = pipeline.run_batch(noisy_t1, prev_gold_gdf=gold_t0, valid_from="2025-09-01", persist=False)

    current_a = gold_t1_a[gold_t1_a["is_current"]].sort_values("source_parcel_id")
    current_b = gold_t1_b[gold_t1_b["is_current"]].sort_values("source_parcel_id")

    assert list(current_a["geom_sha256"]) == list(current_b["geom_sha256"])
    assert "SPLIT" in set(current_a["lineage_event"])
    assert "DRIFT_ADJUSTED" in set(current_a["lineage_event"])
    assert (gold_t1_a[~gold_t1_a["is_current"]]["valid_to"] == "2025-09-01").all()