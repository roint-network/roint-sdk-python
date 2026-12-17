"""HTTP client for the ROInt Open API (https://roint.network/developers). Standard library only."""

from __future__ import annotations

import hashlib
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Iterator, List, Optional, Sequence, Union

from .errors import RointError


def _http_url(url: str) -> str:
    """Only http(s) URLs: urllib would otherwise also open file:// and other schemes."""
    if urllib.parse.urlsplit(url).scheme not in ("http", "https"):
        raise ValueError(f"Expected an http(s) URL, got {url!r}.")
    return url

__version__ = "0.1.0"
DEFAULT_BASE_URL = "https://roint.network/v1"
MAX_READINGS_WINDOW = timedelta(days=7)


@dataclass
class RateLimit:
    """The limits reported by the last response (``X-RateLimit-*``)."""

    limit: Optional[int] = None
    remaining: Optional[int] = None
    reset_seconds: Optional[int] = None
    tier: Optional[str] = None


def _iso(value: Union[datetime, str, None]) -> Optional[str]:
    if value is None or isinstance(value, str):
        return value
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _parse_time(value: Union[datetime, str]) -> datetime:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


class Client:
    """
    The ROInt Open API.

    >>> roint = Client()                       # no key: 30 requests/minute
    >>> roint = Client(api_key="roint_...")    # free key from /app/api: 300 requests/minute
    >>> for node in roint.nodes(origin="real"):
    ...     print(node["name"], node["place"]["city"])

    List methods return iterators that follow pages for you. A 429 is retried after
    ``Retry-After`` (up to ``max_retries`` times); other errors raise :class:`RointError`.
    """

    def __init__(self, api_key: Optional[str] = None, base_url: str = DEFAULT_BASE_URL, timeout: float = 30.0, max_retries: int = 3):
        self.api_key = api_key
        self.base_url = _http_url(base_url).rstrip("/")
        self.timeout = timeout
        self.max_retries = max_retries
        self.rate_limit = RateLimit()

    # ------------------------------------------------------------------ transport

    def _request(self, method: str, path: str, params: Optional[Dict[str, Any]] = None, body: Any = None, raw: bool = False) -> Any:
        query = {key: ("true" if value is True else "false" if value is False else value) for key, value in (params or {}).items() if value is not None}
        url = f"{self.base_url}{path}" + (f"?{urllib.parse.urlencode(query)}" if query else "")
        headers = {"Accept": "application/json", "User-Agent": f"roint-python/{__version__}"}
        if self.api_key:
            headers["X-API-Key"] = self.api_key
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        for attempt in range(self.max_retries + 1):
            request = urllib.request.Request(url, data=data, headers=headers, method=method)
            try:
                # nosemgrep: dynamic-urllib-use-detected -- base_url is checked to be http(s) in __init__
                with urllib.request.urlopen(request, timeout=self.timeout) as response:
                    self._remember_limits(response.headers)
                    payload = response.read()
                    return payload if raw else json.loads(payload)
            except urllib.error.HTTPError as error:
                self._remember_limits(error.headers)
                if error.code == 429 and attempt < self.max_retries:
                    time.sleep(int(error.headers.get("Retry-After") or 1))
                    continue
                try:
                    info = json.loads(error.read()).get("error", {})
                except (ValueError, AttributeError):
                    info = {}
                raise RointError(error.code, info.get("code", "error"), info.get("message", error.reason)) from None
        raise RointError(429, "rate_limited", "Still rate limited after retrying.")

    def _remember_limits(self, headers: Any) -> None:
        def number(name: str) -> Optional[int]:
            value = headers.get(name) if headers is not None else None
            return int(value) if value and value.isdigit() else None

        self.rate_limit = RateLimit(number("X-RateLimit-Limit"), number("X-RateLimit-Remaining"), number("X-RateLimit-Reset"), headers.get("X-ROInt-Tier") if headers is not None else None)

    def _get(self, path: str, **params: Any) -> Any:
        return self._request("GET", path, params)["data"]

    def _pages(self, path: str, params: Dict[str, Any], page_size: int = 100, max_items: Optional[int] = None) -> Iterator[Dict[str, Any]]:
        page, seen = 1, 0
        while True:
            body = self._request("GET", path, {**params, "page": page, "limit": page_size})
            for item in body["data"]:
                yield item
                seen += 1
                if max_items is not None and seen >= max_items:
                    return
            if page >= body["page"]["pages"]:
                return
            page += 1

    # ------------------------------------------------------------------ network

    def network(self) -> Dict[str, Any]:
        """Node counts, coverage, and the last 24 hours."""
        return self._get("/network")

    def contracts(self) -> Dict[str, Any]:
        """The active chain and the NodeRegistry, token, and RewardDistributor addresses."""
        return self._get("/contracts")

    # ------------------------------------------------------------------ nodes

    def nodes(self, origin: Optional[str] = None, country: Optional[str] = None, sensor: Optional[str] = None, online: Optional[bool] = None, max_items: Optional[int] = None) -> Iterator[Dict[str, Any]]:
        """Nodes, most recently seen first. ``origin`` is ``"real"``, ``"simulated"``, or ``"all"``."""
        return self._pages("/nodes", {"origin": origin, "country": country, "sensor": sensor, "online": online}, max_items=max_items)

    def node(self, node_id: str) -> Dict[str, Any]:
        return self._get(f"/nodes/{node_id}")

    def uptime(self, node_id: str, range: str = "24h") -> Dict[str, Any]:  # noqa: A002 - the API's name
        """Run history: runs, stops, and restarts (``range``: 24h, 7d, 30d, all)."""
        return self._get(f"/nodes/{node_id}/uptime", range=range)

    def readings(self, node_id: str, start: Union[datetime, str, None] = None, end: Union[datetime, str, None] = None, sensor: Optional[str] = None) -> Iterator[Dict[str, Any]]:
        """
        A node's raw readings, oldest first, between ``start`` and ``end`` (default: the last 24 hours).
        Longer spans are fetched in 7-day windows automatically.
        """
        stop = _parse_time(end) if end else datetime.now(timezone.utc)
        cursor = _parse_time(start) if start else stop - timedelta(days=1)
        while cursor < stop:
            window_end = min(stop, cursor + MAX_READINGS_WINDOW)
            yield from self._pages(f"/nodes/{node_id}/readings", {"from": _iso(cursor), "to": _iso(window_end), "sensor": sensor}, page_size=1000)
            cursor = window_end

    # ------------------------------------------------------------------ uploads and proofs

    def uploads(self, node: Optional[str] = None, quality: Optional[str] = None, origin: Optional[str] = None, max_items: Optional[int] = 100) -> Iterator[Dict[str, Any]]:
        """Signed uploads, newest first (``max_items`` defaults to 100; pass ``None`` for all)."""
        return self._pages("/uploads", {"node": node, "quality": quality, "origin": origin}, max_items=max_items)

    def upload(self, upload_hash: str) -> Dict[str, Any]:
        """One upload with its readings and Merkle ``proof`` (``None`` until sealed)."""
        return self._get(f"/uploads/{upload_hash}")

    def commitments(self, kind: Optional[str] = None, status: Optional[str] = None, max_items: Optional[int] = 100) -> Iterator[Dict[str, Any]]:
        return self._pages("/commitments", {"kind": kind, "status": status}, max_items=max_items)

    def commitment(self, commitment_id: str) -> Dict[str, Any]:
        """One commitment, with a live check of its transaction against the chain."""
        return self._get(f"/commitments/{commitment_id}")

    # ------------------------------------------------------------------ datasets

    def datasets(self) -> List[Dict[str, Any]]:
        """Published daily datasets, newest first."""
        return self._get("/datasets")

    def dataset_card(self, day: str) -> Dict[str, Any]:
        """Contents, columns, provenance, citation, licence, and limitations of one day."""
        return self._get(f"/datasets/{day}/card")

    def download_dataset(self, day: str, format: str = "csv", path: Optional[str] = None, verify: bool = True) -> bytes:  # noqa: A002
        """
        Downloads one day as ``csv`` (canonical; its SHA-256 is on-chain) or ``parquet``. With
        ``verify`` the CSV's SHA-256 is checked against the published hash. Writes to ``path`` if given.
        """
        content = self._request("GET", f"/datasets/{day}", {"format": format}, raw=True)
        if verify and format == "csv":
            expected = next((item["sha256"] for item in self.datasets() if item["day"] == day), None)
            actual = hashlib.sha256(content).hexdigest()
            if expected != actual:
                raise RointError(0, "hash_mismatch", f"The CSV for {day} hashes to {actual}, but the published hash is {expected}.")
        if path:
            with open(path, "wb") as handle:
                handle.write(content)
        return content

    # ------------------------------------------------------------------ samples and events

    def sessions(self, node: Optional[str] = None, label: Optional[str] = None, status: Optional[str] = None, origin: Optional[str] = None, max_items: Optional[int] = 100) -> Iterator[Dict[str, Any]]:
        """Sample sessions, newest first. ``status="unverified"`` are the ones that passed the gates."""
        return self._pages("/sessions", {"node": node, "label": label, "status": status, "origin": origin}, max_items=max_items)

    def session(self, session_id: str) -> Dict[str, Any]:
        """One session with its protocol, signed recording (``channels``), and gate ``result``."""
        return self._get(f"/sessions/{session_id}")

    def events(self, node: Optional[str] = None, labelled: Optional[bool] = None, max_items: Optional[int] = 100) -> Iterator[Dict[str, Any]]:
        """Smell events, newest first, with owner labels and model predictions."""
        return self._pages("/events", {"node": node, "labelled": labelled}, max_items=max_items)

    # ------------------------------------------------------------------ rewards

    def rewards(self, address: str) -> Dict[str, Any]:
        """A wallet's earnings and on-chain claim state (proof, claimed, claimable, balance)."""
        return self._get(f"/rewards/{address}")

    def reward_epochs(self) -> List[Dict[str, Any]]:
        return self._get("/rewards/epochs")

    def reward_epoch(self, number: int) -> Dict[str, Any]:
        """One reward root with every (account, cumulative) entry; see :func:`roint.rewards.build_reward_tree`."""
        return self._get(f"/rewards/epochs/{number}")

    # ------------------------------------------------------------------ AI

    def anomalies(self, all: bool = False, origin: Optional[str] = None) -> List[Dict[str, Any]]:  # noqa: A002
        """Unusual air right now (AI module air-anomaly), strongest first; ``all=True`` includes normal sensors."""
        return self._request("GET", "/anomalies", {"all": all or None, "origin": origin})["data"]

    def models(self) -> List[Dict[str, Any]]:
        """AI modules with their model cards."""
        return self._get("/models")

    def model(self, model_id: str) -> Dict[str, Any]:
        return self._get(f"/models/{model_id}")

    def predict(self, model_id: str, features: Union[Sequence[float], Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        """
        Runs an AI module. ``smell-events``: a feature list. ``air-anomaly``: ``{"node": id}`` or
        ``{"readings": [{"ts": ..., "raw": ...}]}``. ``None`` while a module has too few examples.
        """
        body = dict(features) if isinstance(features, dict) else {"features": list(features)}
        return self._request("POST", f"/models/{model_id}/predict", body=body)["data"]
