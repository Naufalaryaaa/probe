"""Shared API key and public-demo read authentication helpers."""

from __future__ import annotations

import hmac
import os

from fastapi import Header, HTTPException

API_KEY = os.getenv("PROBE_API_KEY", "dev-key")


def _is_public_demo() -> bool:
    return os.getenv("PROBE_PUBLIC_DEMO", "false").strip().lower() in ("1", "true", "yes")


def require_key(authorization: str = Header(default="")) -> None:
    token = authorization.removeprefix("Bearer ").strip()
    if not hmac.compare_digest(token.encode(), API_KEY.encode()):
        raise HTTPException(status_code=401, detail="invalid API key")


def require_read_key(authorization: str = Header(default="")) -> None:
    if not authorization.strip() and _is_public_demo():
        return
    require_key(authorization)
