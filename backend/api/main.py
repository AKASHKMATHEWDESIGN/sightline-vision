"""FastAPI server for the Sightline Intelligence terminal.

    uvicorn backend.api.main:app --host 0.0.0.0 --port 8000

Serves only firewall-approved snapshots and engine outputs. Every response uses the same
envelope: {"data": ..., "meta": {"generated_at", "as_of", "sources", "stale", "notes"}}.
Responses are TTL-cached in memory, GZip-compressed and carry ETag/Cache-Control headers.
"""
from __future__ import annotations

import hashlib
import json
import math
import time
from functools import wraps
from typing import Any

import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware

from .. import config
from ..engine import advisor_engine, forecaster
from ..engine.features import _snap, clear_cache, indicators, load_series, series_meta
from ..quality import load_snapshot

app = FastAPI(title="Sightline Intelligence API", version="1.0.0",
              description="Commodity, mandi, trade, earth-physics and event intelligence from free public sources.")
app.add_middleware(GZipMiddleware, minimum_size=800)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["GET"], allow_headers=["*"])

_CACHE: dict[str, tuple[float, bytes, str]] = {}
_SNAP_MTIME: dict[str, float] = {}


def _clean(o: Any):
    if isinstance(o, float):
        return None if (math.isnan(o) or math.isinf(o)) else o
    if isinstance(o, (np.floating,)):
        return _clean(float(o))
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (pd.Timestamp,)):
        return None if pd.isna(o) else o.isoformat()
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if o is pd.NaT:
        return None
    return o


def _refresh_if_snapshots_changed():
    """Hot-reload: when the pipeline writes new snapshots, drop caches."""
    changed = False
    for f in list(config.SNAP.glob("*.parquet")) + list(config.DERIVED.glob("*.json")):
        m = f.stat().st_mtime
        if _SNAP_MTIME.get(str(f)) != m:
            _SNAP_MTIME[str(f)] = m
            changed = True
    if changed:
        clear_cache()
        _CACHE.clear()


def cached(ttl: int = 300):
    def deco(fn):
        @wraps(fn)
        def wrapper(request: Request, *a, **kw):
            _refresh_if_snapshots_changed()
            key = str(request.url)
            hit = _CACHE.get(key)
            if hit and time.time() - hit[0] < ttl:
                body, etag = hit[1], hit[2]
            else:
                payload = fn(request, *a, **kw)
                body = json.dumps(_clean(payload), default=str, separators=(",", ":")).encode()
                etag = hashlib.md5(body).hexdigest()
                _CACHE[key] = (time.time(), body, etag)
            if request.headers.get("if-none-match") == etag:
                return Response(status_code=304)
            return Response(body, media_type="application/json",
                            headers={"ETag": etag, "Cache-Control": f"public, max-age={min(ttl, 300)}"})
        return wrapper
    return deco


def envelope(data, sources=None, as_of=None, notes=None, stale=False):
    return {"data": data, "meta": {"generated_at": pd.Timestamp.now(tz="UTC").isoformat(), "as_of": as_of,
                                   "sources": sorted(set(s for s in (sources or []) if s)), "stale": stale,
                                   "notes": notes or []}}


def _derived(kind: str, sid: str):
    f = config.DERIVED / kind / (sid.replace("|", "__").replace(" ", "_").replace("/", "-") + ".json")
    return json.loads(f.read_text()) if f.exists() else None


def _status() -> dict:
    f = config.DERIVED / "status.json"
    return json.loads(f.read_text()) if f.exists() else {}


def _stale(ds: str) -> bool:
    return _status().get("datasets_freshness", {}).get(ds, {}).get("status") != "fresh"


# ------------------------------------------------------------------ meta
@app.get("/health")
def health():
    return {"ok": True, "time": pd.Timestamp.now(tz="UTC").isoformat()}


@app.get("/meta/status")
@cached(60)
def meta_status(request: Request):
    st = _status()
    qlog = config.DERIVED / "quality_log.json"
    q = json.loads(qlog.read_text())[-40:] if qlog.exists() else []
    return envelope({"freshness": st.get("datasets_freshness", {}), "parity_checks": st.get("parity_checks", []),
                     "collectors": st.get("collectors", {}), "runs": st.get("runs", [])[-10:], "firewall_log": q,
                     "engine": st.get("engine")})


# ------------------------------------------------------------------ commodities & charts
def _quote(sid: str) -> dict | None:
    s = load_series(sid)
    if s.empty or s["close"].dropna().empty:
        return None
    c = s["close"].dropna()
    meta = series_meta(sid)
    prev = float(c.iloc[-2]) if len(c) > 1 else None
    sig = _derived("signals", sid) or {}
    return {"id": sid, "name": meta["name"], "kind": meta["kind"], "unit": meta["unit"], "currency": meta.get("currency"),
            "last": float(c.iloc[-1]), "as_of": str(c.index[-1].date()), "prev": prev,
            "change_pct": round(100 * (c.iloc[-1] / prev - 1), 3) if prev else None,
            "spark": [round(float(x), 4) for x in c.tail(40)],
            "source": str(s["source"].dropna().iloc[-1]) if "source" in s and s["source"].notna().any() else "Agmarknet",
            "source_url": str(s["source_url"].dropna().iloc[-1]) if "source_url" in s and s["source_url"].notna().any() else "",
            "signal": sig.get("action"), "conviction": sig.get("conviction")}


@app.get("/commodities")
@cached(120)
def commodities(request: Request, kind: str | None = Query(None, description="future|fx|stock|board|auction|mandi")):
    rows = []
    for ins in config.UNIVERSE:
        if kind and ins.kind != kind:
            continue
        q = _quote(ins.id)
        if q:
            rows.append(q)
    idx = config.DERIVED / "signals_index.json"
    if (kind in (None, "mandi")) and idx.exists():
        for sid in json.loads(idx.read_text()):
            if sid.startswith("MANDI|"):
                q = _quote(sid)
                if q:
                    rows.append(q)
    return envelope(rows, sources=[r["source_url"] for r in rows], stale=_stale("prices"),
                    notes=[] if rows else ["No verified price data yet: run the pipeline."])


@app.get("/markets/hierarchy")
@cached(600)
def hierarchy(request: Request):
    m = _snap("mandi")
    tree: dict = {}
    if not m.empty:
        recent = m[m.date >= m.date.max() - pd.Timedelta(days=30)]
        for (st, di, mk), g in recent.groupby(["state", "district", "market"]):
            tree.setdefault(st, {}).setdefault(di, {})[mk] = sorted(g.commodity.unique().tolist())
    world = {"Futures": [i.id for i in config.UNIVERSE if i.kind == "future"],
             "FX": [i.id for i in config.UNIVERSE if i.kind == "fx"],
             "Stocks": [i.id for i in config.UNIVERSE if i.kind == "stock"],
             "Boards & Auctions": [i.id for i in config.UNIVERSE if i.kind in ("board", "auction")]}
    names = {i.id: i.name for i in config.UNIVERSE}
    return envelope({"india": tree, "global": world, "names": names}, sources=["https://api.data.gov.in"],
                    stale=_stale("mandi"), notes=[] if tree else
                    ["No verified Agmarknet rows yet (data.gov.in unreachable or no API key) — India tree empty."])


@app.get("/mandi/prices")
@cached(300)
def mandi_prices(request: Request, state: str, district: str | None = None, market: str | None = None,
                 commodity: str | None = None, days: int = 30):
    m = _snap("mandi")
    if m.empty:
        return envelope([], notes=["No verified mandi data"], stale=True)
    q = m.state == state
    for col, v in (("district", district), ("market", market), ("commodity", commodity)):
        if v:
            q &= m[col] == v
    r = m[q & (m.date >= m.date.max() - pd.Timedelta(days=days))].sort_values("date", ascending=False)
    cols = ["date", "state", "district", "market", "commodity", "variety", "grade", "min_price", "max_price", "modal_price",
            "source_url", "fetched_at"]
    return envelope(r[cols].head(2000).to_dict("records"), sources=r.source_url.unique().tolist()[:3],
                    as_of=str(r.date.max().date()) if len(r) else None, stale=_stale("mandi"))


def _pins(sid: str, start: pd.Timestamp) -> list[dict]:
    meta = series_meta(sid)
    pins = []
    e = _snap("events")
    if not e.empty:
        kw = [k.lower() for k in meta["keywords"]]
        m = e[(e.published >= start) & (e.commodities.fillna("").str.lower().apply(lambda s: any(k.split()[0] in s for k in kw)) |
                                         e.title.str.lower().apply(lambda s: any(k in s for k in kw)))]
        m = m[m.impact_score != 0]            # pin only directional events
        for r in m.sort_values("impact_score", key=abs, ascending=False).head(25).itertuples():
            pins.append({"date": str(r.published.date()), "type": "event", "title": r.title, "impact": int(r.impact_score),
                         "detail": r.bullet_2, "url": r.verified_source_url})
    w = _snap("weather")
    regs = tuple(meta.get("regions") or ())
    if not w.empty and regs:
        o = w[(w.kind == "observed") & w.region_id.isin(regs) & (w.date >= start)]
        ext = o[o.precip_mm >= 100].sort_values("precip_mm", ascending=False).head(8)
        for r in ext.itertuples():
            pins.append({"date": str(r.date.date()), "type": "weather", "title":
                         f"Extreme rain {r.precip_mm:.0f} mm/day — {config.REGION_BY_ID[r.region_id].name}",
                         "impact": 0, "detail": "NASA POWER corrected precipitation ≥100 mm/day (landslide-trigger range)",
                         "url": "https://power.larc.nasa.gov/"})
    return pins


@app.get("/charts/ohlcv")
@cached(300)
def ohlcv(request: Request, series_id: str, days: int = Query(400, ge=30, le=4000)):
    try:
        meta = series_meta(series_id)
    except KeyError:
        raise HTTPException(404, f"unknown series {series_id}")
    s = load_series(series_id)
    if s.empty:
        return envelope({"meta": meta, "candles": []}, notes=["No verified data for this series yet"], stale=True)
    num = s.select_dtypes("number")
    # indicators need a window; very short series (e.g. a board quote archive that started today)
    # are returned as plain prices without overlays
    ind = indicators(num.asfreq("D").ffill(limit=5)).reindex(num.index) if len(num) >= 30 else num.copy()
    start = num.index.max() - pd.Timedelta(days=days)
    ind = ind[ind.index >= start]
    candles = [{"t": str(d.date()), "o": _f(r.get("open"), r.close), "h": _f(r.get("high"), r.close),
                "l": _f(r.get("low"), r.close), "c": float(r.close), "v": _f(r.get("volume"))}
               for d, r in ind.iterrows() if not pd.isna(r.close)]
    over = {k: [{"t": str(d.date()), "v": float(v)} for d, v in ind[k].dropna().items()] if k in ind else []
            for k in ("ema20", "ema50", "ema200", "bb_high", "bb_low")}
    fc = _derived("forecasts", series_id)
    cone = fc.get("cone") if fc and fc.get("status") == "ok" else None
    # candles only when high/low trace one instrument's session; auction/mandi "high/low" is the spread across
    # lots & grades on a day (dispersion), which would draw misleading wicks -> render a line instead
    has_ohlc = bool("high" in num and num["high"].notna().mean() > .8 and
                    float(((num["high"] - num["low"]) / num["close"]).median()) < 0.08 and
                    "open" in num and (num["open"] != num["close"]).mean() > 0.2)
    return envelope({"meta": meta, "candles": candles, "overlays": over, "forecast_cone": cone,
                     "pins": _pins(series_id, start), "has_ohlc": has_ohlc},
                    sources=[str(s["source_url"].dropna().iloc[-1])] if "source_url" in s and s["source_url"].notna().any() else [],
                    as_of=str(num.index.max().date()), stale=_stale("prices"))


def _f(v, default=None):
    try:
        v = float(v)
        return default if math.isnan(v) else v
    except (TypeError, ValueError):
        return default


# ------------------------------------------------------------------ engine
@app.get("/forecast")
@cached(900)
def get_forecast(request: Request, series_id: str, live: bool = False):
    fc = None if live else _derived("forecasts", series_id)
    if fc is None:
        try:
            fc = forecaster.forecast(series_id)
        except KeyError:
            raise HTTPException(404, f"unknown series {series_id}")
    return envelope(fc, sources=["model:LightGBM quantile (walk-forward validated)"], as_of=fc.get("last_date"),
                    notes=[] if fc.get("status") == "ok" else [f"forecast status: {fc.get('status')}"])


@app.get("/advisor/signal")
@cached(900)
def advisor_signal(request: Request, series_id: str, live: bool = False):
    d = None if live else _derived("signals", series_id)
    if d is None:
        try:
            fc = _derived("forecasts", series_id) or forecaster.forecast(series_id)
            d = advisor_engine.dossier(series_id, fc)
        except KeyError:
            raise HTTPException(404, f"unknown series {series_id}")
    srcs = [x.get("source") for x in d.get("all_drivers", []) if str(x.get("source", "")).startswith("http")]
    return envelope(d, sources=srcs, as_of=d.get("as_of"))


@app.get("/advisor/watchlist")
@cached(300)
def watchlist(request: Request):
    f = config.DERIVED / "signals_index.json"
    idx = json.loads(f.read_text()) if f.exists() else {}
    rows = []
    for sid, v in idx.items():
        if v.get("status") != "ok":
            continue
        d = _derived("signals", sid) or {}
        rows.append({"id": sid, **v, "pillars": {k: p.get("score") for k, p in d.get("pillars", {}).items()},
                     "entry_zone": d.get("target_entry_zone"), "stop": d.get("invalidation_stop"),
                     "coverage_pct": d.get("evidence_coverage_pct"), "top_driver": (d.get("top_drivers") or [{}])[0]})
    rows.sort(key=lambda r: -(r.get("conviction") or 0))
    return envelope(rows, sources=["model:advisor_engine"])


# ------------------------------------------------------------------ trade hub
# HS -> (domestic series, ₹/kg divisor, label). Only like-for-like pairs: e.g. coffee is NOT paired,
# because Indian raw-cherry prices (unhulled) are not comparable with clean-bean export unit values.
SPREAD_LINKS = {
    "090831": ("CARDAMOM_SMALL", 1.0, "Spices Board small-cardamom e-auction, volume-weighted avg (₹/kg)"),
}


@app.get("/trade/exporters-importers")
@cached(1800)
def trade_hub(request: Request, role: str | None = None, country: str | None = None, q: str | None = None,
              hs: str | None = None):
    d = _snap("directory")
    rows = []
    if not d.empty:
        x = d.copy()
        if role:
            x = x[x.role == role]
        if country:
            x = x[x.country.str.lower() == country.lower()]
        if q:
            ql = q.lower()
            x = x[x.apply(lambda r: ql in " ".join(str(v) for v in r.values).lower(), axis=1)]
        rows = x[["name", "role", "country", "city", "products", "verified_by", "source_url"]].to_dict("records")
    flows = {}
    t = _snap("trade_flows")
    fx = load_series("USDINR")
    fx_last = float(fx["close"].iloc[-1]) if not fx.empty else None
    if not t.empty:
        for code in ([hs] if hs else list(config.HS_CODES)):
            tt = t[t.hs == code]
            if tt.empty:
                continue
            yr = int(tt.year.max())
            ty = tt[tt.year == yr]
            imp = ty[(ty.flow == "M") & (ty.partner == "World")].sort_values("value_usd", ascending=False).head(12)
            exp = ty[(ty.flow == "X") & (ty.partner == "World")].sort_values("value_usd", ascending=False).head(12)
            ind = ty[(ty.flow == "X") & (ty.reporter == "India") & (ty.partner != "World")].sort_values("value_usd", ascending=False).head(12)
            uv = lambda r: round(r.value_usd / r.net_kg, 3) if r.net_kg and r.net_kg > 0 else None
            pack = lambda df, col: [{"country": getattr(r, col), "value_usd": r.value_usd, "net_kg": r.net_kg,
                                     "usd_per_kg": uv(r)} for r in df.itertuples()]
            india_w = ty[(ty.flow == "X") & (ty.reporter == "India") & (ty.partner == "World")]
            spread = None
            if code in SPREAD_LINKS and fx_last and not india_w.empty and india_w.net_kg.iloc[0]:
                sid, div, lab = SPREAD_LINKS[code]
                dom = load_series(sid)
                if not dom.empty:
                    intl_inr = float(india_w.value_usd.iloc[0] / india_w.net_kg.iloc[0]) * fx_last
                    dom_inr = float(dom["close"].iloc[-1]) / div
                    spread = {"international_inr_per_kg": round(intl_inr, 2), "international_basis":
                              f"India export unit value {yr} (Comtrade) × USD/INR {fx_last:.2f}",
                              "domestic_inr_per_kg": round(dom_inr, 2), "domestic_basis": lab,
                              "domestic_as_of": str(dom.index.max().date()),
                              "spread_pct": round(100 * (intl_inr / dom_inr - 1), 1)}
            flows[code] = {"hs": code, "description": config.HS_CODES[code], "year": yr, "top_importers": pack(imp, "reporter"),
                           "top_exporters": pack(exp, "reporter"), "india_top_partners": pack(ind, "partner"),
                           "intl_vs_domestic": spread, "source_url": tt.source_url.iloc[0]}
    return envelope({"directory": rows, "flows": flows},
                    sources=[r["source_url"] for r in rows[:5]] + ["https://comtradeapi.un.org"], stale=_stale("trade_flows"))


# ------------------------------------------------------------------ events
@app.get("/events/briefing")
@cached(300)
def briefing(request: Request, scope: str | None = Query(None, description="kerala|india|international"),
             domain: str | None = None, min_abs_impact: int = 0, limit: int = Query(80, le=300)):
    e = _snap("events")
    if e.empty:
        return envelope([], notes=["No verified events yet"], stale=True)
    x = e.copy()
    if scope:
        x = x[x.scope == scope]
    if domain:
        x = x[x.domain == domain]
    x = x[x.impact_score.abs() >= min_abs_impact].sort_values("published", ascending=False).head(limit)
    cols = ["id", "published", "title", "publisher", "bullet_1", "bullet_2", "domain", "scope", "impact_score",
            "time_horizon", "commodities", "cues", "verified_source_url", "source"]
    cols = [c for c in cols if c in x.columns]
    return envelope(x[cols].to_dict("records"), sources=x.verified_source_url.head(10).tolist(), stale=_stale("events"),
                    notes=["impact_score: lexicon model, effect on Indian price level of tagged commodities (−5…+5)"])


# ------------------------------------------------------------------ earth
@app.get("/earth/weather-geology")
@cached(900)
def earth(request: Request, region_ids: str | None = Query(None, description="comma-separated region ids")):
    regs = tuple(region_ids.split(",")) if region_ids else tuple(r.id for r in config.REGIONS)
    snap = advisor_engine.earth_snapshot(regs)
    q = _snap("quakes")
    quakes = []
    if not q.empty:
        r = q[q.time >= pd.Timestamp.now() - pd.Timedelta(days=30)].sort_values("mag", ascending=False).head(60)
        quakes = r[["id", "time", "mag", "lat", "lon", "depth_km", "place", "watch_zone", "source_url"]].to_dict("records")
    regions = [{"id": r.id, "name": r.name, "country": r.country, "state": r.state, "lat": r.lat, "lon": r.lon, "role": r.role}
               for r in config.REGIONS if r.id in regs]
    return envelope({"regions": regions, "telemetry": snap, "climate": advisor_engine.climate_state(), "quakes": quakes,
                     "watch_zones": config.SEISMIC_WATCH},
                    sources=["https://power.larc.nasa.gov/", "https://open-meteo.com/", "https://earthquake.usgs.gov/",
                             "https://www.cpc.ncep.noaa.gov/", "https://psl.noaa.gov/"], stale=_stale("weather"))
