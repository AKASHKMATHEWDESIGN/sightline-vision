"""Data Quality & Anomaly Firewall.

Every collector hands its frame to `firewall()` before anything is persisted. A row
reaches a snapshot only if it

  1. carries provenance (source, source_url, fetched_at) and a valid timestamp,
  2. passes the dataset's pandera schema (types, ranges, high>=low, no zero prices…),
  3. is not a statistical outlier (robust MAD z-score on log price changes per series),
  4. is not dated in the future or implausibly old.

Rejected rows are written to data/quarantine/ with the reason. `commit_snapshot()` then
merges approved rows into the last verified snapshot. If a run yields nothing valid, the
previous snapshot is kept untouched and its staleness is reported, so the API never serves
partial, zero or fabricated numbers.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd
import pandera.pandas as pa
from pandera.pandas import Check, Column, DataFrameSchema

from .config import QUAR, SNAP, DERIVED

log = logging.getLogger("firewall")
UTC = timezone.utc
PROVENANCE = {
    "source": Column(str, Check.str_length(min_value=2)),
    "source_url": Column(str, Check.str_startswith("http")),
    "fetched_at": Column(pa.DateTime, nullable=False),
}


def _now() -> pd.Timestamp:
    return pd.Timestamp.now(tz=UTC).tz_localize(None)


positive = Check.gt(0)
SCHEMAS: dict[str, DataFrameSchema] = {
    # daily OHLCV for futures / fx / stocks / board quotes
    "prices": DataFrameSchema({
        "series_id": Column(str), "date": Column(pa.DateTime),
        "open": Column(float, positive, nullable=True), "high": Column(float, positive, nullable=True),
        "low": Column(float, positive, nullable=True), "close": Column(float, positive),
        "volume": Column(float, Check.ge(0), nullable=True),
        "unit": Column(str), "currency": Column(str), **PROVENANCE,
    }, checks=[Check(lambda d: (d["high"].isna() | d["low"].isna() | (d["high"] >= d["low"])), element_wise=False,
                     error="high<low"),
               Check(lambda d: d["high"].isna() | (d["close"] <= d["high"] * 1.0001), error="close>high"),
               Check(lambda d: d["low"].isna() | (d["close"] >= d["low"] * 0.9999), error="close<low")],
        coerce=True, strict=False),
    # Agmarknet mandi rows (₹/quintal)
    "mandi": DataFrameSchema({
        "state": Column(str), "district": Column(str), "market": Column(str), "commodity": Column(str),
        "variety": Column(str, nullable=True), "grade": Column(str, nullable=True), "date": Column(pa.DateTime),
        "min_price": Column(float, Check.ge(0), nullable=True), "max_price": Column(float, Check.ge(0), nullable=True),
        "modal_price": Column(float, [positive, Check.le(5_000_000)]), **PROVENANCE,
    }, checks=[Check(lambda d: d["max_price"].isna() | d["min_price"].isna() | (d["max_price"] >= d["min_price"]),
                     error="max<min"),
               Check(lambda d: d["max_price"].isna() | (d["modal_price"] <= d["max_price"] * 1.05), error="modal>max")],
        coerce=True, strict=False),
    # auction boards (Spices Board) with arrivals
    "auction": DataFrameSchema({
        "series_id": Column(str), "date": Column(pa.DateTime), "auctioneer": Column(str),
        "lots": Column(float, Check.ge(0), nullable=True), "arrived_kg": Column(float, Check.ge(0), nullable=True),
        "sold_kg": Column(float, Check.ge(0), nullable=True), "max_price": Column(float, positive),
        "min_price": Column(float, positive), "avg_price": Column(float, positive), **PROVENANCE,
    }, checks=[Check(lambda d: d["max_price"] >= d["min_price"], error="max<min"),
               Check(lambda d: (d["avg_price"] <= d["max_price"] * 1.001) & (d["avg_price"] >= d["min_price"] * 0.999),
                     error="avg outside min/max"),
               Check(lambda d: d["sold_kg"].isna() | d["arrived_kg"].isna() | (d["sold_kg"] <= d["arrived_kg"] * 1.001),
                     error="sold>arrived")],
        coerce=True, strict=False),
    "weather": DataFrameSchema({
        "region_id": Column(str), "date": Column(pa.DateTime), "kind": Column(str, Check.isin(["observed", "forecast"])),
        "precip_mm": Column(float, Check.in_range(0, 1500), nullable=True),
        "tmax_c": Column(float, Check.in_range(-40, 60), nullable=True),
        "tmin_c": Column(float, Check.in_range(-50, 45), nullable=True),
        "rh_pct": Column(float, Check.in_range(0, 100), nullable=True),
        "wind_ms": Column(float, Check.in_range(0, 80), nullable=True),
        "soil_root_wetness": Column(float, Check.in_range(0, 1), nullable=True),
        "soil_top_wetness": Column(float, Check.in_range(0, 1), nullable=True),
        "par_mj_m2": Column(float, Check.in_range(0, 40), nullable=True),
        "evapotrans_mm": Column(float, Check.in_range(0, 30), nullable=True), **PROVENANCE,
    }, coerce=True, strict=False),
    "quakes": DataFrameSchema({
        "id": Column(str), "time": Column(pa.DateTime), "mag": Column(float, Check.in_range(-1, 10)),
        "lat": Column(float, Check.in_range(-90, 90)), "lon": Column(float, Check.in_range(-180, 180)),
        "depth_km": Column(float, nullable=True), "place": Column(str, nullable=True), "watch_zone": Column(str), **PROVENANCE,
    }, coerce=True, strict=False),
    "climate": DataFrameSchema({
        "index": Column(str, Check.isin(["ONI", "DMI"])), "date": Column(pa.DateTime),
        "value": Column(float, Check.in_range(-6, 6)), **PROVENANCE,
    }, coerce=True, strict=False),
    "events": DataFrameSchema({
        "id": Column(str), "published": Column(pa.DateTime), "title": Column(str, Check.str_length(min_value=8)),
        "bullet_1": Column(str), "bullet_2": Column(str), "domain": Column(str), "scope": Column(str),
        "impact_score": Column(int, Check.in_range(-5, 5)), "time_horizon": Column(str),
        "verified_source_url": Column(str, Check.str_startswith("http")), "commodities": Column(str), **PROVENANCE,
    }, coerce=True, strict=False),
    "trade_flows": DataFrameSchema({
        "hs": Column(str), "year": Column(int, Check.in_range(1990, 2100)), "flow": Column(str, Check.isin(["M", "X"])),
        "reporter": Column(str), "partner": Column(str), "value_usd": Column(float, positive),
        "net_kg": Column(float, Check.ge(0), nullable=True), **PROVENANCE,
    }, coerce=True, strict=False),
    "directory": DataFrameSchema({
        "name": Column(str, Check.str_length(min_value=3)), "role": Column(str, Check.isin(["exporter", "importer", "competitor", "buyer"])),
        "country": Column(str), "city": Column(str, nullable=True), "products": Column(str), "verified_by": Column(str),
        **PROVENANCE,
    }, coerce=True, strict=False),
}

# columns that identify a unique observation (for de-duplication / upsert)
KEYS = {
    "prices": ["series_id", "date"], "mandi": ["state", "district", "market", "commodity", "variety", "grade", "date"],
    "auction": ["series_id", "date", "auctioneer"], "weather": ["region_id", "date", "kind"], "quakes": ["id"],
    "climate": ["index", "date"], "events": ["id"], "trade_flows": ["hs", "year", "flow", "reporter", "partner"],
    "directory": ["name", "role", "country"],
}
# which column is "the price" for outlier screening, and the series key
OUTLIER_COLS = {"prices": ("close", ["series_id"]), "mandi": ("modal_price", ["market", "commodity", "variety"]),
                "auction": ("avg_price", ["series_id", "auctioneer"])}
DATE_COL = {"prices": "date", "mandi": "date", "auction": "date", "weather": "date", "quakes": "time",
            "climate": "date", "events": "published", "trade_flows": None, "directory": None}


def _quarantine(dataset: str, bad: pd.DataFrame, reason: str) -> None:
    if bad.empty:
        return
    bad = bad.copy()
    bad["reject_reason"] = reason
    bad["rejected_at"] = _now()
    f = QUAR / f"{dataset}.parquet"
    if f.exists():
        bad = pd.concat([pd.read_parquet(f), bad], ignore_index=True).tail(20_000)
    bad.astype({c: str for c in bad.columns if bad[c].dtype == object}).to_parquet(f, index=False)


def robust_outliers(df: pd.DataFrame, col: str, by: list[str], z: float = 9.0) -> pd.Series:
    """Flag points whose log change vs the previous observation of the same series is an
    extreme outlier (MAD z-score > z) AND reverts next observation (classic fat-finger spike),
    or that are > 20x / < 1/20 the series median (unit errors, e.g. ₹/kg vs ₹/quintal)."""
    flags = pd.Series(False, index=df.index)
    if df.empty:
        return flags
    dcol = "date" if "date" in df.columns else None
    for _, g in df.groupby(by, dropna=False):
        if len(g) < 5:
            continue
        g = g.sort_values(dcol) if dcol else g
        x = np.log(g[col].astype(float))
        med = np.median(x)
        flags.loc[g.index[(x - med).abs() > np.log(20)]] = True
        r = x.diff()
        mad = np.median(np.abs(r.dropna() - np.median(r.dropna()))) or 1e-9
        zs = (r - np.median(r.dropna())) / (1.4826 * mad)
        spike = (zs.abs() > z) & (zs.shift(-1).abs() > z) & (np.sign(zs) != np.sign(zs.shift(-1)))
        flags.loc[g.index[spike.fillna(False).values]] = True
    return flags


def firewall(df: pd.DataFrame, dataset: str, max_age_days: int | None = None) -> tuple[pd.DataFrame, dict]:
    """Validate a collector frame. Returns (clean_rows, report)."""
    report = {"dataset": dataset, "received": int(len(df)), "rejected": 0, "reasons": {}, "checked_at": _now().isoformat()}
    if df is None or df.empty:
        report["status"] = "empty"
        return pd.DataFrame(), report
    schema = SCHEMAS[dataset]
    df = df.copy().reset_index(drop=True)

    # 1) provenance must exist on every row
    for c in ("source", "source_url", "fetched_at"):
        if c not in df.columns:
            raise ValueError(f"{dataset}: collector omitted provenance column '{c}'")
    # 1b) exchange settlement prints (futures/FX) can sit outside the day's traded high/low on
    #     Yahoo bars. The close is authoritative; widen the envelope to include open/close and
    #     record it, rather than discarding a genuine day. Inverted bars (high<low) stay rejected.
    if dataset == "prices" and {"open", "high", "low", "close"}.issubset(df.columns):
        h, l = df["high"].astype(float), df["low"].astype(float)
        o, c = df["open"].astype(float).fillna(df["close"]), df["close"].astype(float)
        sane = h.notna() & l.notna() & (h >= l)
        outside = sane & ((c > h) | (c < l) | (o > h) | (o < l))
        if outside.any():
            df.loc[outside, "high"] = np.maximum.reduce([h[outside], o[outside], c[outside]])
            df.loc[outside, "low"] = np.minimum.reduce([l[outside], o[outside], c[outside]])
            report["reasons"]["ohlc_envelope_widened_to_settlement(kept)"] = int(outside.sum())
    # 2) schema, row-wise: lazy validation, then drop the failing rows
    try:
        clean = schema.validate(df, lazy=True)
    except pa.errors.SchemaErrors as err:
        fc = err.failure_cases
        idx = fc["index"].dropna()
        idx = idx[idx.apply(lambda v: isinstance(v, (int, np.integer)))].astype(int).unique()
        for reason, grp in fc.groupby("check"):
            report["reasons"][str(reason)] = int(len(grp))
        bad = df.loc[df.index.isin(idx)]
        _quarantine(dataset, bad, "schema:" + ";".join(map(str, report["reasons"].keys()))[:300])
        rest = df.loc[~df.index.isin(idx)]
        # table-level failures (no row index) -> reject everything rather than guess
        if fc["index"].isna().any() and len(idx) == 0:
            report.update(status="rejected_all", rejected=len(df))
            return pd.DataFrame(), report
        clean = schema.validate(rest, lazy=False) if not rest.empty else rest

    # 3) temporal sanity
    dcol = DATE_COL.get(dataset)
    if dcol and not clean.empty:
        future = clean[dcol] > _now() + timedelta(days=1)
        if dataset == "weather":
            future = (clean["kind"] == "observed") & future
        old = clean[dcol] < _now() - timedelta(days=365 * 40)
        bad = clean[future | old]
        if not bad.empty:
            report["reasons"]["future_or_ancient_timestamp"] = int(len(bad))
            _quarantine(dataset, bad, "timestamp")
        clean = clean[~(future | old)]
        if max_age_days and not clean.empty and clean[dcol].max() < _now() - timedelta(days=max_age_days):
            report["stale_source"] = True

    # 4) statistical outliers
    if dataset in OUTLIER_COLS and not clean.empty:
        col, by = OUTLIER_COLS[dataset]
        by = [b for b in by if b in clean.columns]
        flags = robust_outliers(clean, col, by)
        if flags.any():
            report["reasons"]["outlier_spike_or_unit_error"] = int(flags.sum())
            _quarantine(dataset, clean[flags], "outlier")
        clean = clean[~flags]

    keys = [k for k in KEYS[dataset] if k in clean.columns]
    clean = clean.drop_duplicates(subset=keys, keep="last")
    report["rejected"] = int(report["received"] - len(clean))
    report["accepted"] = int(len(clean))
    report["status"] = "ok" if len(clean) else "rejected_all"
    return clean.reset_index(drop=True), report


def parity_check(a: pd.Series, b: pd.Series, tol: float, label: str) -> dict:
    """Cross-check two independent feeds of the same quantity on overlapping dates."""
    j = pd.concat([a.rename("a"), b.rename("b")], axis=1).dropna()
    if j.empty:
        return {"check": label, "status": "no_overlap"}
    dev = (j.a / j.b - 1).abs()
    worst = float(dev.max())
    return {"check": label, "status": "pass" if worst <= tol else "fail", "overlap_days": int(len(j)),
            "max_abs_dev_pct": round(100 * worst, 3), "tolerance_pct": 100 * tol,
            "last_date": str(j.index.max().date())}


def load_snapshot(dataset: str) -> pd.DataFrame:
    f = SNAP / f"{dataset}.parquet"
    return pd.read_parquet(f) if f.exists() else pd.DataFrame()


def commit_snapshot(dataset: str, clean: pd.DataFrame, report: dict, keep_days: int | None = None) -> dict:
    """Upsert approved rows into the verified snapshot. Never deletes good history because
    a source failed today; never writes when nothing passed."""
    old = load_snapshot(dataset)
    if clean is None or clean.empty:
        report["snapshot"] = "kept_previous" if not old.empty else "none"
        report["snapshot_rows"] = int(len(old))
        _log_quality(report)
        return report
    merged = pd.concat([old, clean], ignore_index=True) if not old.empty else clean
    keys = [k for k in KEYS[dataset] if k in merged.columns]
    merged = merged.drop_duplicates(subset=keys, keep="last")
    dcol = DATE_COL.get(dataset)
    if keep_days and dcol:
        merged = merged[pd.to_datetime(merged[dcol]) >= _now() - timedelta(days=keep_days)]
    for c in merged.columns:
        if merged[c].dtype == object:
            merged[c] = merged[c].astype("string")
    merged.to_parquet(SNAP / f"{dataset}.parquet", index=False)
    report["snapshot"] = "updated"
    report["snapshot_rows"] = int(len(merged))
    _log_quality(report)
    return report


def _log_quality(report: dict) -> None:
    f = DERIVED / "quality_log.json"
    hist = json.loads(f.read_text()) if f.exists() else []
    hist.append(report)
    f.write_text(json.dumps(hist[-400:], indent=1, default=str))
