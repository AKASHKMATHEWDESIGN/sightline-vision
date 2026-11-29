"""Shared HTTP plumbing: retrying session, per-host throttle, provenance stamping."""
from __future__ import annotations

import logging
import time
from urllib.parse import urlparse

import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from ..config import HTTP_TIMEOUT, USER_AGENT

log = logging.getLogger("collectors")
_last_call: dict[str, float] = {}
# minimum spacing between calls per host (seconds) — respects published fair-use limits
MIN_INTERVAL = {"api.gdeltproject.org": 5.5, "comtradeapi.un.org": 2.0, "power.larc.nasa.gov": 0.6,
                "news.google.com": 1.0, "api.data.gov.in": 0.4}


def session() -> requests.Session:
    s = requests.Session()
    # 5xx are retried with short exponential backoff; 429 is handled in get() with a capped wait
    # (urllib3 would otherwise obey a Retry-After of hours when a daily quota is exhausted).
    retry = Retry(total=3, backoff_factor=1.5, status_forcelist=(500, 502, 503, 504),
                  allowed_methods=("GET", "POST"), respect_retry_after_header=False)
    s.mount("https://", HTTPAdapter(max_retries=retry))
    s.mount("http://", HTTPAdapter(max_retries=retry))
    s.headers.update({"User-Agent": USER_AGENT, "Accept-Language": "en-IN,en;q=0.8"})
    return s


SESSION = session()


def get(url: str, *, params=None, timeout: float | None = None, method: str = "GET", data=None,
        sess: requests.Session | None = None) -> requests.Response:
    host = urlparse(url).netloc
    gap = MIN_INTERVAL.get(host, 0)
    wait = _last_call.get(host, 0) + gap - time.time()
    if wait > 0:
        time.sleep(wait)
    s = sess or SESSION
    for attempt in range(2):
        try:
            r = s.request(method, url, params=params, data=data, timeout=timeout or HTTP_TIMEOUT)
        finally:
            _last_call[host] = time.time()
        if r.status_code == 429 and attempt == 0:
            try:
                wait_s = float(r.headers.get("Retry-After", "30"))
            except ValueError:
                wait_s = 30.0
            if wait_s <= 90:               # per-minute limits: wait once; daily quotas: fail fast
                log.info("429 from %s, waiting %.0fs", host, wait_s)
                time.sleep(wait_s)
                continue
        break
    if r.status_code >= 400:   # surface the server's own reason (quota type, etc.) in the run log
        raise requests.HTTPError(f"{r.status_code} {r.reason}: {r.text[:160].strip()} [{host}]", response=r)
    return r


def stamp(df: pd.DataFrame, source: str, source_url: str) -> pd.DataFrame:
    """Attach provenance to every row: who, where, when."""
    df = df.copy()
    df["source"] = source
    if "source_url" not in df.columns:
        df["source_url"] = source_url
    else:
        df["source_url"] = df["source_url"].fillna(source_url)
    df["fetched_at"] = pd.Timestamp.now(tz="UTC").tz_localize(None)
    return df


class CollectorResult:
    """Uniform return type: datasets produced + diagnostics, never raises to the pipeline."""

    def __init__(self, name: str):
        self.name = name
        self.frames: dict[str, list[pd.DataFrame]] = {}
        self.errors: list[str] = []
        self.notes: list[str] = []

    def add(self, dataset: str, df: pd.DataFrame | None):
        if df is not None and not df.empty:
            self.frames.setdefault(dataset, []).append(df)

    def fail(self, what: str, err: Exception | str):
        msg = f"{what}: {type(err).__name__ if isinstance(err, Exception) else ''} {str(err)[:240]}"
        log.warning("[%s] %s", self.name, msg)
        self.errors.append(msg)

    def merged(self) -> dict[str, pd.DataFrame]:
        return {k: pd.concat(v, ignore_index=True) for k, v in self.frames.items()}
