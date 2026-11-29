"""Multi-factor LightGBM quantile forecaster, walk-forward validated and conformally calibrated.

For each horizon h ∈ {7, 14, 30} calendar days the target is the log return log(P[t+h]/P[t]).
Five quantile models (2.5 / 10 / 50 / 90 / 97.5 %) are trained on: momentum, RSI / EMA-distance /
Bollinger state, realised volatility, arrival shock (where a source publishes arrivals), rainfall /
temperature / root-zone soil-moisture *anomalies* for the linked growing regions, 3-month changes
in ENSO (ONI) and IOD (DMI), FX drift and rolling event sentiment.

Honesty & calibration protocol
  1. Walk-forward out-of-sample (OOS) predictions with an h-day embargo between train and test.
  2. The OOS stream is split in time: the first 60 % is the *calibration* set, the last 40 % the
     *evaluation* set (never used for any fitting or tuning).
  3. On the calibration set we learn
       • a shrinkage weight w ∈ {0, .25, .5, .75, 1} that blends the model median with the naive
         random walk (w = 0 => the model has shown no edge, the forecast is "no change"), and
       • conformalised-quantile-regression (CQR) widenings for the 80 % and 95 % bands.
  4. All reported metrics (MAPE vs naive, directional accuracy, band coverage) are measured on the
     evaluation set only. The live forecast uses calibration learnt from all OOS points.
  5. < MIN_ROWS of verified history -> no forecast ("insufficient_history").

Regime indices (ENSO/IOD) and seasonal levels are excluded as raw levels because trees use slow,
step-like series as time proxies (in-sample memorisation); only their changes/anomalies enter.
"""
from __future__ import annotations

import warnings

import lightgbm as lgb
import numpy as np
import pandas as pd

from .features import feature_matrix

warnings.filterwarnings("ignore", category=UserWarning)
QUANTILES = (0.025, 0.10, 0.50, 0.90, 0.975)
QCOLS = ("q025", "q10", "q50", "q90", "q975")
HORIZONS = (7, 14, 30)
MIN_ROWS = 400
BLEND_GRID = (0.0, 0.25, 0.5, 0.75, 1.0)
EXCLUDE = {"open", "high", "low", "close", "volume", "arrivals", "markets", "ema20", "ema50", "ema200", "bb_high",
           "bb_low", "atr14",                                   # raw price levels (scale leakage)
           "enso_oni", "iod_dmi", "soil_root_wetness", "water_balance_30", "event_count_7d"}  # regime/seasonal levels
PARAMS = dict(n_estimators=160, learning_rate=0.03, num_leaves=7, min_child_samples=60, subsample=0.8,
              subsample_freq=1, colsample_bytree=0.7, reg_lambda=5.0, extra_trees=True, verbose=-1)


def _fit(X, y, q):
    m = lgb.LGBMRegressor(objective="quantile", alpha=q, **PARAMS)
    m.fit(X, y)
    return m


def _prepare(feats: pd.DataFrame) -> pd.DataFrame:
    f = feats.copy()
    for col, new in (("enso_oni", "enso_chg_3m"), ("iod_dmi", "iod_chg_3m")):
        if col in f:
            f[new] = f[col] - f[col].shift(90)
    return f


def _feature_cols(df: pd.DataFrame) -> list[str]:
    return [c for c in df.columns if c not in EXCLUDE and df[c].dtype.kind in "fi" and df[c].notna().mean() > 0.05]


def oos_predictions(X: pd.DataFrame, y: pd.Series, h: int, n_folds: int = 8, test_len: int = 45) -> pd.DataFrame:
    n = len(X)
    first_test = max(int(n * 0.45), n - n_folds * test_len - h)
    out = []
    for start in range(first_test, n - h, test_len):
        tr_end = start - h            # embargo: every training label is known before the test window starts
        if tr_end < 250:
            continue
        te = slice(start, min(start + test_len, n))
        mdl = {q: _fit(X.iloc[:tr_end], y.iloc[:tr_end], q) for q in QUANTILES}
        Xte = X.iloc[te]
        qp = np.sort(np.column_stack([mdl[q].predict(Xte) for q in QUANTILES]), axis=1)
        out.append(pd.DataFrame(qp, index=Xte.index, columns=QCOLS).assign(y=y.iloc[te], fold=len(out)))
    return pd.concat(out).dropna() if out else pd.DataFrame()


def _blend(P: pd.DataFrame, w: float) -> pd.DataFrame:
    """Shift the whole predictive distribution so its median is w·model_median (w=0 -> naive)."""
    shift = (w - 1.0) * P["q50"]
    return P[list(QCOLS)].add(shift, axis=0)


def _cqr(B: pd.DataFrame, y: pd.Series, lo: str, hi: str, alpha: float) -> float:
    """Conformalised quantile regression widening for a (1-alpha) band."""
    e = np.maximum(B[lo] - y, y - B[hi])
    n = len(e)
    k = min(1.0, np.ceil((n + 1) * (1 - alpha)) / n)
    return float(np.quantile(e, k))


def calibrate(P: pd.DataFrame) -> dict:
    """Learn blend weight + CQR widenings from an OOS frame."""
    best_w = min(BLEND_GRID, key=lambda w: float(np.abs(np.exp(w * P.q50) - np.exp(P.y)).mean()))
    B = _blend(P, best_w)
    return {"w": best_w, "adj80": _cqr(B, P.y, "q10", "q90", 0.20), "adj95": _cqr(B, P.y, "q025", "q975", 0.05)}


def evaluate(P: pd.DataFrame, close: pd.Series, cal: dict) -> dict:
    B = _blend(P, cal["w"])
    c0 = close.reindex(P.index)
    actual = c0 * np.exp(P.y)
    pred = c0 * np.exp(B.q50)
    mape = float((np.abs(pred - actual) / actual).mean() * 100)
    naive = float((np.abs(c0 - actual) / actual).mean() * 100)
    moved = (P.y.abs() > 1e-9) & (B.q50.abs() > 1e-9)
    dir_acc = float((np.sign(B.q50[moved]) == np.sign(P.y[moved])).mean() * 100) if moved.sum() >= 20 else None
    cov80 = float(((P.y >= B.q10 - cal["adj80"]) & (P.y <= B.q90 + cal["adj80"])).mean() * 100)
    cov95 = float(((P.y >= B.q025 - cal["adj95"]) & (P.y <= B.q975 + cal["adj95"])).mean() * 100)
    raw80 = float(((P.y >= P.q10) & (P.y <= P.q90)).mean() * 100)
    return {"mape_pct": round(mape, 2), "naive_random_walk_mape_pct": round(naive, 2),
            "skill_vs_naive_pct": round(100 * (1 - mape / naive), 1) if naive else None,
            "directional_accuracy_pct": round(dir_acc, 1) if dir_acc is not None else None,
            "band80_coverage_pct": round(cov80, 1), "band95_coverage_pct": round(cov95, 1),
            "band80_coverage_uncalibrated_pct": round(raw80, 1)}


def forecast(series_id: str, horizons=HORIZONS, backtest: bool = True) -> dict:
    feats, meta = feature_matrix(series_id)
    out = {"series_id": series_id, "name": meta.get("name"), "unit": meta.get("unit"),
           "generated_at": pd.Timestamp.now(tz="UTC").isoformat(),
           "model": "LightGBM quantile regression · walk-forward · naive-blend shrinkage · CQR-calibrated bands",
           "horizons": {}}
    if feats.empty or len(feats) < MIN_ROWS:
        out.update(status="insufficient_history", rows=int(len(feats)))
        return out
    feats = _prepare(feats)
    cols = _feature_cols(feats)
    X_all = feats[cols]
    close = feats["close"].astype(float)
    last_date = feats.index.max()
    p0 = float(close.iloc[-1])
    out.update(status="ok", rows=int(len(feats)), last_date=str(last_date.date()), last_close=p0, features=cols)
    for h in horizons:
        y = np.log(close.shift(-h) / close)
        ok = y.notna()
        X, Y = X_all[ok], y[ok]
        bt = {"status": "skipped"}
        cal_all = {"w": 1.0, "adj80": 0.0, "adj95": 0.0}
        if backtest:
            P = oos_predictions(X, Y, h)
            if len(P) >= 120:
                cut = P.index[int(len(P) * 0.6)]
                cal_part, eval_part = P[P.index < cut], P[P.index >= cut]
                bt = {"status": "ok", **evaluate(eval_part, close, calibrate(cal_part)),
                      "calibration_points": int(len(cal_part)), "evaluation_points": int(len(eval_part)),
                      "folds": int(P.fold.nunique()), "evaluation_start": str(eval_part.index.min().date()),
                      "evaluation_end": str(eval_part.index.max().date())}
                cal_all = calibrate(P)
                bt["blend_weight_model"] = cal_all["w"]
            else:
                bt = {"status": "insufficient_oos_points", "oos_points": int(len(P))}
        models = {q: _fit(X, Y, q) for q in QUANTILES}
        x_last = X_all.iloc[[-1]]
        raw = pd.DataFrame([np.sort([models[q].predict(x_last)[0] for q in QUANTILES])], columns=QCOLS)
        b = _blend(raw, cal_all["w"]).iloc[0]
        lv = lambda v: round(p0 * float(np.exp(v)), 4)
        contrib = models[0.5].predict(x_last, pred_contrib=True)[0][:-1]
        top = sorted(zip(cols, contrib), key=lambda t: -abs(t[1]))[:8]
        gain = models[0.5].booster_.feature_importance("gain")
        gain_pct = sorted(zip(cols, 100 * gain / max(gain.sum(), 1e-9)), key=lambda t: -t[1])[:8]
        out["horizons"][str(h)] = {
            "target_date": str((last_date + pd.Timedelta(days=h)).date()),
            "median": lv(b.q50),
            "band80": [lv(b.q10 - cal_all["adj80"]), lv(b.q90 + cal_all["adj80"])],
            "band95": [lv(b.q025 - cal_all["adj95"]), lv(b.q975 + cal_all["adj95"])],
            "median_return_pct": round(100 * (np.exp(b.q50) - 1), 2),
            "model_weight": cal_all["w"],
            "attribution_log_return": [{"feature": f, "contribution": round(float(v), 5)} for f, v in top],
            "feature_gain_pct": [{"feature": f, "weight_pct": round(float(v), 1)} for f, v in gain_pct],
            "backtest": bt,
        }
    pts = [(0, p0, p0, p0, p0, p0)] + [(h, out["horizons"][str(h)]["median"], *out["horizons"][str(h)]["band80"],
                                        *out["horizons"][str(h)]["band95"]) for h in horizons]
    out["cone"] = [{"date": str((last_date + pd.Timedelta(days=d)).date()), "median": m, "lo80": a, "hi80": b_,
                    "lo95": c, "hi95": e} for d, m, a, b_, c, e in pts]
    return out
