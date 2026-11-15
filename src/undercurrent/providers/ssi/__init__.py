"""SSI FastConnect provider (optional ssi-sdk). No eager import of ssi_sdk."""

from __future__ import annotations

__all__ = ["SsiAuth", "SsiRestClient"]


def __getattr__(name: str) -> object:
    if name == "SsiAuth":
        from undercurrent.providers.ssi.auth import SsiAuth

        return SsiAuth
    if name == "SsiRestClient":
        from undercurrent.providers.ssi.rest import SsiRestClient

        return SsiRestClient
    raise AttributeError(name)
