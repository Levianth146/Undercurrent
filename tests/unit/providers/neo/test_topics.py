"""Bronze topic resolution from neo_type_ids.yaml + legacy aliases."""

from undercurrent.providers.neo.topics import (
    bronze_topics_for,
    load_type_id_map,
    stock_info_bronze_topics,
)


def test_stock_info_includes_canonical_and_legacy_type2() -> None:
    topics = stock_info_bronze_topics()
    assert "stockInfo" in topics
    assert "type-2" in topics
    m = load_type_id_map("configs/neo_type_ids.yaml")
    assert m[0x03] == "stockInfo"
    assert bronze_topics_for("stockInfo") == topics
