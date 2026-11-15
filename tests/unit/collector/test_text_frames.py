from __future__ import annotations

from datetime import datetime
from pathlib import Path

from undercurrent.collector.bronze_writer import BronzeWriter, read_bronze_file
from undercurrent.collector.main import record_text_frame
from undercurrent.common.clock import HCM


def test_text_frame_written_as_topic_text(tmp_path: Path) -> None:
    writer = BronzeWriter(tmp_path)
    ts = datetime(2026, 11, 17, 10, 0, tzinfo=HCM)
    record_text_frame(writer, conn_id="c1", text='{"type":"ping"}', recv_ts=ts)
    writer.close()
    files = list(tmp_path.rglob("_text-*.jsonl.zst"))
    assert files
    rows = read_bronze_file(files[0])
    assert rows[0]["topic"] == "_text"
    assert rows[0]["encoding"] == "json"
    assert rows[0]["payload_json"]["raw"] == '{"type":"ping"}'
