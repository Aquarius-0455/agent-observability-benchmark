from __future__ import annotations

import base64
import json
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any


@dataclass(frozen=True)
class LangfuseConfig:
    public_key: str
    secret_key: str
    base_url: str


class LangfuseClient:
    def __init__(self, config: LangfuseConfig) -> None:
        if not config.public_key or not config.secret_key:
            raise ValueError("Langfuse public and secret keys are required")
        self.config = config
        token = base64.b64encode(
            f"{config.public_key}:{config.secret_key}".encode("utf-8")
        ).decode("ascii")
        self.authorization = f"Basic {token}"
        self.base_url = config.base_url.rstrip("/")

    def _get(self, path: str, params: dict[str, Any]) -> dict[str, Any]:
        query = urllib.parse.urlencode({
            key: value
            for key, value in params.items()
            if value is not None
        })
        request = urllib.request.Request(
            f"{self.base_url}{path}?{query}",
            headers={
                "Authorization": self.authorization,
                "Accept": "application/json",
            },
        )
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.loads(response.read().decode("utf-8"))

    def find_roots(
        self,
        name: str,
        *,
        minutes: int = 30,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        from_time = (
            datetime.now(timezone.utc) - timedelta(minutes=minutes)
        ).isoformat()
        body = self._get("/api/public/v2/observations", {
            "name": name,
            "fromStartTime": from_time,
            "limit": limit,
        })
        return [
            item
            for item in body.get("data", [])
            if not item.get("parentObservationId")
        ]

    def observations_for_trace(
        self,
        trace_id: str,
        *,
        minutes: int = 30,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        from_time = (
            datetime.now(timezone.utc) - timedelta(minutes=minutes)
        ).isoformat()
        body = self._get("/api/public/v2/observations", {
            "traceId": trace_id,
            "fromStartTime": from_time,
            "limit": limit,
        })
        return list(body.get("data", []))

