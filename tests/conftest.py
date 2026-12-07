import os
import pytest

os.environ["PROJ_NETWORK"] = "OFF"


@pytest.fixture(autouse=True)
def enforce_offline_environment(monkeypatch):
    """Guarantees zero external network calls for PROJ datum grids during test runs."""
    monkeypatch.setenv("PROJ_NETWORK", "OFF")