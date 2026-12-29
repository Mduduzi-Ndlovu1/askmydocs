import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.store import Workspace  # noqa: E402


@pytest.fixture(scope="session")
def sample_ws(tmp_path_factory):
    data_dir = tmp_path_factory.mktemp("askmydocs-samples")
    return Workspace(data_dir=data_dir, load_samples=True)
