from geo_engine.config import EngineConfig
from geo_engine.pipeline import ReconciliationPipeline
from geo_engine.synthetic.generator import DeterministicFarmSimulator


def test_pipeline_bootstrap_smoke():
    """Verifies offline environment, synthetic generation, and Bronze->Silver->Gold flow."""
    cfg = EngineConfig()
    simulator = DeterministicFarmSimulator(cfg, seed=42)
    pipeline = ReconciliationPipeline(cfg)

    bronze_gdf = simulator.generate_base_farm(farm_id="FARM_001")
    silver_gdf, gold_gdf = pipeline.run_batch(bronze_gdf, prev_gold_gdf=None, valid_from="2024-09-01")

    assert len(bronze_gdf) == 4
    assert len(silver_gdf) == 4
    assert len(gold_gdf) == 4
    assert gold_gdf["is_current"].all()
    assert gold_gdf["geom_sha256"].nunique() == 4
    assert abs(gold_gdf["area_m2"].sum() - 1_000_000.0) < 1e-3