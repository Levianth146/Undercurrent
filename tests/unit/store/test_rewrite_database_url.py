"""URL rewrite helper always targets undercurrent_test, not the dev DB name."""

from __future__ import annotations

from tests.integration.conftest import TEST_DB_NAME, database_name, rewrite_database_url


def test_rewrite_database_url_to_test_db() -> None:
    base = "postgresql+psycopg://undercurrent:change_me@127.0.0.1:5432/undercurrent"
    test_url = rewrite_database_url(base, TEST_DB_NAME)
    assert database_name(test_url) == TEST_DB_NAME
    assert database_name(test_url) != "undercurrent"
    assert "change_me" in test_url
    assert "127.0.0.1" in test_url
