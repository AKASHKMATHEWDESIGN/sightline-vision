"""Institutional Buy / Accumulate / Hold / Wait / Reduce decision engine.

Conviction = weighted score of four pillars, each 0–100 where higher means the evidence is
more favourable to BUYING / holding the physical commodity or stock now:

  1. Technical & Valuation (35 %): 1-year percentile (cheap = favourable), RSI-14, 20/50/200
     EMA alignment, Bollinger %B and the ML 30-day median drift.
  2. Supply & Arrival Microstructure (20 %): arrival shock vs 60-day norm (where the source
     publishes arrivals) and the domestic-vs-terminal parity spread (z-score, 1 year).
  3. Earth & Physical Risk (20 %): rainfall anomaly, root-zone soil wetness z-score, 16-day
     forecast rain vs climatology, heat, ENSO/IOD phase and seismic activity in the linked
     growing regions. Physical supply stress is price-supportive => raises the score.
  4. Regional & International Event Sentiment (25 %): recency-weighted impact scores of
     tagged events from the radar.

Pillars without data are excluded, weights re-normalised, and the final conviction is
shrunk toward 50 in proportion to the missing weight — less evidence, less conviction.
Every driver cites the exact number and its source URL.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from .. import config
from .features import _snap, feature_matrix, load_series, series_meta

WEIGHTS = {"technical": 0.35, "supply": 0.20, "earth": 0.20, "events": 0.25}
SIGNALS = [(75, "STRONG BUY"), (60, "ACCUMULATE"), (45, "HOLD"), (30, "WAIT FOR DIP"), (-1, "REDUCE / SELL")]
clip = lambda x, lo=0.0, hi=100.0: float(max(lo, min(hi, x)))
fmt = lambda v, d=2: None if v is None or (isinstance(v, float) and math.isnan(v)) else round(float(v), d)


def _f(x) -> float | None:
    try:
        x = float(x)
        return None if math.isnan(x) else x
    except (TypeError, ValueError):
        return None


def _pillar(components: list[dict]) -> dict:
    comp = [c for c in components if c.get("score") is not None]
    if not comp:
        return {"score": None, "components": components, "available": False}
    w = sum(c["w"] for c in comp)
    return {"score": round(sum(c["score"] * c["w"] for c in comp) / w, 1), "components": components, "available": True}


# ------------------------------------------------------------------ pillar 1
def technical(feats: pd.DataFrame, fc: dict | None, src: str) -> dict:
    r = feats.iloc[-1]
    close = _f(r.close)
    comps = []
    pct = _f(r.get("pct_1y"))
    comps.append({"name": "1-year percentile", "value": fmt(pct, 1), "unit": "pct", "w": 0.25,
                  "score": None if pct is None else clip(100 - pct),
                  "text": f"Price sits at the {pct:.0f}th percentile of its 1-year range" if pct is not None else "", "source": src})
    rsi = _f(r.get("rsi14"))
    comps.append({"name": "RSI-14", "value": fmt(rsi, 1), "w": 0.15, "score": None if rsi is None else clip((70 - rsi) / 40 * 100),
                  "text": f"RSI-14 = {rsi:.1f}" if rsi is not None else "", "source": src})
    e20, e50, e200 = _f(r.get("ema20")), _f(r.get("ema50")), _f(r.get("ema200"))
    if None not in (close, e20, e50, e200):
        conds = [close > e20, e20 > e50, e50 > e200]
        comps.append({"name": "EMA 20/50/200 alignment", "value": sum(conds), "w": 0.25, "score": 100 * sum(conds) / 3,
                      "text": f"Close {close:,.2f} vs EMA20 {e20:,.2f} / EMA50 {e50:,.2f} / EMA200 {e200:,.2f} "
                              f"({sum(conds)}/3 bullish)", "source": src})
    pb = _f(r.get("bb_pband"))
    comps.append({"name": "Bollinger %B", "value": fmt(pb, 2), "w": 0.15, "score": None if pb is None else clip((1 - pb) * 100),
                  "text": f"Bollinger %B = {pb:.2f} (0 = lower band, 1 = upper)" if pb is not None else "", "source": src})
    if fc and fc.get("status") == "ok" and "30" in fc["horizons"]:
        h = fc["horizons"]["30"]
        width = max(1e-9, (math.log(h["band80"][1]) - math.log(h["band80"][0])) / 2.56)
        med = math.log(h["median"] / fc["last_close"])
        comps.append({"name": "ML 30-day median drift", "value": h["median_return_pct"], "w": 0.20,
                      "score": clip(50 + 50 * math.tanh(med / width)),
                      "text": f"LightGBM median {h['median_return_pct']:+.2f}% by {h['target_date']} "
                              f"(80% band {h['band80'][0]:,.2f}–{h['band80'][1]:,.2f})", "source": "model:forecaster"})
    return _pillar(comps)


# ------------------------------------------------------------------ pillar 2
PARITY = {  # domestic series -> (terminal series, conversion to ₹ per same unit)
    "ROB_CHERRY_KA": ("ROBUSTA_ICE", "₹/50kg raw cherry vs ICE Robusta (₹/t)"),
    "ROB_PARCH_KA": ("ROBUSTA_ICE", "₹/50kg raw parchment vs ICE Robusta (₹/t)"),
    "MANDI|Kerala|Wayanad|*|Coffee": ("ROBUSTA_ICE", "Wayanad mandi coffee vs ICE Robusta"),
}


def supply(series_id: str, feats: pd.DataFrame, src: str) -> dict:
    comps = []
    r = feats.iloc[-1]
    shock = _f(r.get("arrival_shock"))
    if shock is not None:
        comps.append({"name": "Arrival shock (7d vs 60d norm)", "value": fmt(shock, 2), "w": 0.6,
                      "score": clip(50 - 50 * math.tanh((shock - 1) * 1.5)),
                      "text": f"Auction arrivals running at {shock:.2f}× their 60-day norm", "source": src})
    if "markets" in feats.columns and feats["markets"].notna().sum() > 30:
        mk = feats["markets"].astype(float)
        ratio = _f(mk.rolling(7).mean().iloc[-1] / mk.rolling(60).mean().iloc[-1])
        if ratio:
            comps.append({"name": "Reporting-market breadth (7d vs 60d)", "value": fmt(ratio, 2), "w": 0.3,
                          "score": clip(50 - 40 * math.tanh((ratio - 1) * 2)),
                          "text": f"{ratio:.2f}× the usual number of mandis reporting arrivals", "source": src})
    if series_id in PARITY:
        term_id, label = PARITY[series_id]
        t = load_series(term_id)
        fx = load_series("USDINR")
        d = load_series(series_id)
        if not t.empty and not fx.empty and not d.empty:
            j = pd.concat([d["close"].rename("dom"), t["close"].rename("ice"), fx["close"].rename("fx")], axis=1).sort_index()
            j[["ice", "fx"]] = j[["ice", "fx"]].ffill()
            j = j.dropna()
            if len(j) >= 20:
                spread = np.log(j.dom / (j.ice * j.fx))
                z = _f((spread.iloc[-1] - spread.tail(250).mean()) / (spread.tail(250).std() or np.nan))
                if z is not None:
                    comps.append({"name": "Domestic vs terminal parity (z)", "value": fmt(z, 2), "w": 0.4,
                                  "score": clip(50 - 50 * math.tanh(z / 1.5)),
                                  "text": f"{label}: spread z-score {z:+.2f} over {min(len(j), 250)} obs "
                                          f"({'domestic rich' if z > 0 else 'domestic cheap'} vs terminal)",
                                  "source": "https://coffeeboard.gov.in/Market_Info.aspx"})
    return _pillar(comps)


# ------------------------------------------------------------------ pillar 3
def _haversine(lat1, lon1, lat2, lon2):
    p = math.pi / 180
    a = math.sin((lat2 - lat1) * p / 2) ** 2 + math.cos(lat1 * p) * math.cos(lat2 * p) * math.sin((lon2 - lon1) * p / 2) ** 2
    return 12742 * math.asin(math.sqrt(a))


def earth_snapshot(region_ids: tuple) -> dict:
    """Region-level physical telemetry used by the advisor and the /earth endpoint."""
    w = _snap("weather")
    out = {}
    if w.empty:
        return out
    obs = w[w.kind == "observed"]
    fc = w[w.kind == "forecast"]
    for rid in region_ids:
        o = obs[obs.region_id == rid].set_index("date").sort_index()
        if o.empty:
            continue
        o = o[~o.index.duplicated()].asfreq("D")
        p30 = o["precip_mm"].rolling(30, min_periods=20).sum()
        doy = o.index.dayofyear
        clim30 = p30.groupby(doy).transform("mean")
        soil = o["soil_root_wetness"]
        soil_clim, soil_sd = soil.groupby(doy).transform("mean"), soil.groupby(doy).transform("std")
        tclim = o["tmax_c"].groupby(doy).transform("mean")
        last = o.dropna(subset=["precip_mm"]).index.max()
        f = fc[fc.region_id == rid].sort_values("date")
        f = f[f.date > last]
        # forecast rain vs climatology of the same calendar days
        fdoy = f.date.dt.dayofyear
        daily_clim = o["precip_mm"].groupby(doy).mean()
        f_norm = float(daily_clim.reindex(fdoy).sum()) if len(f) else None
        f_sum = float(f.precip_mm.sum()) if len(f) else None
        rec = {
            "region_id": rid, "region": config.REGION_BY_ID[rid].name, "country": config.REGION_BY_ID[rid].country,
            "last_observed": str(last.date()),
            "precip_30d_mm": fmt(p30.loc[last], 1), "precip_30d_normal_mm": fmt(clim30.loc[last], 1),
            "precip_30d_anom_pct": fmt(100 * (p30.loc[last] / clim30.loc[last] - 1), 1) if clim30.loc[last] else None,
            "soil_root_wetness": fmt(soil.dropna().iloc[-1], 3) if soil.notna().any() else None,
            "soil_root_z": fmt((soil.loc[soil.last_valid_index()] - soil_clim.loc[soil.last_valid_index()]) /
                               soil_sd.loc[soil.last_valid_index()], 2) if soil.notna().any() else None,
            "tmax_anom_c": fmt(o["tmax_c"].loc[last] - tclim.loc[last], 1),
            "forecast_16d_mm": fmt(f_sum, 1), "forecast_16d_normal_mm": fmt(f_norm, 1),
            "forecast_daily": [{"date": str(d.date()), "precip_mm": fmt(p, 1), "tmax_c": fmt(t, 1)}
                               for d, p, t in zip(f.date, f.precip_mm, f.tmax_c)],
            "source_observed": "https://power.larc.nasa.gov/", "source_forecast": "https://open-meteo.com/",
        }
        out[rid] = rec
    return out


def climate_state() -> dict:
    c = _snap("climate")
    if c.empty:
        return {}
    res = {}
    for idx in ("ONI", "DMI"):
        s = c[c["index"] == idx].sort_values("date")
        if s.empty:
            continue
        v = float(s.value.iloc[-1])
        if idx == "ONI":
            phase = "El Niño" if v >= 0.5 else "La Niña" if v <= -0.5 else "ENSO-neutral"
        else:
            phase = "Positive IOD" if v >= 0.4 else "Negative IOD" if v <= -0.4 else "Neutral IOD"
        res[idx] = {"value": v, "period": str(s.date.iloc[-1].date())[:7], "phase": phase, "source": s.source_url.iloc[-1],
                    "trend_3": [float(x) for x in s.value.tail(3)]}
    return res


def earth(meta: dict) -> dict:
    regs = tuple(meta.get("regions") or ())
    if not regs:
        return _pillar([])
    snap = earth_snapshot(regs)
    comps = []
    anoms = [v["precip_30d_anom_pct"] for v in snap.values() if v.get("precip_30d_anom_pct") is not None]
    if anoms:
        worst = max(anoms, key=abs)
        rid = next(k for k, v in snap.items() if v.get("precip_30d_anom_pct") == worst)
        stress = clip(abs(worst) / 60 * 100) if (worst < -25 or worst > 60) else clip(abs(worst) / 60 * 40)
        comps.append({"name": "30-day rainfall anomaly", "value": worst, "w": 0.3, "score": 50 + stress / 2,
                      "text": f"{snap[rid]['region']}: 30-day rain {snap[rid]['precip_30d_mm']} mm vs normal "
                              f"{snap[rid]['precip_30d_normal_mm']} mm ({worst:+.0f}%)", "source": snap[rid]["source_observed"]})
    zs = [v["soil_root_z"] for v in snap.values() if v.get("soil_root_z") is not None]
    if zs:
        z = min(zs)
        rid = next(k for k, v in snap.items() if v.get("soil_root_z") == z)
        comps.append({"name": "Root-zone soil wetness z", "value": z, "w": 0.25, "score": clip(50 - 20 * z),
                      "text": f"{snap[rid]['region']}: root-zone wetness {snap[rid]['soil_root_wetness']} (z {z:+.2f} vs same-date norm)",
                      "source": snap[rid]["source_observed"]})
    fcs = [(k, v["forecast_16d_mm"], v["forecast_16d_normal_mm"]) for k, v in snap.items()
           if v.get("forecast_16d_mm") is not None and v.get("forecast_16d_normal_mm")]
    if fcs:
        k, fsum, fnorm = max(fcs, key=lambda t: abs(math.log((t[1] + 5) / (t[2] + 5))))
        ratio = (fsum + 5) / (fnorm + 5)
        comps.append({"name": "16-day forecast rain vs normal", "value": round(ratio, 2), "w": 0.25,
                      "score": clip(50 + 35 * abs(math.log(ratio))),
                      "text": f"{snap[k]['region']}: next 16 days {fsum:.0f} mm forecast vs {fnorm:.0f} mm normal",
                      "source": snap[k]["source_forecast"]})
    cs = climate_state()
    if "ONI" in cs:
        oni = cs["ONI"]["value"]
        asia = any(config.REGION_BY_ID[r].country in ("India", "Viet Nam", "Indonesia") for r in regs)
        comps.append({"name": "ENSO (ONI)", "value": oni, "w": 0.12, "score": clip(50 + (25 * oni if asia else 10 * abs(oni))),
                      "text": f"ONI {oni:+.2f} ({cs['ONI']['phase']}, {cs['ONI']['period']})", "source": cs["ONI"]["source"]})
    q = _snap("quakes")
    if not q.empty:
        recent = q[q.time >= pd.Timestamp.now() - pd.Timedelta(days=30)]
        near = []
        for r in regs:
            R = config.REGION_BY_ID[r]
            for row in recent.itertuples():
                if row.mag >= 5.5 and _haversine(R.lat, R.lon, row.lat, row.lon) <= 350:
                    near.append((row.mag, row.place, row.source_url))
        comps.append({"name": "Seismic (M5.5+ ≤350 km, 30d)", "value": len(near), "w": 0.08,
                      "score": clip(50 + 15 * len(near)),
                      "text": (f"{len(near)} M5.5+ quakes near growing regions; largest M{max(near)[0]:.1f} {max(near)[1]}"
                               if near else "No M5.5+ quakes within 350 km of linked regions in 30 days"),
                      "source": max(near)[2] if near else "https://earthquake.usgs.gov/earthquakes/feed/"})
    return _pillar(comps)


# ------------------------------------------------------------------ pillar 4
def events(meta: dict) -> dict:
    e = _snap("events")
    if e.empty:
        return _pillar([])
    kw = [k.lower() for k in meta.get("keywords", ())]
    m = e[e.commodities.fillna("").str.lower().apply(lambda s: any(k.split()[0] in s for k in kw)) |
          e.title.str.lower().apply(lambda s: any(k in s for k in kw))]
    m = m[m.published >= pd.Timestamp.now() - pd.Timedelta(days=21)].copy()
    if len(m) < 2:
        return _pillar([{"name": "Tagged events (21d)", "value": len(m), "w": 1, "score": None, "text": "too few tagged events"}])
    age = (pd.Timestamp.now() - m.published).dt.total_seconds() / 86400
    m["w"] = np.exp(-age / 7)
    s = float((m.impact_score * m.w).sum() / m.w.sum())
    top = m.reindex(m.impact_score.abs().sort_values(ascending=False).index).head(3)
    comps = [{"name": "Recency-weighted event impact", "value": round(s, 2), "w": 1, "score": clip(50 + 10 * s),
              "text": f"{len(m)} tagged events in 21 days, weighted impact {s:+.2f} (scale −5…+5)",
              "source": top.verified_source_url.iloc[0] if len(top) else ""}]
    out = _pillar(comps)
    out["headlines"] = [{"title": t.title, "impact": int(t.impact_score), "url": t.verified_source_url,
                         "published": str(t.published.date())} for t in top.itertuples()]
    return out


# ------------------------------------------------------------------ dossier
def dossier(series_id: str, fc: dict | None = None) -> dict:
    feats, meta = feature_matrix(series_id)
    if feats.empty or len(feats) < 30:
        return {"series_id": series_id, "status": "insufficient_data", "rows": int(len(feats))}
    raw = load_series(series_id)
    src = str(raw["source_url"].dropna().iloc[-1]) if "source_url" in raw and raw["source_url"].notna().any() else ""
    pillars = {"technical": technical(feats, fc, src), "supply": supply(series_id, feats, src), "earth": earth(meta),
               "events": events(meta)}
    avail = {k: v for k, v in pillars.items() if v["score"] is not None}
    wsum = sum(WEIGHTS[k] for k in avail)
    raw_score = sum(WEIGHTS[k] * v["score"] for k, v in avail.items()) / wsum if wsum else 50.0
    coverage = wsum                       # fraction of the full evidence model that had data
    conviction = round(50 + (raw_score - 50) * coverage, 1)
    action = next(lab for th, lab in SIGNALS if conviction >= th)

    r = feats.iloc[-1]
    close, atr = float(r.close), _f(r.get("atr14")) or float(feats.close.tail(20).std())
    q10_14 = fc["horizons"]["14"]["band80"][0] if fc and fc.get("status") == "ok" and "14" in fc["horizons"] else None
    q90_14 = fc["horizons"]["14"]["band80"][1] if fc and fc.get("status") == "ok" and "14" in fc["horizons"] else None
    bb_low, ema20 = _f(r.get("bb_low")), _f(r.get("ema20"))
    if action in ("STRONG BUY", "ACCUMULATE", "HOLD"):
        lo = max(x for x in (bb_low, q10_14, close - 2 * atr) if x is not None)
        hi = min(x for x in (close, ema20 if ema20 and ema20 > lo else close) if x is not None)
        lo, hi = min(lo, hi), max(lo, hi)
    elif action == "WAIT FOR DIP":
        lo = min(x for x in (bb_low, q10_14, close - 2 * atr) if x is not None)
        hi = max(x for x in (bb_low, q10_14) if x is not None) if (bb_low or q10_14) else close - atr
        lo, hi = min(lo, hi), min(max(lo, hi), close)
    else:
        lo, hi = close, q90_14 or close + atr
    stop = lo - 1.5 * atr

    contrib = []
    for k, p in pillars.items():
        if p["score"] is None:
            continue
        for c in p["components"]:
            if c.get("score") is None or not c.get("text"):
                continue
            share = c["w"] / sum(x["w"] for x in p["components"] if x.get("score") is not None)
            contrib.append({"pillar": k, "factor": c["name"], "evidence": c["text"], "source": c.get("source", ""),
                            "effect_pts": round(WEIGHTS[k] / wsum * share * (c["score"] - 50) * coverage, 2)})
    contrib.sort(key=lambda d: -abs(d["effect_pts"]))
    return {
        "series_id": series_id, "name": meta["name"], "unit": meta["unit"], "status": "ok",
        "as_of": str(feats.index.max().date()), "last_price": round(close, 4),
        "action": action, "conviction": conviction, "raw_score": round(raw_score, 1),
        "evidence_coverage_pct": round(100 * coverage, 0),
        "target_entry_zone": [round(lo, 4), round(hi, 4)], "invalidation_stop": round(stop, 4), "atr14": round(atr, 4),
        "pillars": {k: {"score": v["score"], "weight": WEIGHTS[k], "available": v["available"],
                        "components": [{kk: vv for kk, vv in c.items() if kk != "w"} for c in v["components"]],
                        **({"headlines": v["headlines"]} if "headlines" in v else {})} for k, v in pillars.items()},
        "top_drivers": contrib[:3], "all_drivers": contrib,
        "method": "Weighted 4-pillar score; missing pillars shrink conviction toward 50. Thresholds: ≥75 STRONG BUY, "
                  "60–75 ACCUMULATE, 45–60 HOLD, 30–45 WAIT FOR DIP, <30 REDUCE / SELL.",
        "disclaimer": "Decision support, not investment advice. Inputs are delayed public data.",
    }
