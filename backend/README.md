# Sightline Intelligence Backend

Free, automated commodity / mandi / trade / earth-physics / event intelligence, served by FastAPI to the
`android_app/` terminal. No paid APIs.

```
collectors/  ──► quality.py (Data Quality & Anomaly Firewall) ──► data/snapshots/*.parquet (last verified)
                                                                   │
engine/ (features → LightGBM quantile forecaster → 4-pillar advisor) ◄┘ ──► data/derived/*.json ──► api/main.py
```

## Run locally

```bash
pip install -r backend/requirements.txt && pip install --no-build-isolation ta
export DATA_GOV_IN_API_KEY=...        # free key from https://data.gov.in (sample key is used otherwise: 10 rows/call)
export RELIEFWEB_APPNAME=...          # optional, approved appname from https://apidoc.reliefweb.int/#appname
python -m backend.pipeline            # collect → firewall → snapshot → train/infer (first run back-fills history)
uvicorn backend.api.main:app --host 0.0.0.0 --port 8000
python -m pytest -q backend/tests
```

`python -m backend.pipeline --only market earth` runs selected stages; `--skip-engine` / `--engine-only` split data and models.

## Sources (all free)

| Collector | Source | Notes |
|---|---|---|
| `mandi_collector` | data.gov.in Agmarknet (resource `9ef84268…` current, `35985678…` history) | All states/UTs, districts, markets, commodities. ₹/quintal. **Refuses non-Indian IPs from some networks** – see below. |
| | Spices Board small-cardamom e-auctions | Lots, arrivals (kg), max/min/avg ₹/kg; multi-year archive back-fill |
| | Coffee Board Daily Coffee Market Report (PDF via ASP.NET postback) | ICE Arabica/Robusta as reported in India, ICO indicators, differentials, Karnataka raw coffee, ₹/US$ |
| | Rubber Board (best effort) | Portal frequently resets foreign connections; failures logged, never filled |
| `market_collector` | Yahoo Finance via yfinance | KC=F, CL=F, GC=F, SI=F, INR=X, BRL=X, VND=X, GTQ=X, ^NSEI, CCL.NS, TATACONSUM.NS, HARRMALAYA.NS. Robusta is not on Yahoo → Coffee Board |
| `trade_directory_collector` | UN Comtrade public API | 8 HS codes: world importers/exporters + India by partner, unit values |
| | Coffee Board exporter database, daily exporter-wise export report, embassy market studies (Germany, Algeria, Bahrain) | Exporters, competitors (with YTD tonnes), importers — each row cites its document |
| `earth_physics_collector` | Open-Meteo forecast, NASA POWER daily (precip, T, RH, wind, **GWETROOT** root-zone wetness, PAR, ET), USGS GeoJSON, NOAA CPC ONI, NOAA PSL DMI | 28 regions: all 14 Kerala districts, Coorg/Chikkamagaluru/Hassan/Nilgiris/Bodi, Unjha/Rajkot/Nashik, Minas Gerais, Espírito Santo, Central Highlands VN, Alta Verapaz GT, Uganda, Lampung |
| `event_intel_collector` | Google News RSS (30 targeted queries), WTO RSS (+trafilatura full text), PIB RSS, FDA import alerts, GDELT 2.0 (throttled 1/5 s), ReliefWeb (with appname) | De-duplicated, 2-bullet synthesis, Domain / Impact (−5…+5) / Time horizon / verified URL |

## Data-integrity rules (quality.py)

* every row must carry `source`, `source_url`, `fetched_at` — or the collector errors out;
* pandera schemas: positive prices, `high ≥ low`, close within the bar, modal ≤ max, sold ≤ arrived, physical ranges for weather;
* robust MAD outlier screen (fat-finger spikes that revert, 20× unit errors) → `data/quarantine/`;
* future / ancient timestamps rejected; stale sources flagged;
* cross-feed parity checks (Coffee Board ICE Arabica vs Yahoo KC=F; Coffee Board ₹/$ vs Yahoo INR=X) in `status.json`;
* snapshots are **upserted** — a failed source keeps its last verified data, and the API marks it `stale`. Nothing is ever synthesised.

## Engine

* `forecaster.py` — LightGBM quantile regression (2.5/10/50/90/97.5 %) on 7/14/30-day log returns; features: momentum, RSI/EMA/BB
  state, volatility, arrival shock, observed rainfall & root-zone soil anomalies for linked regions, ENSO/IOD (lagged), FX drift,
  event sentiment. Walk-forward backtest with an h-day embargo; reports MAPE **next to a naive random-walk MAPE**, directional
  accuracy and band coverage. Per-forecast TreeSHAP attribution + gain weights. Refuses to forecast with < 400 days of history.
* `advisor_engine.py` — 4 pillars (Technical & Valuation 35 %, Supply & Arrivals 20 %, Earth & Physical Risk 20 %, Event
  Sentiment 25 %). Missing pillars shrink conviction toward 50. Outputs action, conviction, entry zone, invalidation stop,
  pillar breakdown and the top-3 drivers with exact numbers and source URLs.

## Known access limits (verified 29-Nov-2026 from a cloud container)

* **data.gov.in** reset every TLS connection from the build container (non-Indian cloud IP). Run the `mandi` stage from an
  Indian network or self-hosted runner, or keep GitHub-hosted runs and accept that the India tree stays empty until it is
  reachable. The app shows an explicit "no verified Agmarknet data" state — never placeholder prices.
* **Open-Meteo archive** is per-IP rate limited; history therefore comes from NASA POWER.
* **ReliefWeb** requires an approved `appname`.

## Automation

`.github/workflows/update_data.yml` runs twice daily on GitHub-hosted runners (free for public repos / within the free minutes
of private ones): tests → pipeline → quality gate → commits `data/snapshots` and `data/derived`. Add the repository secret
`DATA_GOV_IN_API_KEY` and (optionally) the variable `RELIEFWEB_APPNAME`.
