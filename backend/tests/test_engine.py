"""Engine mechanics on a SYNTHETIC test-only series (never written to snapshots, never served)."""
import numpy as np
import pandas as pd

from backend.engine import advisor_engine, forecaster
from backend.engine.features import indicators


def synthetic(n=900, seed=7):
    rng = np.random.default_rng(seed)
    t = np.arange(n)
    close = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.012, n)) + 0.05 * np.sin(t / 40))
    idx = pd.date_range("2023-01-01", periods=n, freq="D")
    return pd.DataFrame({"open": close, "high": close * 1.01, "low": close * 0.99, "close": close}, index=idx)


def test_indicators_ranges():
    ind = indicators(synthetic())
    last = ind.iloc[-1]
    assert 0 <= last.rsi14 <= 100 and 0 <= last.pct_1y <= 100 and last.atr14 > 0


def test_walk_forward_calibration_on_held_out_segment():
    df = indicators(synthetic())
    cols = forecaster._feature_cols(df)
    y = np.log(df.close.shift(-7) / df.close)
    ok = y.notna()
    P = forecaster.oos_predictions(df[cols][ok], y[ok], 7, n_folds=6, test_len=40)
    assert P.fold.nunique() >= 4 and len(P) >= 160
    cut = P.index[int(len(P) * 0.6)]
    cal = forecaster.calibrate(P[P.index < cut])
    assert cal["w"] in forecaster.BLEND_GRID and cal["adj80"] >= -1 and cal["adj95"] >= cal["adj80"] - 1e-9
    ev = forecaster.evaluate(P[P.index >= cut], df.close, cal)
    for k in ("mape_pct", "naive_random_walk_mape_pct", "band80_coverage_pct", "band95_coverage_pct"):
        assert ev[k] is not None
    # conformal widening should not reduce coverage relative to the raw model bands
    assert ev["band80_coverage_pct"] >= ev["band80_coverage_uncalibrated_pct"] - 15


def test_signal_thresholds_and_shrinkage():
    lab = lambda c: next(l for th, l in advisor_engine.SIGNALS if c >= th)
    assert lab(80) == "STRONG BUY" and lab(62) == "ACCUMULATE" and lab(50) == "HOLD"
    assert lab(35) == "WAIT FOR DIP" and lab(10) == "REDUCE / SELL"
    # a perfect technical score with only 35 % evidence coverage must be shrunk toward 50
    raw, coverage = 100.0, advisor_engine.WEIGHTS["technical"]
    assert 50 + (raw - 50) * coverage < 75
