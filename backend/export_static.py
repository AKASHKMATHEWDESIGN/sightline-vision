"""Publish the API as static JSON files so the app works with no server at all.

    python -m backend.export_static            # -> static_api/

Every file is produced by calling the real FastAPI endpoints in-process (TestClient), so the
payloads are byte-for-byte what a live backend would return. The Android app reads them from
raw.githubusercontent.com (public repo, free); the scheduled workflow regenerates them after
each pipeline run.

Layout (mirrors the API paths; series ids are made file-safe with `safe_id`):
    commodities.json
    advisor/watchlist.json
    advisor/signal/<id>.json
    forecast/<id>.json
    charts/ohlcv/<id>.json            (full history; the app slices ranges client-side)
    markets/hierarchy.json
    trade/exporters-importers.json    (full directory; the app filters role/search client-side)
    events/briefing.json
    earth/weather-geology.json
    meta/status.json
    index.json                         (what was exported, when)
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

from fastapi.testclient import TestClient

from .api.main import app

OUT = Path(__file__).resolve().parent.parent / "static_api"


def safe_id(series_id: str) -> str:
    """Must match StaticIntelApi.safeId() in the Android app."""
    return series_id.replace("|", "__").replace(" ", "_").replace("/", "-").replace("(", "").replace(")", "")


def _round(o, sig: int = 6):
    if isinstance(o, float):
        return float(f"{o:.{sig}g}")
    if isinstance(o, dict):
        return {k: _round(v, sig) for k, v in o.items()}
    if isinstance(o, list):
        return [_round(v, sig) for v in o]
    return o


def main() -> None:
    c = TestClient(app)
    tmp = OUT.with_name("static_api.tmp")
    if tmp.exists():
        shutil.rmtree(tmp)
    written = []

    def dump(path: str, url: str) -> dict:
        r = c.get(url)
        r.raise_for_status()
        body = _round(r.json())
        f = tmp / path
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(body, separators=(",", ":"), ensure_ascii=False))
        written.append(path)
        return body

    dump("commodities.json", "/commodities")
    wl = dump("advisor/watchlist.json", "/advisor/watchlist")
    dump("markets/hierarchy.json", "/markets/hierarchy")
    dump("trade/exporters-importers.json", "/trade/exporters-importers")
    dump("events/briefing.json", "/events/briefing?limit=300")
    dump("earth/weather-geology.json", "/earth/weather-geology")
    dump("meta/status.json", "/meta/status")

    ids = {r["id"] for r in c.get("/commodities").json()["data"]} | {r["id"] for r in wl["data"]}
    for sid in sorted(ids):
        s = safe_id(sid)
        dump(f"charts/ohlcv/{s}.json", f"/charts/ohlcv?series_id={sid}&days=4000")
        dump(f"forecast/{s}.json", f"/forecast?series_id={sid}")
        dump(f"advisor/signal/{s}.json", f"/advisor/signal?series_id={sid}")

    status = c.get("/meta/status").json()["data"]
    (tmp / "index.json").write_text(json.dumps({
        "generated_at": status.get("runs", [{}])[-1].get("at") if status.get("runs") else None,
        "series": sorted(ids), "files": len(written) + 1}, indent=1))
    if OUT.exists():
        shutil.rmtree(OUT)
    tmp.rename(OUT)
    size = sum(f.stat().st_size for f in OUT.rglob("*.json"))
    print(f"static API: {len(written) + 1} files, {size / 1e6:.1f} MB -> {OUT}")


if __name__ == "__main__":
    main()
