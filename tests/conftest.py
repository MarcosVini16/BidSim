"""Marca cada teste com o grupo da pasta (unit, protocol, adversarial, integrity, e2e, fault).

`uv run pytest -m e2e` roda só os cenários ponta a ponta; o README registra a contagem por grupo.
"""

from pathlib import Path

import pytest

GROUPS = {"protocol": "protocol", "adversarial": "adversarial", "integrity": "integrity", "e2e": "e2e", "fault": "fault"}


def pytest_collection_modifyitems(items):
    for item in items:
        parts = Path(str(item.fspath)).parts
        group = next((GROUPS[p] for p in parts if p in GROUPS), "unit")
        item.add_marker(getattr(pytest.mark, group))
