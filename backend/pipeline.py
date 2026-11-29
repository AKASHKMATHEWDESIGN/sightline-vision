"""End-to-end pipeline: collect -> firewall -> snapshot -> cross-checks -> engine -> derived JSON.

    python -m backend.pipeline                 # everything
    python -m backend.pipeline --only market earth
    python -m backend.pipeline --skip-engine   # data only
    python -m backend.pipeline --states Kerala Karnataka

Each stage is isolated: a failing source is logged in data/derived/status.json and the last
verified snapshot keeps serving. Nothing is ever synthesised to fill a gap.
"""
from __future__ import annotations

import argparse
import json
import logging
import time
from datetime import timedelta

import pandas as pd

from . import config
from .collectors import earth_physics_collector, event_intel_collector, mandi_collector, market_collector, \
    trade_directory_collector
from .quality import commit_snapshot, firewall, load_snapshot, parity_check

log = logging.getLogger("pipeline")
STATUS_F = config.DERIVED / "status.json"
MAX_AGE = {"prices": 7, "mandi": 7, "auction": 7, "weather": 10, "quakes": 3, "climate": 75, "events": 3,
           "trade_flows": 800, "directory": 400}


def _status() -> dict:
    return json.loads(STATUS_F.read_text()) if STATUS_F.exists() else {"runs": [], "datasets": {}}


def _write_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=1, default=str, allow_nan=False) if _finite(obj) else
                    json.dumps(_sanitize(obj), indent=1, default=str))


def _finite(o):
    try:
        json.dumps(o, allow_nan=False, default=str)
        return True
    except ValueError:
        return False


def _sanitize(o):
    if isinstance(o, float):
        return None if o != o or o in (float("inf"), float("-inf")) else o
    if isinstance(o, dict):
        return {k: _sanitize(v) for k, v in o.items()}
    if isinstance(o, list):
        return [_sanitize(v) for v in o]
    return o


def ingest(res, status: dict, keep: dict | None = None) -> None:
    status["collectors"][res.name] = {"errors": res.errors, "notes": res.notes}
    for ds, df in res.merged().items():
        clean, rep = firewall(df, ds, max_age_days=MAX_AGE.get(ds))
        rep = commit_snapshot(ds, clean, rep, keep_days=(keep or {}).get(ds))
        status["datasets"][ds] = {**status["datasets"].get(ds, {}), **{k: v for k, v in rep.items() if k != "dataset"}}
        log.info("%-12s received=%s accepted=%s snapshot=%s rows=%s", ds, rep.get("received"), rep.get("accepted"),
                 rep.get("snapshot"), rep.get("snapshot_rows"))


def prune_mandi() -> None:
    """All commodities for 45 days; focus commodities for 450 days (keeps the repo small)."""
    m = load_snapshot("mandi")
    if m.empty:
        return
    m["date"] = pd.to_datetime(m["date"])
    now = pd.Timestamp.now()
    keep = (m.date >= now - timedelta(days=45)) | (m.commodity.isin(config.MANDI_FOCUS) & (m.date >= now - timedelta(days=450)))
    m[keep].to_parquet(config.SNAP / "mandi.parquet", index=False)


def cross_checks() -> list[dict]:
    from .engine.features import clear_cache, load_series
    clear_cache()
    out = []
    kc, cb = load_series("KC"), load_series("ARABICA_CB")
    if not kc.empty and not cb.empty:
        # Coffee Board quotes the 2nd listed contract; KC=F is the front month -> loose tolerance
        out.append(parity_check(cb["close"], kc["close"], 0.06, "Arabica: Coffee Board ICE vs Yahoo KC=F"))
    fx, cbfx = load_series("USDINR"), load_series("usdinr_coffeeboard")
    if not fx.empty and not cbfx.empty:
        out.append(parity_check(cbfx["close"], fx["close"], 0.01, "USD/INR: Coffee Board vs Yahoo INR=X"))
    return out


def dataset_freshness() -> dict:
    fresh = {}
    for ds, col in (("prices", "date"), ("mandi", "date"), ("auction", "date"), ("weather", "date"), ("quakes", "time"),
                    ("climate", "date"), ("events", "published"), ("trade_flows", None), ("directory", None)):
        s = load_snapshot(ds)
        if s.empty:
            fresh[ds] = {"rows": 0, "status": "no_verified_data"}
            continue
        latest = pd.to_datetime(s["fetched_at"]).max()
        rec = {"rows": int(len(s)), "last_fetched_utc": str(latest)}
        if col:
            d = pd.to_datetime(s[col])
            if ds == "weather":
                d = d[s["kind"] == "observed"]
            rec["latest_observation"] = str(d.max())
        age = (pd.Timestamp.now() - latest).days
        rec["status"] = "fresh" if age <= MAX_AGE[ds] else "stale"
        rec["age_days"] = int(age)
        fresh[ds] = rec
    return fresh


def model_universe() -> list[str]:
    ids = [i.id for i in config.UNIVERSE]
    m = load_snapshot("mandi")
    if not m.empty:
        m["date"] = pd.to_datetime(m["date"])
        foc = m[m.commodity.isin(config.MANDI_FOCUS)]
        cnt = foc.groupby(["state", "district", "commodity"]).date.nunique()
        ids += [f"MANDI|{s}|{d}|*|{c}" for (s, d, c), n in cnt.items() if n >= 60]
    return ids


def run_engine(status: dict) -> None:
    from .engine import advisor_engine, forecaster
    from .engine.features import clear_cache
    clear_cache()
    signals = {}
    for sid in model_universe():
        t0 = time.time()
        try:
            fc = forecaster.forecast(sid)
        except Exception as e:
            log.exception("forecast %s", sid)
            fc = {"series_id": sid, "status": "error", "error": str(e)[:300]}
        safe = sid.replace("|", "__").replace(" ", "_").replace("/", "-")
        _write_json(config.DERIVED / "forecasts" / f"{safe}.json", fc)
        try:
            d = advisor_engine.dossier(sid, fc)
        except Exception as e:
            log.exception("dossier %s", sid)
            d = {"series_id": sid, "status": "error", "error": str(e)[:300]}
        _write_json(config.DERIVED / "signals" / f"{safe}.json", d)
        signals[sid] = {k: d.get(k) for k in ("name", "action", "conviction", "status", "as_of", "last_price", "unit")}
        log.info("engine %-40s %s %s %.1fs", sid, fc.get("status"), d.get("action"), time.time() - t0)
    _write_json(config.DERIVED / "signals_index.json", signals)
    status["engine"] = {"series": len(signals), "at": str(pd.Timestamp.now(tz="UTC"))}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*", default=None, help="market mandi earth events trade")
    ap.add_argument("--states", nargs="*", default=None)
    ap.add_argument("--skip-engine", action="store_true")
    ap.add_argument("--engine-only", action="store_true")
    ap.add_argument("--no-comtrade", action="store_true")
    ap.add_argument("--power-years", type=int, default=None)
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    status = _status()
    status["collectors"] = {}
    stages = a.only or ["market", "mandi", "earth", "events", "trade"]
    t0 = time.time()
    if not a.engine_only:
        if "market" in stages:
            ingest(market_collector.run(), status)
        if "mandi" in stages:
            # resumable archive back-fill (state in derived/backfill_state.json; no-op once complete)
            backfill = (pd.Timestamp.now() - pd.DateOffset(years=4)).date()
            res, meta = mandi_collector.run(a.states, backfill_auctions_from=backfill)
            ingest(res, status)
            if meta:
                _write_json(config.DERIVED / "coffeeboard_meta.json", meta)
            auc = load_snapshot("auction")
            if not auc.empty:
                auc["date"] = pd.to_datetime(auc["date"])
                from .collectors.base import CollectorResult
                r2 = CollectorResult("auction_daily")
                r2.add("prices", mandi_collector.auctions_to_daily(auc))
                ingest(r2, status)
            prune_mandi()
        if "earth" in stages:
            # full history only when missing; otherwise refresh the last 120 days (POWER revises recent days)
            w = load_snapshot("weather")
            start = None if w.empty or a.power_years else (pd.Timestamp.now() - pd.Timedelta(days=120)).date()
            ingest(earth_physics_collector.run(power_years=a.power_years, power_start=start), status,
                   keep={"weather": 365 * config.HISTORY_YEARS + 30})
        if "events" in stages:
            ingest(event_intel_collector.run(), status, keep={"events": 120})
        if "trade" in stages:
            ingest(trade_directory_collector.run(comtrade=not a.no_comtrade), status)
        status["parity_checks"] = cross_checks()
    status["datasets_freshness"] = dataset_freshness()
    if not a.skip_engine:
        run_engine(status)
    status["runs"] = (status.get("runs", []) + [{"at": str(pd.Timestamp.now(tz="UTC")), "stages": stages,
                                                  "seconds": round(time.time() - t0, 1)}])[-50:]
    _write_json(STATUS_F, status)
    log.info("done in %.0fs", time.time() - t0)


if __name__ == "__main__":
    main()
