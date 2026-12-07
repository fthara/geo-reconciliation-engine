# Geospatial Reconciliation & Parcel Deduplication Engine

Deterministic, 100% offline data engineering pipeline for resolving topological conflicts, deduplicating agricultural field boundaries across multi-source inputs (satellite, harvester telemetry, registry), and tracking multi-season parcel lineage via spatial SCD Type 2.

## Architecture (Medallion + H3 Partitioning)
- **Bronze**: Raw ingested geometries partitioned by H3 index (`Parquet`).
- **Silver**: Topologically repaired geometries (`make_valid`) and sliver-filtered parcels.
- **Gold**: Overlap-free, area-conserving canonical parcels with spatial SCD Type 2 lineage (`UNCHANGED`, `DRIFT_ADJUSTED`, `SPLIT`, `MERGE`, `NEW`).

## Offline Execution
```bash
uv sync
make test
```

## 3. Código Base (`src/geo_engine/`)

### `src/geo_engine/__init__.py`

```python
"""Geospatial Reconciliation and Deduplication Engine."""

__version__ = "0.1.0"
```