from __future__ import annotations

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.deps import reset_store_for_tests
from app.main import create_app


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    db_path = tmp_path / "test.db"
    os.environ["SWIFY_DATABASE_URL"] = f"sqlite:///{db_path}"
    reset_store_for_tests(f"sqlite:///{db_path}")
    app = create_app()
    with TestClient(app) as test_client:
        yield test_client
