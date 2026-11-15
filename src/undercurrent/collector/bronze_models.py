"""Bronze frame record — F001 opaque capture unit."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from typing import Any, Literal

FORBIDDEN_KEYS = frozenset(
    {"access_token", "password", "Authorization", "refresh_token", "passwd"}
)


@dataclass
class BronzeFrameRecord:
    provider: str
    topic: str
    recv_ts: datetime
    session_date: date
    conn_id: str
    seq: int
    encoding: Literal["b64", "json"]
    payload_b64: str | None = None
    payload_json: dict[str, Any] | None = None
    type_id: int | None = None
    key: str | None = None
    meta: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.provider != "NEO":
            raise ValueError("provider must be NEO")
        if self.encoding == "b64" and not self.payload_b64:
            raise ValueError("payload_b64 required for encoding=b64")
        if self.encoding == "json" and self.payload_json is None:
            raise ValueError("payload_json required for encoding=json")
        self._assert_no_secrets(self.payload_json)
        self._assert_no_secrets(self.meta)

    @staticmethod
    def _assert_no_secrets(obj: Any) -> None:
        if isinstance(obj, dict):
            for k, v in obj.items():
                if k in FORBIDDEN_KEYS:
                    raise ValueError(f"forbidden secret field: {k}")
                BronzeFrameRecord._assert_no_secrets(v)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["recv_ts"] = self.recv_ts.isoformat()
        d["session_date"] = self.session_date.isoformat()
        # drop nulls for cleaner lines
        return {k: v for k, v in d.items() if v is not None}
