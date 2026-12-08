"""Thin InfluxDB 1.x client over the ``/query`` endpoint.

The host is on a private network reachable only directly, so the session
ignores environment proxies (``trust_env=False``).
"""

from __future__ import annotations

import requests

from .models import Series


class InfluxError(Exception):
    """Raised on transport failure or an InfluxQL-level error."""


class InfluxClient:
    def __init__(self, host: str, db: str, timeout: int = 15) -> None:
        self.host = host
        self.db = db
        self.timeout = timeout
        self.http = requests.Session()
        self.http.trust_env = False

    def query(self, q: str) -> list[Series]:
        url = f"http://{self.host}/query"
        try:
            resp = self.http.get(
                url, params={"db": self.db, "q": q}, timeout=self.timeout
            )
        except requests.RequestException as exc:
            raise InfluxError(f"connection to {self.host} failed: {exc}") from exc
        if resp.status_code != 200:
            raise InfluxError(f"HTTP {resp.status_code}: {resp.text[:200]}")
        try:
            data = resp.json()
        except ValueError as exc:
            raise InfluxError(f"invalid JSON from Influx: {resp.text[:200]}") from exc

        out: list[Series] = []
        for result in data.get("results", []) or []:
            if "error" in result:
                raise InfluxError(result["error"])
            for s in result.get("series", []) or []:
                out.append(
                    Series(
                        name=s.get("name", ""),
                        tags=s.get("tags", {}) or {},
                        columns=s.get("columns", []) or [],
                        values=s.get("values", []) or [],
                    )
                )
        return out
