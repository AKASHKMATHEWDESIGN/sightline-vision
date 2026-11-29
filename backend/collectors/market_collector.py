"""Global futures, FX and equities via yfinance (free, delayed Yahoo Finance data).

Robusta is not listed on Yahoo; it comes from the Coffee Board daily report instead
(mandi_collector), and the two Arabica feeds are cross-checked for terminal parity.
"""
from __future__ import annotations

import pandas as pd
import yfinance as yf

from .. import config
from .base import CollectorResult, stamp


def fetch_ohlcv(symbol: str, period: str) -> pd.DataFrame:
    h = yf.Ticker(symbol).history(period=period, interval="1d", auto_adjust=False, actions=False)
    if h is None or h.empty:
        return pd.DataFrame()
    h = h.reset_index()
    h["Date"] = pd.to_datetime(h["Date"]).dt.tz_localize(None).dt.normalize()
    return pd.DataFrame({"date": h["Date"], "open": h["Open"], "high": h["High"], "low": h["Low"], "close": h["Close"],
                         "volume": h.get("Volume")})


def run(period: str | None = None, extra_symbols: dict[str, str] | None = None) -> CollectorResult:
    res = CollectorResult("market")
    period = period or f"{config.HISTORY_YEARS}y"
    targets = {i.id: (i.symbol, i.unit, i.currency) for i in config.UNIVERSE if i.source == "yfinance"}
    for sid, sym in (extra_symbols or {}).items():
        targets[sid] = (sym, "", "")
    for sid, (sym, unit, ccy) in targets.items():
        try:
            df = fetch_ohlcv(sym, period)
            if df.empty:
                res.fail(sid, f"no data for {sym}")
                continue
            df["series_id"], df["unit"], df["currency"] = sid, unit, ccy
            # Yahoo FX/futures sometimes ship 0-volume rows; volume 0 is legitimate, price 0 is not (firewall)
            res.add("prices", stamp(df, "Yahoo Finance via yfinance", f"https://finance.yahoo.com/quote/{sym}"))
        except Exception as e:
            res.fail(sid, e)
    return res
