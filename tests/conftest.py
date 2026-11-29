import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))


@pytest.fixture(autouse=True)
def _local_engine_by_default(monkeypatch, request):
    """Never call the paid API by accident: a developer may have
    ANTHROPIC_API_KEY set. Tests that want Claude pass engine="claude" with a
    fake client, or opt into the live test with SEIVINGS_LIVE=1."""
    if "live" not in request.node.name:
        monkeypatch.setenv("SEIVINGS_ENGINE", "local")
