import os
from pathlib import Path

import pytest


@pytest.mark.mock
def test_pinguai_mock_module_is_available():
    root = os.environ.get("PINGUAI_ROOT")
    if not root:
        pytest.skip("PINGUAI_ROOT is not configured")
    smoke = Path(root) / "server" / "scripts" / "tracing-smoke.mjs"
    assert smoke.exists(), smoke

