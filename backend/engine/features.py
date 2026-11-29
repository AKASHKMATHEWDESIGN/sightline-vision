"""Series loading + feature engineering shared by the forecaster and the advisor.

Series ids
  * instrument ids from config.UNIVERSE (yfinance / Coffee Board / Spices Board daily)
  * mandi series:  "MANDI|<state>|<district>|<market or *>|<commodity>"  (modal ₹/quintal;
    '*' = median across the district's reporting markets)
"""
from __future__ import annotations

from functools import lru_cache

import numpy as np
import pandas as pd
import ta

from .. import config
from ..quality import load_snapshot

BOARD_SERIES = {"ROBUSTA_ICE": "robusta_ice_2nd", "ARABICA_CB": "arabica_ice_2nd", "ROB_CHERRY_KA": "raw_robusta_cherry",
                "ROB_PARCH_KA": "raw_robusta_parchment", "CARDAMOM_SMALL": "CARDAMOM_SMALL"}


@lru_cache(maxsize=16)
def _snap(name: str) -> pd.DataFrame:
    df = load_snapshot(name)
    for c in ("date", "published", "time", "fetched_at"):
        if c in df.columns:
            df[c] = pd.to_datetime(df[c])
    return df


def clear_cache():
    _snap.cache_clear()


def series_meta(series_id: str) -> dict:
    if series_id.startswith("MANDI|"):
        _, st, di, mk, co = series_id.split("|")
        regions = config.MANDI_FOCUS.get(co, ())
        if not regions:
            regions = tuple(r.id for r in config.REGIONS if r.name.lower().startswith(di.lower()[:5]))
        return {"id": series_id, "name": f"{co} · {mk if mk != '*' else 'all markets'}, {di}, {st}", "kind": "mandi",
                "unit": "₹/quintal", "currency": "INR", "regions": regions, "keywords": (co.lower().split("(")[0],),
                "fx": "USDINR"}
    ins = config.INSTRUMENT_BY_ID.get(series_id)
    if not ins:
        raise KeyError(series_id)
    return {"id": ins.id, "name": ins.name, "kind": ins.kind, "unit": ins.unit, "currency": ins.currency,
            "regions": ins.regions, "keywords": ins.keywords + ins.tags, "fx": ins.fx, "symbol": ins.symbol}


def load_series(series_id: str) -> pd.DataFrame:
    """Daily OHLCV (+arrivals) indexed by date; only firewall-approved snapshot data."""
    if series_id.startswith("MANDI|"):
        _, st, di, mk, co = series_id.split("|")
        m = _snap("mandi")
        if m.empty:
            return pd.DataFrame()
        q = (m.state == st) & (m.district == di) & (m.commodity == co)
        if mk != "*":
            q &= m.market == mk
        g = m[q].groupby("date").agg(close=("modal_price", "median"), low=("min_price", "median"),
                                     high=("max_price", "median"), markets=("market", "nunique"),
                                     source_url=("source_url", "last"))
        g["open"] = g["close"]
        g["volume"] = np.nan
        return g.sort_index()
    p = _snap("prices")
    if p.empty:
        return pd.DataFrame()
    sid = BOARD_SERIES.get(series_id, series_id)
    g = p[p.series_id == sid].sort_values("date").drop_duplicates("date", keep="last").set_index("date")
    cols = [c for c in ("open", "high", "low", "close", "volume", "source_url", "source", "fetched_at") if c in g.columns]
    g = g[cols]
    if series_id == "CARDAMOM_SMALL":
        g["arrivals"] = g["volume"]
    return g


def indicators(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    c = out["close"].astype(float)
    out["ret_1"] = np.log(c).diff()
    out["ema20"] = ta.trend.ema_indicator(c, 20)
    out["ema50"] = ta.trend.ema_indicator(c, 50)
    out["ema200"] = ta.trend.ema_indicator(c, 200)
    out["rsi14"] = ta.momentum.rsi(c, 14)
    bb = ta.volatility.BollingerBands(c, 20, 2)
    out["bb_high"], out["bb_low"], out["bb_pband"] = bb.bollinger_hband(), bb.bollinger_lband(), bb.bollinger_pband()
    # True range only when high/low describe one instrument's intraday path. Auction "high/low" is the
    # spread across lots & grades on a day (often ±15 %), which is dispersion, not volatility.
    hl_ok = {"high", "low"}.issubset(out.columns) and out["high"].notna().mean() > 0.8 and \
        float(((out["high"] - out["low"]) / c).median()) < 0.08
    if hl_ok:
        h, l = out["high"].fillna(c), out["low"].fillna(c)
        out["atr14"] = ta.volatility.average_true_range(h, l, c, 14)
    else:
        out["atr14"] = c.diff().abs().rolling(14).mean() * 1.25
    out["pct_1y"] = c.rolling(252, min_periods=120).apply(lambda w: (w[:-1] < w[-1]).mean() * 100, raw=True)
    for n in (5, 20, 60):
        out[f"mom_{n}"] = np.log(c / c.shift(n))
    out["vol_20"] = out["ret_1"].rolling(20).std() * np.sqrt(252)
    out["dist_ema50"] = c / out["ema50"] - 1
    out["dist_ema200"] = c / out["ema200"] - 1
    if "arrivals" in out.columns:
        out["arrival_shock"] = out["arrivals"].rolling(7, min_periods=2).sum() / (
            out["arrivals"].rolling(60, min_periods=10).sum() * 7 / 60)
    return out


# ------------------------------------------------------------------ exogenous features
def weather_frame(regions: tuple) -> pd.DataFrame:
    """Daily observed weather features averaged over linked regions, with anomalies vs the
    same day-of-year climatology from the full POWER history."""
    w = _snap("weather")
    if w.empty or not regions:
        return pd.DataFrame()
    w = w[(w.kind == "observed") & (w.region_id.isin(regions))]
    if w.empty:
        return pd.DataFrame()
    d = w.groupby("date")[["precip_mm", "tmax_c", "soil_root_wetness", "evapotrans_mm"]].mean().sort_index()
    d = d.asfreq("D")
    d["precip_30"] = d["precip_mm"].rolling(30, min_periods=20).sum()
    d["doy"] = d.index.dayofyear
    clim = d.groupby("doy")[["precip_30", "tmax_c", "soil_root_wetness"]].transform("mean")
    sd = d.groupby("doy")[["soil_root_wetness"]].transform("std")
    d["precip_30_anom_pct"] = 100 * (d["precip_30"] / clim["precip_30"].replace(0, np.nan) - 1)
    d["tmax_anom"] = d["tmax_c"] - clim["tmax_c"]
    d["soil_root_z"] = (d["soil_root_wetness"] - clim["soil_root_wetness"]) / sd["soil_root_wetness"].replace(0, np.nan)
    d["water_balance_30"] = (d["precip_mm"] - d["evapotrans_mm"]).rolling(30, min_periods=20).sum()
    return d[["precip_30_anom_pct", "tmax_anom", "soil_root_wetness", "soil_root_z", "water_balance_30"]]


def climate_frame() -> pd.DataFrame:
    c = _snap("climate")
    if c.empty:
        return pd.DataFrame()
    piv = c.pivot_table(index="date", columns="index", values="value").sort_index()
    # indices are published ~1 month after the period -> lag to avoid look-ahead
    piv.index = piv.index + pd.DateOffset(months=1)
    return piv.resample("D").ffill().rename(columns={"ONI": "enso_oni", "DMI": "iod_dmi"})


def fx_frame(fx_id: str) -> pd.DataFrame:
    if not fx_id:
        return pd.DataFrame()
    s = load_series(fx_id)
    if s.empty:
        return pd.DataFrame()
    c = s["close"].astype(float).asfreq("D").ffill()
    return pd.DataFrame({"fx_chg_20": np.log(c / c.shift(20))})


def event_frame(keywords: tuple) -> pd.DataFrame:
    e = _snap("events")
    if e.empty or not keywords:
        return pd.DataFrame()
    kw = [k.lower() for k in keywords]
    mask = e["commodities"].fillna("").str.lower().apply(lambda s: any(k in s for k in kw)) | \
        e["title"].str.lower().apply(lambda s: any(k in s for k in kw))
    e = e[mask]
    if e.empty:
        return pd.DataFrame()
    daily = e.groupby(e["published"].dt.normalize())["impact_score"].agg(["sum", "count"]).asfreq("D").fillna(0)
    roll = daily.rolling(7, min_periods=1).sum()
    return pd.DataFrame({"event_sent_7d": roll["sum"] / roll["count"].replace(0, np.nan), "event_count_7d": roll["count"]})


def feature_matrix(series_id: str) -> tuple[pd.DataFrame, dict]:
    meta = series_meta(series_id)
    s = load_series(series_id)
    if s.empty:
        return pd.DataFrame(), meta
    s = s[~s.index.duplicated()].sort_index()
    if len(s) < 30:        # indicators need a window; callers report "insufficient history"
        meta["rows"] = int(len(s))
        return pd.DataFrame(), meta
    num = s.select_dtypes("number")
    daily = num.asfreq("D").ffill(limit=5)
    feats = indicators(daily)
    for ex in (weather_frame(tuple(meta["regions"])), climate_frame(), fx_frame(meta.get("fx", "")),
               event_frame(tuple(meta["keywords"]))):
        if not ex.empty:
            feats = feats.join(ex, how="left")
    feats = feats[feats["close"].notna()]
    return feats, meta
