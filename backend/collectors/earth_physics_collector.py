"""Weather, satellite land-surface physics, seismicity and ocean-atmosphere cycles.

* Open-Meteo (free, no key): 16-day daily forecast for every tracked region, one batched call.
* NASA POWER (free, no key): multi-year daily observed history per region — precipitation
  (corrected), Tmax/Tmin, RH, wind, ROOT-ZONE and surface soil wetness (GWETROOT/GWETTOP),
  PAR and evapotranspiration. Used for anomalies and as model features. (Open-Meteo's archive
  endpoint is rate-limited per IP, so POWER is the primary history source.)
* USGS earthquake GeoJSON feeds: M2.5+ last 30 days, filtered to producer watch-zones
  including the Guatemala and Sumatra-Java volcanic arcs.
* NOAA CPC Oceanic Niño Index (ENSO) and NOAA PSL Dipole Mode Index (IOD).
"""
from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pandas as pd

from .. import config
from .base import CollectorResult, get, stamp

OPEN_METEO = "https://api.open-meteo.com/v1/forecast"
POWER = "https://power.larc.nasa.gov/api/temporal/daily/point"
USGS_FEED = "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/2.5_month.geojson"
ONI_URL = "https://www.cpc.ncep.noaa.gov/data/indices/oni.ascii.txt"
DMI_URL = "https://psl.noaa.gov/gcos_wgsp/Timeseries/Data/dmi.had.long.data"
POWER_PARAMS = "PRECTOTCORR,T2M_MAX,T2M_MIN,RH2M,WS2M,GWETROOT,GWETTOP,ALLSKY_SFC_PAR_TOT,EVPTRNS"


def collect_forecast(res: CollectorResult, regions=None) -> None:
    regions = regions or config.REGIONS
    for chunk in [regions[i:i + 8] for i in range(0, len(regions), 8)]:
        params = {"latitude": ",".join(f"{r.lat}" for r in chunk), "longitude": ",".join(f"{r.lon}" for r in chunk),
                  "daily": "precipitation_sum,temperature_2m_max,temperature_2m_min,relative_humidity_2m_mean,wind_speed_10m_max",
                  "forecast_days": 16, "timezone": "UTC", "wind_speed_unit": "ms"}
        try:
            js = get(OPEN_METEO, params=params, timeout=60).json()
        except Exception as e:
            res.fail("open-meteo forecast", e)
            continue
        js = js if isinstance(js, list) else [js]
        frames = []
        for r, j in zip(chunk, js):
            d = j.get("daily", {})
            if not d:
                continue
            frames.append(pd.DataFrame({
                "region_id": r.id, "date": pd.to_datetime(d["time"]), "kind": "forecast",
                "precip_mm": d.get("precipitation_sum"), "tmax_c": d.get("temperature_2m_max"),
                "tmin_c": d.get("temperature_2m_min"), "rh_pct": d.get("relative_humidity_2m_mean"),
                "wind_ms": d.get("wind_speed_10m_max")}))
        if frames:
            url = OPEN_METEO + "?" + "&".join(f"{k}={v}" for k, v in params.items())
            res.add("weather", stamp(pd.concat(frames, ignore_index=True), "Open-Meteo forecast API", url))


def collect_power(res: CollectorResult, regions=None, years: int | None = None, start: date | None = None) -> None:
    regions = regions or config.REGIONS
    start = start or date(date.today().year - (years or config.HISTORY_YEARS), 1, 1)
    end = date.today() - timedelta(days=1)
    for r in regions:
        params = {"parameters": POWER_PARAMS, "community": "AG", "latitude": r.lat, "longitude": r.lon,
                  "start": start.strftime("%Y%m%d"), "end": end.strftime("%Y%m%d"), "format": "JSON"}
        try:
            p = get(POWER, params=params, timeout=120).json()["properties"]["parameter"]
        except Exception as e:
            res.fail(f"nasa-power[{r.id}]", e)
            continue
        df = pd.DataFrame(p).replace(-999.0, np.nan)
        df.index = pd.to_datetime(df.index, format="%Y%m%d")
        df = df.dropna(how="all")
        out = pd.DataFrame({
            "region_id": r.id, "date": df.index, "kind": "observed",
            "precip_mm": df["PRECTOTCORR"].values, "tmax_c": df["T2M_MAX"].values, "tmin_c": df["T2M_MIN"].values,
            "rh_pct": df["RH2M"].values, "wind_ms": df["WS2M"].values,
            "soil_root_wetness": df["GWETROOT"].values, "soil_top_wetness": df["GWETTOP"].values,
            "par_mj_m2": df["ALLSKY_SFC_PAR_TOT"].values,
            "evapotrans_mm": (df["EVPTRNS"] / 2.45).values,      # MJ/m²/day -> mm/day (latent heat 2.45 MJ/kg)
        })
        url = POWER + "?" + "&".join(f"{k}={v}" for k, v in params.items())
        res.add("weather", stamp(out, "NASA POWER (MERRA-2 / CERES / GEOS)", url))


def _zone(lat: float, lon: float) -> str | None:
    for z, (a, b, c, d) in config.SEISMIC_WATCH.items():
        if a <= lat <= b and c <= lon <= d:
            return z
    return None


def collect_quakes(res: CollectorResult) -> None:
    try:
        js = get(USGS_FEED, timeout=60).json()
    except Exception as e:
        res.fail("usgs", e)
        return
    rows = []
    for f in js.get("features", []):
        lon, lat, depth = (f["geometry"]["coordinates"] + [None])[:3]
        z = _zone(lat, lon)
        p = f["properties"]
        if z is None and (p.get("mag") or 0) < 6.0:   # keep global M6+ as context
            continue
        rows.append({"id": f["id"], "time": pd.to_datetime(p["time"], unit="ms"), "mag": p.get("mag"), "lat": lat, "lon": lon,
                     "depth_km": depth, "place": p.get("place"), "watch_zone": z or "global_m6plus",
                     "alert": p.get("alert"), "tsunami": p.get("tsunami"), "source_url": p.get("url")})
    if rows:
        res.add("quakes", stamp(pd.DataFrame(rows), "USGS Earthquake Hazards Program", USGS_FEED))


SEAS_MID_MONTH = {"DJF": 1, "JFM": 2, "FMA": 3, "MAM": 4, "AMJ": 5, "MJJ": 6, "JJA": 7, "JAS": 8, "ASO": 9, "SON": 10,
                  "OND": 11, "NDJ": 12}


def parse_oni(text: str) -> pd.DataFrame:
    rows = []
    for line in text.splitlines()[1:]:
        p = line.split()
        if len(p) == 4 and p[0] in SEAS_MID_MONTH:
            rows.append({"index": "ONI", "date": pd.Timestamp(int(p[1]), SEAS_MID_MONTH[p[0]], 15), "value": float(p[3])})
    return pd.DataFrame(rows)


def parse_dmi(text: str) -> pd.DataFrame:
    rows = []
    for line in text.splitlines()[1:]:
        p = line.split()
        if len(p) == 13 and p[0].isdigit():
            for m, v in enumerate(p[1:], start=1):
                x = float(v)
                if x > -90:   # -9999 / -99.99 = missing
                    rows.append({"index": "DMI", "date": pd.Timestamp(int(p[0]), m, 15), "value": x})
    return pd.DataFrame(rows)


def collect_climate(res: CollectorResult) -> None:
    for url, parser in ((ONI_URL, parse_oni), (DMI_URL, parse_dmi)):
        try:
            df = parser(get(url, timeout=60).text)
            df = df[df.date >= "1990-01-01"]
            res.add("climate", stamp(df, "NOAA CPC (ONI)" if "cpc" in url else "NOAA PSL (DMI / IOD)", url))
        except Exception as e:
            res.fail(url, e)


def run(power_years: int | None = None, power_start: date | None = None) -> CollectorResult:
    res = CollectorResult("earth")
    collect_forecast(res)
    collect_power(res, years=power_years, start=power_start)
    collect_quakes(res)
    collect_climate(res)
    return res
